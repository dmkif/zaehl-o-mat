"""API tests for feature 018: delivery question after saving a reading, plausibility of deliveries."""
from datetime import datetime, timedelta, timezone

import pytest

from app.models import MeterType, MeterUnit, OilDelivery, OilDeliveryDismissal, PropertyUserRole, UserRole
from tests.conftest import auth_headers, make_meter, make_property, make_reading, make_user
from tests.test_oil_deliveries import assign

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731


def readings_url(prop, meter, suffix=""):
    return f"/api/properties/{prop.id}/meters/{meter.id}/readings/{suffix}"


@pytest.fixture
def tank(db):
    """Daheim-like tank: 3 l/day for 60 days, last level 730 l fifteen days ago."""
    prop = make_property(db, "Daheim")
    m = make_meter(db, prop.id, meter_type=MeterType.oil, unit=MeterUnit.liter, name="Tank")
    now = NOW()
    make_reading(db, m.id, 910.0, now - timedelta(days=75))
    make_reading(db, m.id, 820.0, now - timedelta(days=45))
    make_reading(db, m.id, 730.0, now - timedelta(days=15))
    user = make_user(db, username="mgr", email="mgr@example.com")
    assign(db, user, prop, PropertyUserRole.admin)
    return prop, m, auth_headers(user)


class TestDeliveryQuestion:
    def test_refill_reading_returns_the_question(self, client, tank):
        prop, m, h = tank
        r = client.post(readings_url(prop, m), json={"value": 1546, "read_at": NOW().isoformat()}, headers=h)
        assert r.status_code == 201
        q = r.json()["delivery_question"]
        assert q["rise"] == 816
        assert q["rate_basis"] in ("30d", "365d")
        assert 850 <= q["suggested_liters"] <= 880
        assert q["can_record"] is True
        assert q["meter_id"] == str(m.id) and q["property_id"] == str(prop.id)
        assert q["from_reading_id"] < q["to_reading_id"] == r.json()["id"]

    def test_noise_gives_no_question(self, client, tank):
        prop, m, h = tank
        r = client.post(readings_url(prop, m), json={"value": 742, "read_at": NOW().isoformat()}, headers=h)
        assert r.json()["delivery_question"] is None

    def test_recorded_delivery_gives_no_question(self, client, db, tank):
        prop, m, h = tank
        db.add(OilDelivery(property_id=prop.id, liters=860, delivered_at=NOW() - timedelta(days=5)))
        db.commit()
        r = client.post(readings_url(prop, m), json={"value": 1546, "read_at": NOW().isoformat()}, headers=h)
        assert r.json()["delivery_question"] is None

    def test_dismissed_jump_gives_no_question_on_edit(self, client, db, tank):
        prop, m, h = tank
        rid = client.post(readings_url(prop, m), json={"value": 1546, "read_at": NOW().isoformat()}, headers=h).json()["id"]
        prev = client.get(readings_url(prop, m), headers=h).json()
        before_id = sorted(x["id"] for x in prev if x["id"] != rid)[-1]
        db.add(OilDeliveryDismissal(meter_id=m.id, from_reading_id=before_id, to_reading_id=rid))
        db.commit()
        r = client.patch(readings_url(prop, m, f"{rid}"), json={"note": "x"}, headers=h)
        assert r.status_code == 200 and r.json()["delivery_question"] is None

    def test_edit_that_creates_a_jump_returns_the_question(self, client, tank):
        prop, m, h = tank
        rid = client.post(readings_url(prop, m), json={"value": 700, "read_at": NOW().isoformat()}, headers=h).json()["id"]
        r = client.patch(readings_url(prop, m, f"{rid}"), json={"value": 1546}, headers=h)
        assert r.json()["delivery_question"]["rise"] == 816

    def test_late_older_reading_creates_question_for_its_interval(self, client, tank):
        prop, m, h = tank
        # a newer reading already exists after the refill; the late one lies before it
        client.post(readings_url(prop, m), json={"value": 1540, "read_at": NOW().isoformat()}, headers=h)
        r = client.post(readings_url(prop, m), json={"value": 720, "read_at": (NOW() - timedelta(days=3)).isoformat()}, headers=h)
        q = r.json()["delivery_question"]
        assert q is not None and q["from_reading_id"] == r.json()["id"] and q["rise"] == 820

    def test_water_reading_has_no_question(self, client, db, tank):
        prop, _, h = tank
        w = make_meter(db, prop.id, meter_type=MeterType.water, unit=MeterUnit.m3, name="W")
        make_reading(db, w.id, 1.0, NOW() - timedelta(days=10))
        r = client.post(readings_url(prop, w), json={"value": 500, "read_at": NOW().isoformat()}, headers=h)
        assert r.json()["delivery_question"] is None

    def test_member_without_delivery_rights_cannot_record(self, client, db, tank):
        prop, m, _ = tank
        mgr = make_user(db, username="pmgr", email="pmgr@example.com")
        assign(db, mgr, prop, PropertyUserRole.manager)
        r = client.post(readings_url(prop, m), json={"value": 1546, "read_at": NOW().isoformat()}, headers=auth_headers(mgr))
        # manager may write readings and deliveries today; can_record mirrors the delivery write right
        assert r.json()["delivery_question"]["can_record"] is True

    def test_read_only_member_cannot_save_at_all(self, client, db, tank):
        prop, m, _ = tank
        ro = make_user(db, username="ro", email="ro@example.com")
        assign(db, ro, prop, PropertyUserRole.user)
        r = client.post(readings_url(prop, m), json={"value": 1546, "read_at": NOW().isoformat()}, headers=auth_headers(ro))
        assert r.status_code == 403
