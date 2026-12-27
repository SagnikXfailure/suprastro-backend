"""High-precision Decimal Dasha Timing Engine: Vimshottari (4 levels) + Yogini."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, getcontext

getcontext().prec = 28

VIMSHOTTARI_SEQUENCE: list[tuple[str, float]] = [
    ("Ketu", 7.0),
    ("Venus", 20.0),
    ("Sun", 6.0),
    ("Moon", 10.0),
    ("Mars", 7.0),
    ("Rahu", 18.0),
    ("Jupiter", 16.0),
    ("Saturn", 19.0),
    ("Mercury", 17.0),
]
VIMSHOTTARI_TOTAL = 120.0

YOGINI_SEQUENCE: list[tuple[str, float]] = [
    ("Mangala", 1.0),
    ("Pingala", 2.0),
    ("Dhanya", 3.0),
    ("Bhramari", 4.0),
    ("Bhadrika", 5.0),
    ("Ulka", 6.0),
    ("Siddha", 7.0),
    ("Sankata", 8.0),
]
YOGINI_TOTAL = 36.0


def _sub_periods_decimal(
    parent_lord: str,
    parent_start_days: Decimal,
    parent_end_days: Decimal,
    birth_dt: datetime,
    sequence: list[tuple[str, float]],
    total_years: float,
) -> list[dict]:
    lords = [x[0] for x in sequence]
    start_idx = lords.index(parent_lord)
    rotated = sequence[start_idx:] + sequence[:start_idx]
    span_days = parent_end_days - parent_start_days
    total_dec = Decimal(str(total_years))
    cur_days = parent_start_days
    out: list[dict] = []
    for lord, yrs in rotated:
        dur_days = span_days * (Decimal(str(yrs)) / total_dec)
        nxt_days = cur_days + dur_days
        s_dt = birth_dt + timedelta(days=float(cur_days))
        e_dt = birth_dt + timedelta(days=float(nxt_days))
        out.append({
            "lord": lord,
            "_start_days": cur_days,
            "_end_days": nxt_days,
            "_start_dt": s_dt,
            "_end_dt": e_dt,
        })
        cur_days = nxt_days
    return out


def compute_vimshottari_dasha(
    *,
    birth_utc_iso: str,
    moon_nakshatra_lord: str,
    remaining_fraction: float,
    year_length: float = 365.2425,
    max_depth: int = 3,
    target_utc_iso: str | None = None,
) -> dict:
    """Compute Vimshottari Mahadasha..Sookshma using high-precision Decimal day offsets."""
    birth_dt = datetime.fromisoformat(birth_utc_iso)
    if birth_dt.tzinfo is None:
        birth_dt = birth_dt.replace(tzinfo=timezone.utc)
    else:
        birth_dt = birth_dt.astimezone(timezone.utc)

    target_dt = datetime.fromisoformat(target_utc_iso).astimezone(timezone.utc) if target_utc_iso else datetime.now(timezone.utc)

    lords = [x[0] for x in VIMSHOTTARI_SEQUENCE]
    start_idx = lords.index(moon_nakshatra_lord)
    rotated = VIMSHOTTARI_SEQUENCE[start_idx:] + VIMSHOTTARI_SEQUENCE[:start_idx]

    yr_len = Decimal(str(year_length))
    rem_frac = Decimal(str(remaining_fraction))
    first_yrs = Decimal(str(rotated[0][1]))
    first_elapsed_days = (Decimal("1") - rem_frac) * first_yrs * yr_len
    cur_days = -first_elapsed_days

    mahadashas: list[dict] = []
    for i, (lord, yrs) in enumerate(rotated):
        end_days = cur_days + Decimal(str(yrs)) * yr_len
        actual_start_dt = birth_dt if i == 0 else (birth_dt + timedelta(days=float(cur_days)))
        end_dt = birth_dt + timedelta(days=float(end_days))

        md_entry: dict = {
            "level": 1,
            "lord": lord,
            "years": yrs,
            "start_utc": actual_start_dt.isoformat(),
            "end_utc": end_dt.isoformat(),
            "is_active": actual_start_dt <= target_dt < end_dt,
            "antardashas": [],
        }
        if max_depth >= 2:
            ads = _sub_periods_decimal(lord, cur_days, end_days, birth_dt, VIMSHOTTARI_SEQUENCE, VIMSHOTTARI_TOTAL)
            for ad in ads:
                if ad["_end_dt"] <= birth_dt:
                    continue
                ad_start = max(ad["_start_dt"], birth_dt)
                ad_dict = {
                    "level": 2,
                    "lord": ad["lord"],
                    "start_utc": ad_start.isoformat(),
                    "end_utc": ad["_end_dt"].isoformat(),
                    "is_active": ad_start <= target_dt < ad["_end_dt"],
                    "pratyantardashas": [],
                }
                if max_depth >= 3 and (ad_dict["is_active"] or i == 0):
                    pds = _sub_periods_decimal(ad["lord"], ad["_start_days"], ad["_end_days"], birth_dt, VIMSHOTTARI_SEQUENCE, VIMSHOTTARI_TOTAL)
                    for pd in pds:
                        if pd["_end_dt"] <= birth_dt:
                            continue
                        pd_start = max(pd["_start_dt"], birth_dt)
                        pd_dict = {
                            "level": 3,
                            "lord": pd["lord"],
                            "start_utc": pd_start.isoformat(),
                            "end_utc": pd["_end_dt"].isoformat(),
                            "is_active": pd_start <= target_dt < pd["_end_dt"],
                            "sookshma": [],
                        }
                        if max_depth >= 4 and pd_dict["is_active"]:
                            sks = _sub_periods_decimal(pd["lord"], pd["_start_days"], pd["_end_days"], birth_dt, VIMSHOTTARI_SEQUENCE, VIMSHOTTARI_TOTAL)
                            for sk in sks:
                                if sk["_end_dt"] <= birth_dt:
                                    continue
                                sk_start = max(sk["_start_dt"], birth_dt)
                                pd_dict["sookshma"].append({
                                    "level": 4,
                                    "lord": sk["lord"],
                                    "start_utc": sk_start.isoformat(),
                                    "end_utc": sk["_end_dt"].isoformat(),
                                    "is_active": sk_start <= target_dt < sk["_end_dt"],
                                })
                        ad_dict["pratyantardashas"].append(pd_dict)
                md_entry["antardashas"].append(ad_dict)
        mahadashas.append(md_entry)
        cur_days = end_days

    active_chain = []
    for md in mahadashas:
        if md["is_active"]:
            active_chain.append(md["lord"])
            for ad in md["antardashas"]:
                if ad["is_active"]:
                    active_chain.append(ad["lord"])
                    for pd in ad["pratyantardashas"]:
                        if pd["is_active"]:
                            active_chain.append(pd["lord"])
                            for sk in pd["sookshma"]:
                                if sk["is_active"]:
                                    active_chain.append(sk["lord"])

    return {
        "system": "Vimshottari Dasha",
        "system_id": "dasha.vimshottari",
        "school_id": "school.parashari",
        "cycle_years": VIMSHOTTARI_TOTAL,
        "year_length_days": year_length,
        "starting_lord": moon_nakshatra_lord,
        "remaining_fraction_at_birth": remaining_fraction,
        "active_chain": active_chain,
        "mahadashas": mahadashas,
    }


def compute_yogini_dasha(
    *,
    birth_utc_iso: str,
    moon_nakshatra_order: int,
    remaining_fraction: float,
    year_length: float = 365.2425,
) -> dict:
    """Separately versioned Yogini Dasha (36-year cycle) with Decimal precision."""
    birth_dt = datetime.fromisoformat(birth_utc_iso).astimezone(timezone.utc)
    start_idx = (moon_nakshatra_order + 3) % 8
    rotated = YOGINI_SEQUENCE[start_idx:] + YOGINI_SEQUENCE[:start_idx]
    yr_len = Decimal(str(year_length))
    first_yrs = Decimal(str(rotated[0][1]))
    cur_days = -((Decimal("1") - Decimal(str(remaining_fraction))) * first_yrs * yr_len)
    periods = []
    for i, (name, yrs) in enumerate(rotated):
        end_days = cur_days + Decimal(str(yrs)) * yr_len
        periods.append({
            "lord": name,
            "years": yrs,
            "start_utc": (birth_dt if i == 0 else birth_dt + timedelta(days=float(cur_days))).isoformat(),
            "end_utc": (birth_dt + timedelta(days=float(end_days))).isoformat(),
        })
        cur_days = end_days
    return {
        "system": "Yogini Dasha",
        "system_id": "dasha.yogini_dasa",
        "cycle_years": YOGINI_TOTAL,
        "year_length_days": year_length,
        "periods": periods,
    }
