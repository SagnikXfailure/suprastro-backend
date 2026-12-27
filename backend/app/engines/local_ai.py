"""Lightweight Lazy-Loaded Local AI Runtime (Qwen 2.5 1.5B Instruct GGUF Q4_K_M) & Grounded RAG."""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from sqlalchemy.orm import Session

from app.config import DATA_DIR
from app.engines.search_nlp import search_knowledge_bm25


def _resolve_models_dir() -> Path:
    env_dir = os.environ.get("SUPRASTRO_MODELS_DIR")
    if env_dir:
        p = Path(env_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        p = Path(local_app) / "BharatJyotisha" / "models"
        p.mkdir(parents=True, exist_ok=True)
        return p
    p = DATA_DIR / "models"
    p.mkdir(parents=True, exist_ok=True)
    return p


MODELS_DIR = _resolve_models_dir()
RUNTIME_DIR = MODELS_DIR / "runtime"

RECOMMENDED_MODEL = {
    "id": "qwen2.5-1.5b-instruct-q4_k_m",
    "filename": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
    "display_name": "Qwen 2.5 1.5B Instruct (GGUF Q4_K_M)",
    "approx_size_gb": "1.04 GB",
    "license": "Apache-2.0",
    "target_ram_gb": "1.5–2.5 GB",
}

MODEL_CATALOG = [
    {
        "id": "qwen2.5-1.5b-instruct-q4_k_m",
        "display_name": "Qwen 2.5 1.5B Instruct (Q4_K_M)",
        "filename": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "approx_size_gb": "1.04 GB",
        "min_ram_mb": 1600,
        "license": "Apache-2.0",
        "source_url": "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        "strengths": "Lightweight CPU-first baseline for 16 GB laptops",
    },
    {
        "id": "granite-4.2-3b-instruct-q4_k_m",
        "display_name": "IBM Granite 4.2 3B Instruct (Q4_K_M)",
        "filename": "granite-4.2-3b-instruct-Q4_K_M.gguf",
        "approx_size_gb": "2.24 GB",
        "min_ram_mb": 3400,
        "license": "Apache-2.0",
        "source_url": "https://huggingface.co/ibm-granite/granite-4.2-3b-GGUF",
        "strengths": "Structured reasoning, coding, tool-oriented instruction following",
    },
    {
        "id": "gemma-3-4b-it-q4_k_m",
        "display_name": "Google Gemma 3 4B IT (Q4_K_M)",
        "filename": "gemma-3-4b-it-Q4_K_M.gguf",
        "approx_size_gb": "2.5 GB",
        "min_ram_mb": 3800,
        "license": "Gemma Terms",
        "source_url": "https://huggingface.co/google/gemma-3-4b-it",
        "strengths": "Multilingual (including Bengali) and conversational coherence",
    },
]


def _get_pid_rss_mb(pid: int | None = None) -> float:
    """Measure process working set (RSS) in MB without external dependencies."""
    if os.name == "nt":
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.wintypes.DWORD),
                ("PageFaultCount", ctypes.wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]
        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        k32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        k32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
        k32.OpenProcess.restype = ctypes.wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [
            ctypes.wintypes.HANDLE,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            ctypes.wintypes.DWORD,
        ]
        if pid is None:
            handle = k32.GetCurrentProcess()
            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                return round(pmc.WorkingSetSize / (1024 * 1024), 2)
        else:
            PROCESS_QUERY_INFORMATION = 0x0400
            PROCESS_VM_READ = 0x0010
            handle = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
            if handle:
                try:
                    if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                        return round(pmc.WorkingSetSize / (1024 * 1024), 2)
                finally:
                    k32.CloseHandle(handle)
    return 0.0


def get_process_rss_mb() -> float:
    return _get_pid_rss_mb(None)


def get_available_ram_mb() -> float:
    """Return available physical system RAM in MB on Windows."""
    if os.name == "nt":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.wintypes.DWORD),
                ("dwMemoryLoad", ctypes.wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_uint64),
                ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64),
                ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64),
                ("ullAvailVirtual", ctypes.c_uint64),
                ("ullAvailExtendedVirtual", ctypes.c_uint64),
            ]
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return round(stat.ullAvailPhys / (1024 * 1024), 1)
    return 0.0


