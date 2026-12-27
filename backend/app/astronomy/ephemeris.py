"""Swiss Ephemeris astronomical engine with full metadata, DST/historical time checks, and rise/set."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
from zoneinfo import ZoneInfo
import swisseph as swe

from app.config import BACKEND_ROOT, DATA_DIR, RESOURCE_ROOT
from app.astronomy.math_utils import format_dms, normalize_0_360

SUPPORTED_START_YEAR = 1800
SUPPORTED_END_YEAR = 2399
SUPPORTED_DATE_RANGE = "1800-2399 CE"
REQUIRED_EPHE_FILES = ("sepl_18.se1", "semo_18.se1")


def _candidate_ephe_dirs() -> list[Path]:
    """Return ordered ephemeris candidate directories:
    1. Explicit user override (%LOCALAPPDATA%\\BharatJyotisha\\ephe or DATA_DIR/ephe)
    2. Bundled application resource directory (SUPRASTRO_EPHE_DIR / RESOURCE_ROOT)
    3. Development resource directory (backend/data/ephe)
    """
    candidates: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "BharatJyotisha" / "ephe")
    candidates.append(DATA_DIR / "ephe")

    env_ephe = os.environ.get("SUPRASTRO_EPHE_DIR")
    if env_ephe:
        candidates.append(Path(env_ephe))

    candidates.append(RESOURCE_ROOT / "ephe")
    candidates.append(RESOURCE_ROOT / "data" / "ephe")
    candidates.append(BACKEND_ROOT / "data" / "ephe")

    unique: list[Path] = []
    seen: set[str] = set()
    for p in candidates:
        key = str(p.resolve()) if p.exists() else str(p)
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def _is_valid_se1_binary(path: Path) -> tuple[bool, str | None]:
    if not path.exists() or not path.is_file():
        return False, f"Missing ephemeris file: {path.name}"
    size = path.stat().st_size
    if size < 100_000:
        return False, f"Ephemeris file {path.name} is too small ({size} bytes); may be an LFS pointer or corrupt."
    with path.open("rb") as f:
        header = f.read(64)
    if header.startswith(b"version https://git-lfs") or header.lstrip().startswith(b"<"):
        return False, f"Ephemeris file {path.name} is a text/HTML stub instead of binary SWIEPH data."
    return True, None


def _verify_directory(ephe_dir: Path) -> dict:
    sepl_path = ephe_dir / "sepl_18.se1"
    semo_path = ephe_dir / "semo_18.se1"
    sepl_ok, sepl_err = _is_valid_se1_binary(sepl_path)
    semo_ok, semo_err = _is_valid_se1_binary(semo_path)

    manifest_path = ephe_dir / "manifest.json"
    manifest_err: str | None = None
    if sepl_ok and semo_ok and manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for fname, meta in manifest.get("files", {}).items():
                target = ephe_dir / fname
                if not target.exists():
                    manifest_err = f"Manifest file missing: {fname}"
                    break
                expected_sha = meta.get("sha256")
                if expected_sha:
                    actual_sha = hashlib.sha256(target.read_bytes()).hexdigest()
                    if actual_sha.lower() != expected_sha.lower():
                        manifest_err = f"Checksum mismatch for {fname}."
                        break
        except Exception as exc:
            manifest_err = f"Failed to verify ephemeris manifest: {exc}"

    ready = sepl_ok and semo_ok and manifest_err is None
    reason = sepl_err or semo_err or manifest_err
    return {
        "directory": str(ephe_dir),
        "planetary_file_present": sepl_ok,
        "lunar_file_present": semo_ok,
        "ready": ready,
        "reason": reason,
    }


def resolve_ephemeris_config() -> dict:
    """Resolve the active ephemeris directory and configure Swiss Ephemeris."""
    last_reason = "No .se1 ephemeris files found in configured directories."
    for candidate in _candidate_ephe_dirs():
        if not candidate.exists():
            continue
        info = _verify_directory(candidate)
        if info["ready"]:
            resolved_str = str(candidate.resolve())
            swe.set_ephe_path(resolved_str)
            return {
                "ephemeris_directory": resolved_str,
                "planetary_file_present": True,
                "lunar_file_present": True,
                "swieph_ready": True,
                "ephemeris_flag": swe.FLG_SWIEPH,
                "ephemeris_mode": "SWIEPH",
                "supported_date_range": SUPPORTED_DATE_RANGE,
                "fallback_reason": None,
            }
        if info["planetary_file_present"] or info["lunar_file_present"]:
            last_reason = info["reason"] or last_reason

    swe.set_ephe_path("")
    return {
        "ephemeris_directory": None,
        "planetary_file_present": False,
        "lunar_file_present": False,
        "swieph_ready": False,
        "ephemeris_flag": swe.FLG_MOSEPH,
        "ephemeris_mode": "MOSEPH",
        "supported_date_range": "Built-in Moshier",
        "fallback_reason": last_reason,
    }


_INITIAL_EPHE_CFG = resolve_ephemeris_config()
EPHE_DIR = Path(_INITIAL_EPHE_CFG["ephemeris_directory"]) if _INITIAL_EPHE_CFG["ephemeris_directory"] else (DATA_DIR / "ephe")
_EPHE_FLAG = _INITIAL_EPHE_CFG["ephemeris_flag"]
_EPHE_MODE = _INITIAL_EPHE_CFG["ephemeris_mode"]


def validate_ephemeris_startup() -> dict[str, str | float | bool | int | None]:
    """Validate that Swiss Ephemeris computes valid coordinates on startup."""
    cfg = resolve_ephemeris_config()
    jd = 2451545.0  # J2000.0
    req_flag = cfg["ephemeris_flag"] | swe.FLG_SPEED
    sun_xx, sun_ret = swe.calc_ut(jd, swe.SUN, req_flag)
    moon_xx, moon_ret = swe.calc_ut(jd, swe.MOON, req_flag)
    swe.set_sid_mode(swe.SIDM_LAHIRI, 0, 0)
    aya = float(swe.get_ayanamsa_ut(jd))
    if any(math.isnan(v) for v in (sun_xx[0], moon_xx[0], aya)):
        raise RuntimeError("Swiss Ephemeris startup validation returned NaN coordinates.")

    used_swieph = bool(sun_ret & swe.FLG_SWIEPH) and bool(moon_ret & swe.FLG_SWIEPH)
    actual_mode = "SWIEPH" if used_swieph else "MOSEPH"
    fallback_reason = cfg["fallback_reason"]
    if cfg["swieph_ready"] and not used_swieph:
        fallback_reason = "Requested FLG_SWIEPH but Swiss Ephemeris fell back to Moshier at runtime."

    return {
        "ephemeris_version": swe.version,
        "mode": actual_mode,
        "ephemeris_mode": actual_mode,
        "ephemeris_directory": cfg["ephemeris_directory"],
        "planetary_file_present": cfg["planetary_file_present"],
        "lunar_file_present": cfg["lunar_file_present"],
        "supported_date_range": cfg["supported_date_range"] if used_swieph else "Built-in Moshier",
        "active_ephemeris_flags": int(sun_ret),
        "fallback_reason": fallback_reason,
        "j2000_sun_tropical": round(float(sun_xx[0]), 4),
        "j2000_lahiri_ayanamsa": round(aya, 4),
    }


AYANAMSA_MAP = {
    "lahiri": swe.SIDM_LAHIRI,
    "raman": swe.SIDM_RAMAN,
    "krishnamurti": swe.SIDM_KRISHNAMURTI,
    "fagan_bradley": swe.SIDM_FAGAN_BRADLEY,
    "yukteshwar": swe.SIDM_YUKTESHWAR,
    "true_citra": swe.SIDM_TRUE_CITRA,
    "true_pushya": swe.SIDM_TRUE_PUSHYA,
}

GRAHA_SWE_IDS = [
    ("graha.surya", swe.SUN),
    ("graha.chandra", swe.MOON),
    ("graha.mangala", swe.MARS),
    ("graha.budha", swe.MERCURY),
    ("graha.guru", swe.JUPITER),
    ("graha.shukra", swe.VENUS),
    ("graha.shani", swe.SATURN),
]

HOUSE_SYSTEM_BYTES = {
    "whole_sign": b"W",
    "sripati": b"O",
    "placidus": b"P",
    "equal": b"E",
}


@dataclass
class PlanetPosition:
    graha_id: str
    tropical_longitude: float
    sidereal_longitude: float
    speed: float
    retrograde: bool
    motion_status: str
    latitude_ecl: float
    distance_au: float
    dms_sidereal: str


@dataclass
class AstronomicalSnapshot:
    local_iso: str
    utc_iso: str
    timezone_id: str
    utc_offset_str: str
    julian_day_ut: float
    delta_t_sec: float
    ayanamsa_id: str
    ayanamsa_value: float
    zodiac_type: str
    node_model: str
    house_system: str
    ephemeris_name: str
    ephemeris_version: str
    ephemeris_mode: str
    ephemeris_fallback_used: bool
    coordinate_origin: str
    position_type: str
    equinox_convention: str
    time_scale: str
    ascendant_tropical: float
    ascendant_sidereal: float
    mc_tropical: float
    mc_sidereal: float
    house_cusps_sidereal: list[float]
    planets: dict[str, PlanetPosition]
    warnings: list[str] = field(default_factory=list)
    ephemeris_directory: str | None = None
    active_ephemeris_flags: int = 0
    fallback_reason: str | None = None


def local_to_utc(date_str: str, time_str: str, timezone_id: str) -> tuple[datetime, datetime, list[str]]:
    """Convert YYYY-MM-DD and HH:MM[:SS] in IANA timezone to (local_dt, utc_dt, warnings)."""
    parts = [int(x) for x in time_str.split(":")]
    hh = parts[0]
    mm = parts[1] if len(parts) > 1 else 0
    ss = parts[2] if len(parts) > 2 else 0
    y, m, d = [int(x) for x in date_str.split("-")]
    tz = ZoneInfo(timezone_id)
    warnings: list[str] = []

    dt0 = datetime(y, m, d, hh, mm, ss, tzinfo=tz, fold=0)
    dt1 = datetime(y, m, d, hh, mm, ss, tzinfo=tz, fold=1)

    if dt0.utcoffset() != dt1.utcoffset():
        warnings.append(
            f"Ambiguous DST local time '{date_str} {time_str}' in {timezone_id}; using first occurrence (fold=0)."
        )

    # Check for nonexistent DST spring-forward gap
    rt = dt0.astimezone(timezone.utc).astimezone(tz)
    if (rt.hour, rt.minute, rt.second) != (hh, mm, ss):
        warnings.append(
            f"Nonexistent DST local time '{date_str} {time_str}' in {timezone_id}; adjusted to {rt.strftime('%H:%M:%S')}."
        )

    if y < 1970:
        warnings.append(
            f"Historical date ({y}) predates modern IANA 1970+ standardization; verify historical UTC offset if precision is critical."
        )

    utc_dt = dt0.astimezone(timezone.utc)
    return dt0, utc_dt, warnings


def datetime_to_jd_ut(utc_dt: datetime) -> float:
    """Convert UTC datetime to Julian Day (UT)."""
    if utc_dt.tzinfo is None:
        utc_dt = utc_dt.replace(tzinfo=timezone.utc)
    else:
        utc_dt = utc_dt.astimezone(timezone.utc)
    hour_decimal = utc_dt.hour + utc_dt.minute / 60.0 + (utc_dt.second + utc_dt.microsecond / 1e6) / 3600.0
    return swe.julday(utc_dt.year, utc_dt.month, utc_dt.day, hour_decimal, swe.GREG_CAL)


def jd_ut_to_iso(jd_ut: float, timezone_id: str = "UTC") -> str:
    """Convert Julian Day (UT) to ISO timestamp in the requested timezone using swe.jdut1_to_utc."""
    y, m, d, hh, mm, sec_f = swe.jdut1_to_utc(jd_ut, swe.GREG_CAL)
    sec_i = int(round(sec_f))
    dt_utc = datetime(y, m, d, hh, mm, 0, tzinfo=timezone.utc) + timedelta(seconds=sec_i)
    return dt_utc.astimezone(ZoneInfo(timezone_id)).isoformat()


def get_ayanamsa(jd_ut: float, ayanamsa_id: str = "lahiri") -> float:
    """Return ayanamsa value in degrees for the given JD(UT) and model."""
    if ayanamsa_id == "tropical":
        return 0.0
    sidm = AYANAMSA_MAP.get(ayanamsa_id, swe.SIDM_LAHIRI)
    swe.set_sid_mode(sidm, 0, 0)
    return float(swe.get_ayanamsa_ut(jd_ut))


def _motion_status(graha_id: str, speed: float) -> str:
    if graha_id in {"graha.surya", "graha.chandra"}:
        return "direct"
    if graha_id in {"graha.rahu", "graha.ketu"}:
        return "retrograde" if speed < 0 else "direct"
    if abs(speed) < 0.005:
        return "stationary"
    return "retrograde" if speed < 0.0 else "direct"


def compute_sky_snapshot(
    *,
    date_str: str,
    time_str: str,
    timezone_id: str,
    latitude: float,
    longitude: float,
    ayanamsa_id: str = "lahiri",
    zodiac_type: str = "sidereal",
    node_model: str = "true",
    house_system: str = "whole_sign",
) -> AstronomicalSnapshot:
    """Compute planetary longitudes, nodes, ascendant, MC, house cusps, and full metadata."""
    local_dt, utc_dt, warnings = local_to_utc(date_str, time_str, timezone_id)
    jd_ut = datetime_to_jd_ut(utc_dt)
    delta_t_sec = round(float(swe.deltat(jd_ut)) * 86400.0, 3)

    offset = local_dt.utcoffset() or timedelta(0)
    total_mins = int(offset.total_seconds() // 60)
    sign_ch = "+" if total_mins >= 0 else "-"
    abs_m = abs(total_mins)
    utc_offset_str = f"UTC{sign_ch}{abs_m // 60:02d}:{abs_m % 60:02d}"

    ayanamsa_val = 0.0 if zodiac_type == "tropical" else get_ayanamsa(jd_ut, ayanamsa_id)
    ephe_cfg = resolve_ephemeris_config()
    in_file_range = SUPPORTED_START_YEAR <= utc_dt.year <= SUPPORTED_END_YEAR

    fallback_reason: str | None = ephe_cfg["fallback_reason"]
    if ephe_cfg["swieph_ready"] and in_file_range:
        req_ephe_flag = swe.FLG_SWIEPH
    else:
        req_ephe_flag = swe.FLG_MOSEPH
        if ephe_cfg["swieph_ready"] and not in_file_range:
            fallback_reason = (
                f"Selected date ({utc_dt.year}) is outside the installed Swiss Ephemeris file range "
                f"({SUPPORTED_DATE_RANGE}). Moshier fallback is active."
            )

    flags = req_ephe_flag | swe.FLG_SPEED
    observed_retflags: list[int] = []

    planets: dict[str, PlanetPosition] = {}
    for gid, swe_id in GRAHA_SWE_IDS:
        xx, retflag = swe.calc_ut(jd_ut, swe_id, flags)
        observed_retflags.append(int(retflag))
        trop = normalize_0_360(xx[0])
        sid = normalize_0_360(trop - ayanamsa_val)
        speed = float(xx[3])
        planets[gid] = PlanetPosition(
            graha_id=gid,
            tropical_longitude=trop,
            sidereal_longitude=sid,
            speed=speed,
            retrograde=speed < 0.0,
            motion_status=_motion_status(gid, speed),
            latitude_ecl=float(xx[1]),
            distance_au=float(xx[2]),
            dms_sidereal=format_dms(sid),
        )

    node_id = swe.TRUE_NODE if node_model == "true" else swe.MEAN_NODE
    n_xx, n_retflag = swe.calc_ut(jd_ut, node_id, flags)
    observed_retflags.append(int(n_retflag))
    rahu_trop = normalize_0_360(n_xx[0])
    rahu_sid = normalize_0_360(rahu_trop - ayanamsa_val)
    rahu_speed = float(n_xx[3])
    planets["graha.rahu"] = PlanetPosition(
        graha_id="graha.rahu",
        tropical_longitude=rahu_trop,
        sidereal_longitude=rahu_sid,
        speed=rahu_speed,
        retrograde=rahu_speed < 0.0,
        motion_status=_motion_status("graha.rahu", rahu_speed),
        latitude_ecl=0.0,
        distance_au=float(n_xx[2]),
        dms_sidereal=format_dms(rahu_sid),
    )

    ketu_trop = normalize_0_360(rahu_trop + 180.0)
    ketu_sid = normalize_0_360(rahu_sid + 180.0)
    planets["graha.ketu"] = PlanetPosition(
        graha_id="graha.ketu",
        tropical_longitude=ketu_trop,
        sidereal_longitude=ketu_sid,
        speed=rahu_speed,
        retrograde=rahu_speed < 0.0,
        motion_status=_motion_status("graha.ketu", rahu_speed),
        latitude_ecl=0.0,
        distance_au=float(n_xx[2]),
        dms_sidereal=format_dms(ketu_sid),
    )

    all_swieph = all(bool(rf & swe.FLG_SWIEPH) and not bool(rf & swe.FLG_MOSEPH) for rf in observed_retflags)
    actual_mode = "SWIEPH" if all_swieph else "MOSEPH"
    if not all_swieph and fallback_reason is None:
        fallback_reason = "Swiss Ephemeris returned FLG_MOSEPH fallback for one or more bodies."
    if fallback_reason:
        warnings.append(fallback_reason)

    if abs(latitude) > 66.5 and house_system == "placidus":
        warnings.append(
            f"Polar latitude ({latitude}°) can cause Placidus house cusps to degenerate; consider Whole Sign or Equal."
        )

    hsys = HOUSE_SYSTEM_BYTES.get(house_system, b"W")
    try:
        cusps, ascmc = swe.houses_ex(jd_ut, latitude, longitude, hsys)
    except swe.Error as exc:
        warnings.append(
            f"House system '{house_system}' failed at latitude {latitude}° ({exc}); falling back to Whole Sign for cusp display."
        )
        cusps, ascmc = swe.houses_ex(jd_ut, latitude, longitude, b"W")
        house_system = "whole_sign"
    asc_trop = normalize_0_360(ascmc[0])
    mc_trop = normalize_0_360(ascmc[1])
    asc_sid = normalize_0_360(asc_trop - ayanamsa_val)
    mc_sid = normalize_0_360(mc_trop - ayanamsa_val)

    if house_system == "whole_sign":
        asc_sign_start = int(asc_sid // 30.0) * 30.0
        cusps_sid = [normalize_0_360(asc_sign_start + i * 30.0) for i in range(12)]
    else:
        cusps_sid = [normalize_0_360(float(c) - ayanamsa_val) for c in cusps[:12]]

    return AstronomicalSnapshot(
        local_iso=local_dt.isoformat(),
        utc_iso=utc_dt.isoformat(),
        timezone_id=timezone_id,
        utc_offset_str=utc_offset_str,
        julian_day_ut=jd_ut,
        delta_t_sec=delta_t_sec,
        ayanamsa_id=ayanamsa_id,
        ayanamsa_value=round(ayanamsa_val, 6),
        zodiac_type=zodiac_type,
        node_model=node_model,
        house_system=house_system,
        ephemeris_name="Swiss Ephemeris",
        ephemeris_version=swe.version,
        ephemeris_mode=actual_mode,
        ephemeris_fallback_used=(actual_mode == "MOSEPH"),
        ephemeris_directory=ephe_cfg["ephemeris_directory"],
        active_ephemeris_flags=observed_retflags[0] if observed_retflags else 0,
        fallback_reason=fallback_reason,
        coordinate_origin="geocentric",
        position_type="apparent",
        equinox_convention="true_equinox_of_date",
        time_scale="UT1/TT (Delta T applied)",
        ascendant_tropical=asc_trop,
        ascendant_sidereal=asc_sid,
        mc_tropical=mc_trop,
        mc_sidereal=mc_sid,
        house_cusps_sidereal=cusps_sid,
        planets=planets,
        warnings=warnings,
    )


def compute_time_sensitivity(
    *,
    date_str: str,
    time_str: str,
    timezone_id: str,
    latitude: float,
    longitude: float,
    ayanamsa_id: str,
    window_minutes: int,
) -> dict:
    """Check whether Lagna Rashi or D9 Lagna changes within ±window_minutes of birth time."""
    if window_minutes <= 0:
        return {"window_minutes": 0, "lagna_changes": False, "navamsa_lagna_changes": False}

    local_dt, _, _ = local_to_utc(date_str, time_str, timezone_id)
    signs = set()
    d9_signs = set()
    for delta in (-window_minutes, 0, window_minutes):
        dt = local_dt + timedelta(minutes=delta)
        snap = compute_sky_snapshot(
            date_str=dt.strftime("%Y-%m-%d"),
            time_str=dt.strftime("%H:%M:%S"),
            timezone_id=timezone_id,
            latitude=latitude,
            longitude=longitude,
            ayanamsa_id=ayanamsa_id,
        )
        signs.add(int(snap.ascendant_sidereal // 30.0) + 1)
        d9_signs.add((int(snap.ascendant_sidereal // (30.0 / 9.0)) % 12) + 1)
    return {
        "window_minutes": window_minutes,
        "lagna_changes": len(signs) > 1,
        "navamsa_lagna_changes": len(d9_signs) > 1,
    }


def compute_rise_set(
    *,
    date_str: str,
    timezone_id: str,
    latitude: float,
    longitude: float,
    body: int = swe.SUN,
    sunrise_convention: str = "apparent_center",
) -> dict[str, str | None]:
    """Compute rise and set ISO timestamps for Sun or Moon on a local civil date."""
    _, utc_midnight, _ = local_to_utc(date_str, "00:00:00", timezone_id)
    jd_start = datetime_to_jd_ut(utc_midnight)
    geopos = (longitude, latitude, 0.0)
    disc_flag = swe.BIT_DISC_CENTER if sunrise_convention == "apparent_center" else 0

    ephe_cfg = resolve_ephemeris_config()
    year = int(date_str.split("-")[0])
    in_range = SUPPORTED_START_YEAR <= year <= SUPPORTED_END_YEAR
    rise_flag = swe.FLG_SWIEPH if (ephe_cfg["swieph_ready"] and in_range) else swe.FLG_MOSEPH
    rise_res = swe.rise_trans(jd_start, body, swe.CALC_RISE | disc_flag, geopos, 0.0, 0.0, rise_flag)
    set_res = swe.rise_trans(jd_start, body, swe.CALC_SET | disc_flag, geopos, 0.0, 0.0, rise_flag)

    rise_iso = jd_ut_to_iso(rise_res[1][0], timezone_id) if rise_res[0] == 0 else None
    set_iso = jd_ut_to_iso(set_res[1][0], timezone_id) if set_res[0] == 0 else None
    return {"rise": rise_iso, "set": set_iso}
