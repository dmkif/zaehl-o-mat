"""
Oil delivery question and plausibility (feature 018).

Pure functions: the caller loads readings, intervals and deliveries.

- current_rate: the consumption rate used to estimate what was burnt between two
  readings: the 30-day rate (feature 015) if there is one, else the yearly rate.
- suggest_delivery: a delivery refills what was used in the meantime as well, so the
  suggested amount is the level rise plus rate x days of the interval.
- plausibility: a recorded amount that is further than the gauge tolerance away from
  that expectation is marked (too little / too much) until the operator corrects it
  or confirms it.
"""
from datetime import datetime
from typing import Iterable, Optional

from app.services.consumption_stats import recent_rate, yearly_rate
from app.services.oil_consumption import Interval, _utc

TOLERANCE_MIN_LITERS = 20.0
TOLERANCE_FRACTION = 0.02


def current_rate(intervals: Iterable[Interval], now: datetime) -> tuple[Optional[float], Optional[str]]:
    """(litres per day, "30d" | "365d") or (None, None) without known intervals."""
    ivs = list(intervals)
    recent = recent_rate(ivs, now)
    if recent is not None:
        return recent, "30d"
    yearly = yearly_rate(ivs)
    if yearly is not None:
        return yearly, "365d"
    return None, None


def _days(from_at: datetime, to_at: datetime) -> float:
    return max(0.0, (_utc(to_at) - _utc(from_at)).total_seconds() / 86400)


def suggest_delivery(before: float, after: float, from_at: datetime, to_at: datetime,
                     rate: Optional[float]) -> dict:
    rise = round(after - before)
    if rate is None:
        return {"rise": rise, "estimated_consumption": None, "suggested_liters": rise}
    used = rate * _days(from_at, to_at)
    return {"rise": rise, "estimated_consumption": round(used), "suggested_liters": round(after - before + used)}


def tolerance(liters: float) -> float:
    return max(TOLERANCE_MIN_LITERS, TOLERANCE_FRACTION * liters)


def plausibility(liters: float, before: Optional[float], after: Optional[float],
                 from_at: Optional[datetime], to_at: Optional[datetime],
                 rate: Optional[float], confirmed: bool) -> dict:
    """State of a recorded delivery against the readings around it.

    before/after: tank levels of the interval the delivery falls into (None when the
    delivery has no reading on both sides yet -> "unknown")."""
    if before is None or after is None or from_at is None or to_at is None:
        return {"state": "unknown", "expected_liters": None, "difference": None, "direction": None}
    expected = suggest_delivery(before, after, from_at, to_at, rate)["suggested_liters"]
    difference = round(float(liters) - expected)
    if abs(difference) <= tolerance(float(liters)):
        return {"state": "fits", "expected_liters": expected, "difference": difference, "direction": None}
    direction = "too_little" if difference < 0 else "too_much"
    state = "accepted" if confirmed else "marked"
    return {"state": state, "expected_liters": expected, "difference": difference, "direction": direction}
