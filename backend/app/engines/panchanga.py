"""Panchanga Engine: Vara, Tithi, Nakshatra, Yoga, Karana (60-table) + Exact Transition Times."""
from __future__ import annotations

from datetime import datetime, timedelta
import swisseph as swe

from app.astronomy.ephemeris import (
    SUPPORTED_END_YEAR,
    SUPPORTED_START_YEAR,
    compute_rise_set,
    compute_sky_snapshot,
    get_ayanamsa,
    jd_ut_to_iso,
    resolve_ephemeris_config,
)
from app.astronomy.math_utils import normalize_0_360, wraparound_difference

VARAS = [
    ("Ravivāra", "Sunday", "Sun"),
    ("Somavāra", "Monday", "Moon"),
    ("Maṅgalavāra", "Tuesday", "Mars"),
    ("Budhavāra", "Wednesday", "Mercury"),
    ("Guruvāra", "Thursday", "Jupiter"),
    ("Śukravāra", "Friday", "Venus"),
    ("Śanivāra", "Saturday", "Saturn"),
]

TITHI_NAMES = [
    "Pratipadā", "Dvitīyā", "Tṛtīyā", "Caturthī", "Pañcamī",
    "Ṣaṣṭhī", "Saptamī", "Aṣṭamī", "Navamī", "Daśamī",
    "Ekādaśī", "Dvādaśī", "Trayodaśī", "Caturdaśī", "Pūrṇimā",
]

YOGA_NAMES = [
    "Viṣkambha", "Prīti", "Āyuṣmān", "Saubhāgya", "Śobhana", "Atigaṇḍa", "Sukarmā",
    "Dhṛti", "Śūla", "Gaṇḍa", "Vṛddhi", "Dhruva", "Vyāghāta", "Harṣaṇa", "Vajra",
    "Siddhi", "Vyatīpāta", "Varīyān", "Parigha", "Śiva", "Siddha", "Sādhya",
    "Śubha", "Śukla", "Brahma", "Indra", "Vaidhṛti",
]

REPEATING_KARANAS = ["Bava", "Bālava", "Kaulava", "Taitila", "Gara", "Vaṇij", "Viṣṭi (Bhadrā)"]

KARANA_60_TABLE: list[str] = (
    ["Kiṃstughna"]
    + [REPEATING_KARANAS[i % 7] for i in range(56)]
    + ["Śakuni", "Catuṣpāda", "Nāga"]
)

RAHU_KALAM_PART = {6: 8, 0: 2, 1: 7, 2: 5, 3: 6, 4: 4, 5: 3}
YAMAGANDA_PART = {6: 5, 0: 4, 1: 3, 2: 2, 3: 1, 4: 7, 5: 6}
GULIKA_PART = {6: 7, 0: 6, 1: 5, 2: 4, 3: 3, 4: 2, 5: 1}


def _sun_moon_sidereal(jd_ut: float, ayanamsa_id: str) -> tuple[float, float]:
    cfg = resolve_ephemeris_config()
    y, _, _, _, _, _ = swe.jdut1_to_utc(jd_ut, swe.GREG_CAL)
    flag = swe.FLG_SWIEPH if (cfg["swieph_ready"] and SUPPORTED_START_YEAR <= y <= SUPPORTED_END_YEAR) else swe.FLG_MOSEPH
    aya = get_ayanamsa(jd_ut, ayanamsa_id)
    s_xx, _ = swe.calc_ut(jd_ut, swe.SUN, flag)
    m_xx, _ = swe.calc_ut(jd_ut, swe.MOON, flag)
    return normalize_0_360(s_xx[0] - aya), normalize_0_360(m_xx[0] - aya)


