"""Pure tests for app.services.delivery_checks (feature 018)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.services.consumption_stats import intervals_from_readings
from app.services.delivery_checks import current_rate, plausibility, suggest_delivery
from tests.test_consumption_stats import at, rs

UTC = timezone.utc
OCT7 = datetime(2026, 10, 7, 9, 1, tzinfo=UTC)
OCT22 = datetime(2026, 10, 22, 20, 49, tzinfo=UTC)


class TestCurrentRate:
    def test_prefers_the_30_day_rate(self):
        ivs = intervals_from_readings(rs((0, at(0)), (100, at(100)), (260, at(120))))
        rate, basis = current_rate(ivs, at(120))
        assert basis == "30d"
        assert rate == pytest.approx(260 / 120, rel=1e-3)  # the 100-day interval ends inside the window

    def test_falls_back_to_the_yearly_rate(self):
        ivs = intervals_from_readings(rs((0, at(0)), (100, at(50))))
        rate, basis = current_rate(ivs, at(200))
        assert basis == "365d" and rate == pytest.approx(2.0)

    def test_none_without_known_intervals(self):
        assert current_rate([], at(10)) == (None, None)


class TestSuggestDelivery:
    def test_october_case(self):
        s = suggest_delivery(730, 1546, OCT7, OCT22, 3.574)
        assert s["rise"] == 816
        assert s["estimated_consumption"] == 55
        assert s["suggested_liters"] == 871

    def test_without_rate_the_rise_only(self):
        s = suggest_delivery(730, 1546, OCT7, OCT22, None)
        assert s == {"rise": 816, "estimated_consumption": None, "suggested_liters": 816}

    def test_same_day_reading_adds_almost_nothing(self):
        s = suggest_delivery(500, 1300, OCT7, OCT7 + timedelta(hours=2), 3.0)
        assert s["suggested_liters"] == 800


class TestPlausibility:
    def test_october_800_litres_is_too_little(self):
        p = plausibility(800, 730, 1546, OCT7, OCT22, 3.0, confirmed=False)
        assert p["state"] == "marked" and p["direction"] == "too_little"
        assert p["expected_liters"] == 862
        assert p["difference"] == -62

    def test_within_tolerance_fits(self):
        p = plausibility(850, 730, 1546, OCT7, OCT22, 3.0, confirmed=False)
        assert p["state"] == "fits" and p["direction"] is None

    def test_tolerance_is_at_least_20_litres(self):
        assert plausibility(842, 730, 1546, OCT7, OCT22, 3.0, confirmed=False)["state"] == "fits"
        assert plausibility(841, 730, 1546, OCT7, OCT22, 3.0, confirmed=False)["state"] == "marked"

    def test_tolerance_grows_with_large_deliveries(self):
        # 2 % of 3000 l = 60 l
        p = plausibility(3000, 100, 3050, OCT7, OCT22, 0.0, confirmed=False)
        assert p["state"] == "fits"

    def test_too_much(self):
        p = plausibility(1000, 730, 1546, OCT7, OCT22, 3.0, confirmed=False)
        assert p["state"] == "marked" and p["direction"] == "too_much"

    def test_confirmed_deviation_is_accepted(self):
        p = plausibility(800, 730, 1546, OCT7, OCT22, 3.0, confirmed=True)
        assert p["state"] == "accepted" and p["direction"] == "too_little"

    def test_unknown_without_interval(self):
        p = plausibility(800, None, None, None, None, 3.0, confirmed=False)
        assert p == {"state": "unknown", "expected_liters": None, "difference": None, "direction": None}

    def test_without_rate_expected_is_the_rise(self):
        p = plausibility(816, 730, 1546, OCT7, OCT22, None, confirmed=False)
        assert p["state"] == "fits" and p["expected_liters"] == 816
