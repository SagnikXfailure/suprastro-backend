"""Core astronomical angle and formatting utilities."""
from __future__ import annotations

import math


def normalize_0_360(deg: float) -> float:
    """Normalize an angle in degrees to [0, 360)."""
    res = math.fmod(deg, 360.0)
    if res < 0.0:
        res += 360.0
    if abs(res - 360.0) < 1e-12:
        res = 0.0
    return res


def normalize_signed_180(deg: float) -> float:
    """Normalize an angle in degrees to (-180, 180]."""
    res = normalize_0_360(deg)
    if res > 180.0:
        res -= 360.0
    return res


def wraparound_difference(a: float, b: float) -> float:
    """Signed shortest angular difference (a - b) in (-180, 180]."""
    return normalize_signed_180(a - b)


def format_dms(deg: float) -> str:
    """Format decimal degrees as DD°MM′SS″."""
    d_norm = normalize_0_360(deg)
    d = int(d_norm)
    rem = (d_norm - d) * 60.0
    m = int(rem)
    s = int(round((rem - m) * 60.0))
    if s >= 60:
        s -= 60
        m += 1
    if m >= 60:
        m -= 60
        d = (d + 1) % 360
    return f"{d:02d}°{m:02d}′{s:02d}″"