def _find_crossing_jd(
    jd_ref: float,
    target_deg: float,
    mode: str,
    ayanamsa_id: str,
    direction: int,
) -> float:
    """Find JD(UT) where angle function crosses target_deg (forward=+1 or backward=-1)."""
    def val(jd: float) -> float:
        sun, moon = _sun_moon_sidereal(jd, ayanamsa_id)
        if mode == "elongation":
            ang = normalize_0_360(moon - sun)
        elif mode == "moon":
            ang = moon
        else:
            ang = normalize_0_360(sun + moon)
        return wraparound_difference(ang, target_deg)

    step = 0.05 * direction  # ~1.2 hours
    jd_a = jd_ref
    v_a = val(jd_a)
    jd_b = jd_a + step
    for _ in range(48):  # up to ~2.4 days search window
        v_b = val(jd_b)
        if (direction > 0 and v_a <= 0.0 <= v_b and (v_b - v_a) < 180.0) or (
            direction < 0 and v_b <= 0.0 <= v_a and (v_a - v_b) < 180.0
        ):
            lo, hi = (jd_a, jd_b) if jd_a < jd_b else (jd_b, jd_a)
            v_lo = val(lo)
            for _ in range(28):  # ~0.3 second precision
                mid = 0.5 * (lo + hi)
                v_mid = val(mid)
                if (v_lo <= 0.0 <= v_mid) or (v_lo >= 0.0 >= v_mid):
                    hi = mid
                else:
                    lo = mid
                    v_lo = v_mid
            return 0.5 * (lo + hi)
        jd_a, v_a = jd_b, v_b
        jd_b += step
    return jd_ref


