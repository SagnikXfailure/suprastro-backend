"""Aspects (Parashari Graha Drishti & Jaimini Rashi Drishti) and Dignity Engine."""
from __future__ import annotations


PARASHARI_SPECIAL_ASPECTS = {
    "graha.mangala": [4, 8],
    "graha.guru": [5, 9],
    "graha.shani": [3, 10],
}


def compute_parashari_graha_drishti(
    graha_id: str,
    from_house: int,
    include_node_special_aspects: bool = False,
) -> list[int]:
    """Return houses (1-12) aspected by a graha under Parashari Graha Drishti."""
    if graha_id in {"graha.rahu", "graha.ketu"} and not include_node_special_aspects:
        # 7th aspect only (or configurable)
        offsets = [7]
    elif graha_id in {"graha.rahu", "graha.ketu"} and include_node_special_aspects:
        offsets = [5, 7, 9]
    else:
        offsets = [7] + PARASHARI_SPECIAL_ASPECTS.get(graha_id, [])
    return sorted({((from_house - 1 + off - 1) % 12) + 1 for off in offsets})


def compute_jaimini_rashi_drishti(rashi_order: int) -> list[int]:
    """
    Compute Jaimini Rashi Drishti (sign aspects) for a sign order 1..12.
    - Movable (1,4,7,10): aspects Fixed (2,5,8,11) except adjacent.
    - Fixed (2,5,8,11): aspects Movable (1,4,7,10) except adjacent.
    - Dual (3,6,9,12): aspects other Dual signs.
    """
    mod = (rashi_order - 1) % 3
    if mod == 0:  # Movable
        fixed = [2, 5, 8, 11]
        adj = (rashi_order % 12) + 1
        return [s for s in fixed if s != adj]
    if mod == 1:  # Fixed
        movable = [1, 4, 7, 10]
        adj = ((rashi_order - 2) % 12) + 1
        return [s for s in movable if s != adj]
    # Dual
    dual = [3, 6, 9, 12]
    return [s for s in dual if s != rashi_order]
