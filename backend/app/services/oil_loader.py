"""Database glue for app.services.oil_consumption: loads what the calculation needs."""
import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import Meter, MeterType, OilDelivery, OilDeliveryDismissal
from app.services.reading_selection import counting_readings
from app.services.oil_consumption import (
    WINDOW_DAYS, ConsumptionResult, _utc, assign_deliveries, compute_oil_consumption,
)


def load_oil_results(
    db: Session, meters: list[Meter], now: datetime, window_days: int = WINDOW_DAYS
) -> dict[uuid.UUID, ConsumptionResult]:
    """Consumption result per oil meter (all given meters must be oil meters).

    Deliveries belong to the property; with several tanks in one property a delivery
    is applied to the tank that shows the largest rise (assign_deliveries).
    """
    since = now - timedelta(days=window_days)
    results: dict[uuid.UUID, ConsumptionResult] = {}
    by_property: dict[uuid.UUID, list[Meter]] = {}
    for m in sorted(meters, key=lambda m: m.name):
        by_property.setdefault(m.property_id, []).append(m)

    all_readings = counting_readings(db, [m.id for m in meters], since)
    for property_id, prop_meters in by_property.items():
        readings = {m.id: all_readings[m.id] for m in prop_meters}
        deliveries = db.query(OilDelivery).filter(OilDelivery.property_id == property_id).all()
        assigned = assign_deliveries(readings, deliveries)
        dismissed = {
            (d.from_reading_id, d.to_reading_id)
            for d in db.query(OilDeliveryDismissal)
            .filter(OilDeliveryDismissal.meter_id.in_([m.id for m in prop_meters]))
            .all()
        }
        for m in prop_meters:
            results[m.id] = compute_oil_consumption(readings[m.id], assigned[m.id], dismissed, now, window_days)
    return results


def load_delivery_plausibility(
    db: Session, property_ids: list[uuid.UUID], now: datetime
) -> dict[int, dict]:
    """Plausibility (feature 018) of every recorded delivery of the given properties.

    The delivery is placed on the tank feature 005 assigns it to and compared with the
    readings around it; the rate is the current rate of that tank. A delivery without a
    reading on both sides is "unknown"."""
    # Imported here: delivery_checks imports consumption_stats, which imports oil_consumption.
    from app.services.delivery_checks import current_rate, plausibility

    out: dict[int, dict] = {}
    if not property_ids:
        return out
    tanks = (
        db.query(Meter)
        .filter(Meter.property_id.in_(property_ids), Meter.meter_type == MeterType.oil,
                Meter.replaced_at.is_(None))
        .all()
    )
    deliveries = db.query(OilDelivery).filter(OilDelivery.property_id.in_(property_ids)).all()
    for d in deliveries:
        out[d.id] = {"property_id": d.property_id, **plausibility(d.liters, None, None, None, None, None, False)}
    results = load_oil_results(db, tanks, now)
    readings = counting_readings(db, [m.id for m in tanks], now - timedelta(days=10 * 365))
    for property_id in {m.property_id for m in tanks}:
        own = {m.id: readings[m.id] for m in tanks if m.property_id == property_id}
        assigned = assign_deliveries(own, [d for d in deliveries if d.property_id == property_id])
        for meter_id, tank_deliveries in assigned.items():
            points = sorted(own[meter_id], key=lambda r: (_utc(r.read_at), r.id))
            for d in tank_deliveries:
                at = _utc(d.delivered_at)
                pair = next(((p, c) for p, c in zip(points, points[1:]) if _utc(p.read_at) < at <= _utc(c.read_at)), None)
                if pair is None:
                    continue
                before, after = pair
                # The rate must not contain the interval under test: its balance is the very
                # thing being checked (a too small amount clamps it to 0 and drags the rate down).
                others = [iv for iv in results[meter_id].intervals
                          if (iv.from_id, iv.to_id) != (before.id, after.id)]
                rate, _ = current_rate(others, now)
                out[d.id] = {
                    "property_id": d.property_id,
                    **plausibility(float(d.liters), float(before.value), float(after.value),
                                   before.read_at, after.read_at, rate, d.amount_confirmed),
                }
    return out