def compute_panchanga_elements(sun_sidereal: float, moon_sidereal: float) -> dict:
    """Compute Tithi, Nakshatra index, Yoga, and Karana from Sun & Moon sidereal longitudes."""
    elongation = normalize_0_360(moon_sidereal - sun_sidereal)
    tithi_index = min(30, int(elongation // 12.0) + 1)

    paksha = "Śukla Pakṣa" if tithi_index <= 15 else "Kṛṣṇa Pakṣa"
    if tithi_index == 15:
        tithi_name = "Pūrṇimā"
    elif tithi_index == 30:
        tithi_name = "Amāvāsyā"
    else:
        tithi_name = TITHI_NAMES[(tithi_index - 1) % 15]

    nak_span = 360.0 / 27.0
    nak_index = min(27, int(normalize_0_360(moon_sidereal) // nak_span) + 1)
    yoga_sum = normalize_0_360(sun_sidereal + moon_sidereal)
    yoga_index = min(27, int(yoga_sum // nak_span) + 1)

    karana_index = min(60, int(elongation // 6.0) + 1)
    karana_name = KARANA_60_TABLE[karana_index - 1]

    return {
        "elongation_deg": round(elongation, 4),
        "tithi_index": tithi_index,
        "tithi_name": tithi_name,
        "paksha": paksha,
        "nakshatra_index": nak_index,
        "yoga_index": yoga_index,
        "yoga_name": YOGA_NAMES[yoga_index - 1],
        "karana_index": karana_index,
        "karana_name": karana_name,
        "lunar_phase_pct": round((1.0 - abs(180.0 - elongation) / 180.0) * 100.0, 2),
    }


def compute_daily_panchanga(
    *,
    date_str: str,
    time_str: str = "06:00:00",
    timezone_id: str = "Asia/Kolkata",
    latitude: float = 28.6139,
    longitude: float = 77.2090,
    ayanamsa_id: str = "lahiri",
    calendar_system: str = "amanta",
) -> dict:
    """Compute complete daily Panchanga with exact transition timestamps, rise/set, and Kalams."""
    sun_rs = compute_rise_set(date_str=date_str, timezone_id=timezone_id, latitude=latitude, longitude=longitude, body=swe.SUN)
    moon_rs = compute_rise_set(date_str=date_str, timezone_id=timezone_id, latitude=latitude, longitude=longitude, body=swe.MOON)

    snap = compute_sky_snapshot(
        date_str=date_str,
        time_str=time_str,
        timezone_id=timezone_id,
        latitude=latitude,
        longitude=longitude,
        ayanamsa_id=ayanamsa_id,
    )
    sun_lon = snap.planets["graha.surya"].sidereal_longitude
    moon_lon = snap.planets["graha.chandra"].sidereal_longitude
    elements = compute_panchanga_elements(sun_lon, moon_lon)

    jd_ref = snap.julian_day_ut
    t_idx = elements["tithi_index"]
    n_idx = elements["nakshatra_index"]
    y_idx = elements["yoga_index"]
    k_idx = elements["karana_index"]
    nak_span = 360.0 / 27.0

    transitions = {
        "tithi": {
            "start": jd_ut_to_iso(_find_crossing_jd(jd_ref, normalize_0_360((t_idx - 1) * 12.0), "elongation", ayanamsa_id, -1), timezone_id),
            "end": jd_ut_to_iso(_find_crossing_jd(jd_ref, normalize_0_360(t_idx * 12.0), "elongation", ayanamsa_id, 1), timezone_id),
        },
        "nakshatra": {
            "start": jd_ut_to_iso(_find_crossing_jd(jd_ref, normalize_0_360((n_idx - 1) * nak_span), "moon", ayanamsa_id, -1), timezone_id),
            "end": jd_ut_to_iso(_find_crossing_jd(jd_ref, normalize_0_360(n_idx * nak_span), "moon", ayanamsa_id, 1), timezone_id),
        },
        "yoga": {
            "start": jd_ut_to_iso(_find_crossing_jd(jd_ref, normalize_0_360((y_idx - 1) * nak_span), "yoga", ayanamsa_id, -1), timezone_id),
            "end": jd_ut_to_iso(_find_crossing_jd(jd_ref, normalize_0_360(y_idx * nak_span), "yoga", ayanamsa_id, 1), timezone_id),
        },
        "karana": {
            "start": jd_ut_to_iso(_find_crossing_jd(jd_ref, normalize_0_360((k_idx - 1) * 6.0), "elongation", ayanamsa_id, -1), timezone_id),
            "end": jd_ut_to_iso(_find_crossing_jd(jd_ref, normalize_0_360(k_idx * 6.0), "elongation", ayanamsa_id, 1), timezone_id),
        },
    }

    local_dt = datetime.fromisoformat(snap.local_iso)
    py_wd = local_dt.weekday()
    vara_idx = (py_wd + 1) % 7
    vara_sanskrit, vara_en, vara_lord = VARAS[vara_idx]

    rahu_kalam = None
    yamaganda = None
    gulika = None
    abhijit_muhurta = None
    if sun_rs["rise"] and sun_rs["set"]:
        sr = datetime.fromisoformat(sun_rs["rise"])
        ss = datetime.fromisoformat(sun_rs["set"])
        day_sec = (ss - sr).total_seconds()
        part_sec = day_sec / 8.0

        def _window(part_num: int) -> dict[str, str]:
            return {
                "start": (sr + timedelta(seconds=(part_num - 1) * part_sec)).isoformat(),
                "end": (sr + timedelta(seconds=part_num * part_sec)).isoformat(),
            }

        rahu_kalam = _window(RAHU_KALAM_PART[py_wd])
        yamaganda = _window(YAMAGANDA_PART[py_wd])
        gulika = _window(GULIKA_PART[py_wd])

        muh_sec = day_sec / 15.0
        abhijit_muhurta = {
            "start": (sr + timedelta(seconds=7 * muh_sec)).isoformat(),
            "end": (sr + timedelta(seconds=8 * muh_sec)).isoformat(),
        }

    return {
        "date": date_str,
        "time": time_str,
        "timezone_id": timezone_id,
        "latitude": latitude,
        "longitude": longitude,
        "ayanamsa_id": ayanamsa_id,
        "calendar_system": calendar_system,
        "vara": {"sanskrit": vara_sanskrit, "english": vara_en, "lord": vara_lord},
        "sunrise": sun_rs["rise"],
        "sunset": sun_rs["set"],
        "moonrise": moon_rs["rise"],
        "moonset": moon_rs["set"],
        "rahu_kalam": rahu_kalam,
        "yamaganda": yamaganda,
        "gulika_kalam": gulika,
        "abhijit_muhurta": abhijit_muhurta,
        "transitions": transitions,
        "sun_sidereal_longitude": round(sun_lon, 4),
        "moon_sidereal_longitude": round(moon_lon, 4),
        **elements,
    }
