"""Bengal Solar Calendar (Bangabda), PAC Sankranti Rule, and Traditional Panjika Time Units."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import swisseph as swe

from app.astronomy.ephemeris import (
    SUPPORTED_END_YEAR,
    SUPPORTED_START_YEAR,
    compute_rise_set,
    datetime_to_jd_ut,
    get_ayanamsa,
    jd_ut_to_iso,
    local_to_utc,
)
from app.astronomy.ephemeris import resolve_ephemeris_config
from app.astronomy.math_utils import normalize_0_360, wraparound_difference
from app.engines.panchanga import compute_daily_panchanga
from app.importer.bengal_seed import BENGAL_MONTHS


def _sun_sidereal_lon(jd_ut: float, ayanamsa_id: str = "lahiri") -> float:
    cfg = resolve_ephemeris_config()
    y, _, _, _, _, _ = swe.jdut1_to_utc(jd_ut, swe.GREG_CAL)
    flag = swe.FLG_SWIEPH if (cfg["swieph_ready"] and SUPPORTED_START_YEAR <= y <= SUPPORTED_END_YEAR) else swe.FLG_MOSEPH
    aya = get_ayanamsa(jd_ut, ayanamsa_id)
    xx, _ = swe.calc_ut(jd_ut, swe.SUN, flag)
    return normalize_0_360(xx[0] - aya)


def to_danda_pala_vipala(target_iso: str, sunrise_iso: str) -> dict:
    """Convert a clock timestamp to sunrise-relative Daṇḍa (24m), Pala (24s), Vipala (0.4s)."""
    t_dt = datetime.fromisoformat(target_iso)
    s_dt = datetime.fromisoformat(sunrise_iso)
    diff_sec = (t_dt - s_dt).total_seconds()
    day_offset = 0
    while diff_sec < 0:
        diff_sec += 86400.0
        day_offset -= 1
    while diff_sec >= 86400.0:
        diff_sec -= 86400.0
        day_offset += 1

    total_vipalas = round(diff_sec / 0.4)
    danda = total_vipalas // 3600
    rem = total_vipalas % 3600
    pala = rem // 60
    vipala = rem % 60
    return {
        "danda": int(danda),
        "pala": int(pala),
        "vipala": int(vipala),
        "day_offset_from_sunrise": day_offset,
        "formatted": f"{int(danda)} Daṇḍa {int(pala)} Pala {int(vipala)} Vipala",
        "formatted_bn": f"{int(danda)} দণ্ড {int(pala)} পল {int(vipala)} বিপল",
    }


def find_latest_sankranti(
    jd_end: float,
    ayanamsa_id: str = "lahiri",
) -> tuple[int, float]:
    """Find the most recent solar Rashi ingress (0, 30, ..., 330 deg) on or before jd_end.
    Returns (rashi_index_0_to_11, jd_ut_of_ingress).
    """
    lon_end = _sun_sidereal_lon(jd_end, ayanamsa_id)
    rashi_idx = int(lon_end // 30.0) % 12
    target_deg = rashi_idx * 30.0

    # Walk backwards in 0.5-day steps up to 34 days to bracket target_deg
    jd_b = jd_end
    v_b = wraparound_difference(_sun_sidereal_lon(jd_b, ayanamsa_id), target_deg)
    for _ in range(70):
        jd_a = jd_b - 0.5
        v_a = wraparound_difference(_sun_sidereal_lon(jd_a, ayanamsa_id), target_deg)
        if v_a <= 0.0 <= v_b and (v_b - v_a) < 30.0:
            lo, hi = jd_a, jd_b
            v_lo = v_a
            for _ in range(28):
                mid = 0.5 * (lo + hi)
                v_mid = wraparound_difference(_sun_sidereal_lon(mid, ayanamsa_id), target_deg)
                if v_mid <= 0.0:
                    lo = mid
                    v_lo = v_mid
                else:
                    hi = mid
            return rashi_idx, 0.5 * (lo + hi)
        jd_b, v_b = jd_a, v_a
    return rashi_idx, jd_end


def _month_start_date_pac_bengal(
    sankranti_jd: float,
    timezone_id: str,
    latitude: float,
    longitude: float,
) -> tuple[datetime.date, str]:
    """Apply Government of India PAC Bengal solar-month-start rule:
    - If Sankranti occurs between sunrise and midnight of civil day D -> month starts on D + 1.
    - If Sankranti occurs after midnight (00:00..sunrise) on civil day D -> month starts on D + 1
      (which is 2 days after the preceding sunrise day D - 1).
    """
    sank_iso = jd_ut_to_iso(sankranti_jd, timezone_id)
    sank_dt = datetime.fromisoformat(sank_iso)
    sank_date = sank_dt.date()
    date_str = sank_date.isoformat()

    sun_rs = compute_rise_set(
        date_str=date_str,
        timezone_id=timezone_id,
        latitude=latitude,
        longitude=longitude,
        body=swe.SUN,
    )
    if sun_rs["rise"]:
        sr_dt = datetime.fromisoformat(sun_rs["rise"])
        if sank_dt >= sr_dt:
            # Between sunrise of sank_date and midnight -> begins on following day
            return sank_date + timedelta(days=1), "Sankranti between sunrise and midnight: month starts next civil day."
        else:
            # After midnight and before sunrise of sank_date -> begins on day after sank_date (next following day from previous sunrise)
            return sank_date + timedelta(days=1), "Sankranti after midnight (before sunrise): month starts on next following day."
    return sank_date + timedelta(days=1), "Standard sunrise-midnight fallback applied."


def compute_bengal_solar_date(
    *,
    date_str: str,
    timezone_id: str = "Asia/Kolkata",
    latitude: float = 22.5726,
    longitude: float = 88.3639,
    ayanamsa_id: str = "lahiri",
) -> dict:
    """Compute Bangabda (Bengali Solar Calendar) date using the PAC Bengal Sankranti rule."""
    tz = ZoneInfo(timezone_id)
    target_date = datetime.fromisoformat(date_str).date()
    _, utc_dt, _ = local_to_utc(date_str, "23:59:59", timezone_id)
    jd_end = datetime_to_jd_ut(utc_dt)

    rashi_idx, sank_jd = find_latest_sankranti(jd_end, ayanamsa_id)
    month_start, rule_note = _month_start_date_pac_bengal(sank_jd, timezone_id, latitude, longitude)

    # If target_date is before the computed month_start (Sankranti happened today or yesterday near midnight),
    # step back to the previous solar month's Sankranti.
    if target_date < month_start:
        rashi_idx, sank_jd = find_latest_sankranti(sank_jd - 2.0, ayanamsa_id)
        month_start, rule_note = _month_start_date_pac_bengal(sank_jd, timezone_id, latitude, longitude)

    bengali_day = (target_date - month_start).days + 1
    month_meta = BENGAL_MONTHS[rashi_idx]
    month_order = month_meta["order"]  # 1=Baisakha .. 12=Chaitra

    # Bangabda year: Gregorian year - 593 on/after Baisakha (or Jan-Mar? Baisakha starts mid-April)
    # Specifically, if month_order >= 1 and target_date >= April (or month_start in same year >= Apr), year - 593;
    # if target_date is Jan-Apr before Poila Boishakh (month_order in 9..12), year - 594.
    if month_order >= 9 and target_date.month <= 4:
        bangabda = target_date.year - 594
    else:
        bangabda = target_date.year - 593

    sank_local_iso = jd_ut_to_iso(sank_jd, timezone_id)
    return {
        "gregorian_date": date_str,
        "bangabda_year": bangabda,
        "month_order": month_order,
        "month_bengali": month_meta["bengali"],
        "month_transliteration": month_meta["transliteration"],
        "month_sanskrit": month_meta["sanskrit"],
        "solar_rashi": month_meta["solar_rashi"],
        "day": bengali_day,
        "month_start_gregorian": month_start.isoformat(),
        "sankranti_iso": sank_local_iso,
        "rule_applied": rule_note,
        "calendar_profile": "Traditional Bengali Solar Calendar (PAC / Drik)",
        "timezone_id": timezone_id,
    }


def compute_bengal_daily_panjika(
    *,
    date_str: str,
    latitude: float = 22.5726,
    longitude: float = 88.3639,
    timezone_id: str = "Asia/Kolkata",
    ayanamsa_id: str = "lahiri",
) -> dict:
    """Compute complete Bengali Daily Panjika with Bangabda solar date and Daṇḍa/Pala/Vipala timings."""
    daily = compute_daily_panchanga(
        date_str=date_str,
        time_str="06:00:00",
        timezone_id=timezone_id,
        latitude=latitude,
        longitude=longitude,
        ayanamsa_id=ayanamsa_id,
        calendar_system="bengal_solar_purnimanta",
    )
    solar = compute_bengal_solar_date(
        date_str=date_str,
        timezone_id=timezone_id,
        latitude=latitude,
        longitude=longitude,
        ayanamsa_id=ayanamsa_id,
    )

    panjika_units: dict = {}
    if daily.get("sunrise"):
        for key in ("tithi", "nakshatra", "yoga", "karana"):
            end_iso = daily["transitions"][key]["end"]
            panjika_units[key] = to_danda_pala_vipala(end_iso, daily["sunrise"])

    return {
        "solar_calendar": solar,
        "panchanga": daily,
        "traditional_units": panjika_units,
        "note": "Calculated using Swiss Ephemeris (Drik / Viśuddha Siddhānta-aligned Lahiri Ayanamsa). Surya Siddhanta almanacs may differ on boundary days.",
    }