def verify_gguf_file(path: Path) -> tuple[bool, str | None]:
    if not path.exists() or not path.is_file():
        return False, "File does not exist."
    with path.open("rb") as f:
        magic = f.read(4)
    if magic != b"GGUF":
        return False, "Invalid GGUF header (missing GGUF magic bytes)."
    return True, None


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class LocalAIRuntime:
    """On-demand, single-worker local LLM runtime with warm llama-server, lazy loading, and cancellation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._active_proc: subprocess.Popen | None = None
        self._server_proc: subprocess.Popen | None = None
        self._server_port: int | None = None
        self._llama_obj = None
        self._loaded_model_path: Path | None = None
        self._status: str = "unloaded"  # unloaded, loading, ready, generating, unloading, error
        self._last_error: str | None = None
        self._last_used_ts: float = 0.0
        self._load_time_ms: float | None = None
        self._threads: int = min(6, max(2, (os.cpu_count() or 4) // 2))
        self._context_size: int = 2048
        self._idle_unload_sec: int = 600
        self._enabled: bool = False

    def _find_binary(self, name: str) -> Path | None:
        for base in (RUNTIME_DIR, DATA_DIR / "models" / "runtime"):
            cand = base / name
            if cand.exists():
                return cand
        found = shutil.which(name)
        return Path(found) if found else None

    def _find_llama_server(self) -> Path | None:
        return self._find_binary("llama-server.exe") or self._find_binary("llama-server")

    def _find_llama_cli(self) -> Path | None:
        return self._find_binary("llama-cli.exe") or self._find_binary("llama-cli")

    def _has_llama_cpp_python(self) -> bool:
        try:
            import llama_cpp  # noqa: F401
            return True
        except Exception:
            return False

    def list_models(self) -> list[dict]:
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        models = []
        for p in sorted(MODELS_DIR.glob("*.gguf")):
            models.append({
                "filename": p.name,
                "path": str(p),
                "size_mb": round(p.stat().st_size / (1024 * 1024), 1),
            })
        return models

    def get_status(self) -> dict:
        models = self.list_models()
        srv_path = self._find_llama_server()
        cli_path = self._find_llama_cli()
        has_py = self._has_llama_cpp_python()
        has_runtime = has_py or (srv_path is not None) or (cli_path is not None)

        if has_py:
            backend_type = "llama_cpp_python"
        elif srv_path is not None:
            backend_type = "llama_server"
        elif cli_path is not None:
            backend_type = "llama_cli"
        else:
            backend_type = "retrieval_only"

        if self._status == "unloaded":
            if len(models) == 0 and not has_runtime:
                detailed_state = "not_installed"
            elif len(models) == 0:
                detailed_state = "model_missing"
            elif not has_runtime:
                detailed_state = "runtime_missing"
            else:
                detailed_state = "ready_to_load"
        elif self._status == "ready":
            detailed_state = "loaded"
        else:
            detailed_state = self._status

        model_rss_mb = _get_pid_rss_mb(self._server_proc.pid) if (self._server_proc and self._server_proc.poll() is None) else 0.0

        return {
            "enabled": self._enabled,
            "status": self._status,
            "detailed_state": detailed_state,
            "backend_type": backend_type,
            "models_directory": str(MODELS_DIR),
            "runtime_directory": str(RUNTIME_DIR),
            "installed_models": models,
            "model_available": len(models) > 0 and has_runtime,
            "runtime_available": has_runtime,
            "loaded_model": self._loaded_model_path.name if self._loaded_model_path else None,
            "threads": self._threads,
            "context_size": self._context_size,
            "idle_unload_sec": self._idle_unload_sec,
            "load_time_ms": self._load_time_ms,
            "process_rss_mb": get_process_rss_mb(),
            "model_rss_mb": model_rss_mb,
            "available_ram_mb": get_available_ram_mb(),
            "recommended_model": RECOMMENDED_MODEL,
            "model_catalog": MODEL_CATALOG,
            "last_error": self._last_error,
        }

    def configure(self, *, enabled: bool | None = None, threads: int | None = None, context_size: int | None = None) -> dict:
        if threads is not None:
            self._threads = max(1, min(14, threads))
        if context_size is not None:
            self._context_size = 4096 if context_size >= 4096 else 2048
        if enabled is not None:
            self._enabled = enabled
            if not enabled:
                self.unload_model()
        return self.get_status()

    def load_model(self, filename: str | None = None) -> dict:
        with self._lock:
            if self._status == "ready" and self._loaded_model_path is not None:
                if filename is None or self._loaded_model_path.name == filename:
                    return self.get_status()
                self._stop_loaded_locked()

            models = self.list_models()
            if not models:
                self._status = "unloaded"
                self._last_error = f"No .gguf model file found in {MODELS_DIR}."
                return self.get_status()

            target = Path(models[0]["path"])
            if filename:
                cand = MODELS_DIR / filename
                if not cand.exists():
                    self._last_error = f"Model file not found: {filename}"
                    return self.get_status()
                target = cand

            valid_gguf, gguf_err = verify_gguf_file(target)
            if not valid_gguf:
                self._status = "error"
                self._last_error = gguf_err
                return self.get_status()

            avail_mb = get_available_ram_mb()
            file_mb = target.stat().st_size / (1024 * 1024)
            if avail_mb > 0 and avail_mb < max(1200.0, file_mb * 1.3):
                self._status = "error"
                self._last_error = f"Insufficient free RAM ({avail_mb:.0f} MB available) for {target.name} ({file_mb:.0f} MB)."
                return self.get_status()

            t0 = time.perf_counter()
            self._status = "loading"
            self._last_error = None

            srv = self._find_llama_server()
            if self._has_llama_cpp_python():
                try:
                    from llama_cpp import Llama
                    self._llama_obj = Llama(
                        model_path=str(target),
                        n_ctx=self._context_size,
                        n_threads=self._threads,
                        n_gpu_layers=0,
                        verbose=False,
                    )
                    self._loaded_model_path = target
                    self._status = "ready"
                    self._enabled = True
                    self._last_used_ts = time.time()
                    self._load_time_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                except Exception as exc:
                    self._status = "error"
                    self._last_error = str(exc)
            elif srv is not None:
                port = _find_free_port()
                cmd = [
                    str(srv),
                    "--host", "127.0.0.1",
                    "--port", str(port),
                    "-m", str(target),
                    "-t", str(self._threads),
                    "-c", str(self._context_size),
                    "-ngl", "0",
                    "--no-webui",
                ]
                creation_flags = 0x08000000 if os.name == "nt" else 0
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    creationflags=creation_flags,
                )
                ready = False
                deadline = time.time() + 30.0
                while time.time() < deadline:
                    if proc.poll() is not None:
                        err_txt = (proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else "")[:400]
                        self._status = "error"
                        self._last_error = f"llama-server exited early ({proc.returncode}): {err_txt}"
                        return self.get_status()
                    try:
                        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.0) as resp:
                            if resp.status == 200:
                                ready = True
                                break
                    except Exception:
                        time.sleep(0.25)
                if ready:
                    self._server_proc = proc
                    self._server_port = port
                    self._loaded_model_path = target
                    self._status = "ready"
                    self._enabled = True
                    self._last_used_ts = time.time()
                    self._load_time_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                else:
                    proc.kill()
                    self._status = "error"
                    self._last_error = "llama-server failed health check within 30s."
            elif self._find_llama_cli() is not None:
                self._loaded_model_path = target
                self._status = "ready"
                self._enabled = True
                self._last_used_ts = time.time()
                self._load_time_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            else:
                self._status = "unloaded"
                self._last_error = "Model file present, but llama.cpp runtime (llama-server.exe / llama-cli.exe / llama_cpp) is not installed."
            return self.get_status()

    def _stop_loaded_locked(self) -> None:
        self._cancel_event.set()
        if self._active_proc is not None:
            try:
                self._active_proc.kill()
            except Exception:
                pass
            self._active_proc = None
        if self._server_proc is not None:
            try:
                self._server_proc.terminate()
                self._server_proc.wait(timeout=4)
            except Exception:
                try:
                    self._server_proc.kill()
                except Exception:
                    pass
            self._server_proc = None
            self._server_port = None
        self._llama_obj = None
        self._loaded_model_path = None
        self._load_time_ms = None

    def unload_model(self) -> dict:
        with self._lock:
            self._status = "unloading"
            self._stop_loaded_locked()
            self._status = "unloaded"
            self._enabled = False
            return self.get_status()

    def cancel_inference(self) -> dict:
        self._cancel_event.set()
        if self._active_proc is not None:
            try:
                self._active_proc.kill()
            except Exception:
                pass
        return {"cancelled": True}

    def _generate_with_llm(self, prompt: str, timeout_sec: int = 45, max_tokens: int = 240) -> tuple[str | None, dict]:
        if not self._enabled or self._status != "ready" or self._loaded_model_path is None:
            return None, {"used_llm": False, "first_token_ms": None, "tokens_per_sec": None}

        self._cancel_event.clear()
        self._status = "generating"
        t0 = time.perf_counter()
        try:
            if self._llama_obj is not None:
                res = self._llama_obj.create_completion(prompt=prompt, max_tokens=max_tokens, temperature=0.2)
                elapsed = max(0.001, time.perf_counter() - t0)
                txt = res["choices"][0]["text"].strip()
                tok_cnt = int(res.get("usage", {}).get("completion_tokens", max(1, len(txt.split()))))
                self._last_used_ts = time.time()
                return txt, {
                    "used_llm": True,
                    "first_token_ms": round(elapsed * 1000.0, 2),
                    "tokens_per_sec": round(tok_cnt / elapsed, 2),
                    "completion_tokens": tok_cnt,
                }

            if self._server_proc is not None and self._server_port is not None:
                if self._server_proc.poll() is not None:
                    self._status = "error"
                    self._last_error = "llama-server process stopped unexpectedly."
                    return None, {"used_llm": False, "error": self._last_error}
                payload = json.dumps({
                    "messages": [
                        {"role": "system", "content": "You are SuprAstro's grounded local assistant. Answer accurately and concisely using ONLY the provided evidence. Never invent citations or facts."},
                        {"role": "user", "content": prompt},
                    ],
                    "max_tokens": max_tokens,
                    "temperature": 0.2,
                    "stream": False,
                }).encode("utf-8")
                req = urllib.request.Request(
                    f"http://127.0.0.1:{self._server_port}/v1/chat/completions",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                if self._cancel_event.is_set():
                    return None, {"used_llm": False, "cancelled": True}
                txt = body["choices"][0]["message"]["content"].strip()
                timings = body.get("timings", {})
                prompt_ms = float(timings.get("prompt_ms") or 0.0)
                tps = float(timings.get("predicted_per_second") or 0.0)
                comp_toks = int(body.get("usage", {}).get("completion_tokens", timings.get("predicted_n", len(txt.split()))))
                elapsed = max(0.001, time.perf_counter() - t0)
                self._last_used_ts = time.time()
                return txt, {
                    "used_llm": True,
                    "first_token_ms": round(prompt_ms if prompt_ms > 0 else elapsed * 1000.0, 2),
                    "tokens_per_sec": round(tps if tps > 0 else (comp_toks / elapsed), 2),
                    "completion_tokens": comp_toks,
                    "total_ms": round(elapsed * 1000.0, 2),
                    "model_rss_mb": _get_pid_rss_mb(self._server_proc.pid),
                }

            cli = self._find_llama_cli()
            if cli is not None:
                creation_flags = 0x08000000 if os.name == "nt" else 0
                proc = subprocess.Popen(
                    [
                        str(cli),
                        "-m", str(self._loaded_model_path),
                        "-t", str(self._threads),
                        "-c", str(self._context_size),
                        "-n", str(max_tokens),
                        "--temp", "0.2",
                        "-st",
                        "--no-display-prompt",
                        "-p", prompt,
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    creationflags=creation_flags,
                )
                self._active_proc = proc
                try:
                    out, _ = proc.communicate(timeout=timeout_sec)
                    elapsed = max(0.001, time.perf_counter() - t0)
                    self._last_used_ts = time.time()
                    return out.strip(), {"used_llm": True, "first_token_ms": round(elapsed * 1000.0, 2), "tokens_per_sec": None}
                except subprocess.TimeoutExpired:
                    proc.kill()
                    return None, {"used_llm": False, "timeout": True}
                finally:
                    self._active_proc = None
        except Exception as exc:
            self._last_error = str(exc)
            return None, {"used_llm": False, "error": str(exc)}
        finally:
            if self._status == "generating":
                self._status = "ready"

        return None, {"used_llm": False}


AI_RUNTIME = LocalAIRuntime()


def answer_question_grounded(
    session: Session,
    *,
    question: str,
    mode: str = "simple",
    region_code: str = "",
    use_ai: bool = False,
) -> dict:
    """Source-grounded RAG answer: retrieves top ranked chunks via FTS5 BM25 and never invents citations."""
    retrieval = search_knowledge_bm25(
        session,
        q=question,
        region_code=region_code,
        limit=5,
        offset=0,
    )
    chunks = retrieval["items"]

    if not chunks:
        return {
            "question": question,
            "grounded": False,
            "insufficient_evidence": True,
            "nlp": retrieval["nlp"],
            "latency_ms": retrieval["latency_ms"],
            "answer": {
                "simple_explanation": "Insufficient evidence in the local SuprAstro knowledge base to answer this question reliably.",
                "traditional_interpretation": "No matching classical or regional records were retrieved. Try using a Rashi, Nakshatra, Graha, Dasha, or Bengal Panjika term.",
                "technical_details": "Retrieval returned 0 matching records; SuprAstro does not fabricate citations or planetary data.",
                "conditions_and_exceptions": "None retrieved.",
                "source_references": [],
                "confidence_and_verification": "INSUFFICIENT-EVIDENCE",
            },
            "retrieved_chunks": [],
            "ai_metrics": {"used_llm": False, "status": AI_RUNTIME.get_status()["status"]},
        }

    top = chunks[0]
    simple_parts = [c["simple_explanation"] or c["description"] for c in chunks[:2] if (c["simple_explanation"] or c["description"])]
    trad_parts = [c["description"] for c in chunks[:2] if c["description"]]
    tech_parts = [c["technical_explanation"] for c in chunks[:3] if c["technical_explanation"]]

    ai_metrics = {"used_llm": False, "status": AI_RUNTIME.get_status()["status"]}
    llm_summary = None
    if use_ai:
        context_text = "\n\n".join(
            f"[{c['id']}] {c['english_name']} ({c['source_citation'] or c['source_reference_id'] or 'Local KB'}): {c['description']}"
            for c in chunks[:4]
        )
        prompt = (
            "Answer the Jyotisha question strictly using ONLY the retrieved sources below. "
            "Do not invent verses, citations, or planetary positions.\n\n"
            f"Question: {question}\n\nSources:\n{context_text}\n\nConcise grounded answer:"
        )
        llm_summary, ai_metrics = AI_RUNTIME._generate_with_llm(prompt)

    source_refs = [
        {
            "id": c["id"],
            "title": c["english_name"],
            "citation": c["source_citation"] or c["source_reference_id"] or "SuprAstro Local Knowledge Base",
            "source_category": c["source_category"],
            "verification_status": c["verification_status"],
            "confidence_code": c["confidence_code"],
        }
        for c in chunks
    ]

    return {
        "question": question,
        "grounded": True,
        "insufficient_evidence": False,
        "mode": mode,
        "nlp": retrieval["nlp"],
        "latency_ms": retrieval["latency_ms"],
        "answer": {
            "simple_explanation": llm_summary if llm_summary else " ".join(simple_parts),
            "traditional_interpretation": " ".join(trad_parts),
            "technical_details": " ".join(tech_parts) if tech_parts else top["description"],
            "conditions_and_exceptions": (
                "Interpretations depend on the full chart context, selected Ayanāṃśa, house system, and regional tradition."
                if not top["is_disputed"]
                else "Marked as disputed/school-dependent in the knowledge base; consult multiple traditions."
            ),
            "source_references": source_refs,
            "confidence_and_verification": f"{top['confidence_code']} · {top['verification_status']}",
        },
        "retrieved_chunks": chunks,
        "ai_metrics": ai_metrics,
    }
