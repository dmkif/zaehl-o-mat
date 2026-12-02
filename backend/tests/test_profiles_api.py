"""Feature 019: profile CRUD, proposal and improvement endpoints (model stubbed)."""
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from app.models import MeterReadingProfile, MeterType, MeterUnit, PropertyUserRole, Reading
from app.services import llm_client
from tests.conftest import auth_headers, make_meter, make_property, make_user
from tests.test_ocr_endpoint import _JPEG
from tests.test_ocr_gateway_endpoint import gateway  # noqa: F401
from tests.test_oil_deliveries import assign

VALID = {"recognition": "Water meter MOM Corona", "instruction": "Read 5 drums and the dials.", "digits": 8, "decimals": 3}


@pytest.fixture
def setup(db, tmp_path):
    prop = make_property(db, "Casa")
    m = make_meter(db, prop.id, meter_type=MeterType.water, unit=MeterUnit.m3, name="MOM")
    admin = make_user(db, username="adm", email="adm@example.com")
    assign(db, admin, prop, PropertyUserRole.admin)
    return prop, m, admin, tmp_path


def url(prop, m, suffix=""):
    return f"/api/properties/{prop.id}/meters/{m.id}/profile{suffix}"


def photo_reading(db, m, tmp_path, value, days_ago):
    name = f"p{days_ago}.jpg"
    (tmp_path / name).write_bytes(_JPEG)
    r = Reading(meter_id=m.id, value=value, read_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
                image_path=f"uploads/{name}")
    db.add(r)
    db.commit()
    return r


class TestCrud:
    def test_put_get_delete(self, client, db, setup):
        prop, m, admin, _ = setup
        h = auth_headers(admin)
        r0 = client.get(url(prop, m), headers=h)
        assert r0.status_code == 200 and r0.json() is None
        r = client.put(url(prop, m), json=VALID, headers=h)
        assert r.status_code == 200 and r.json()["digits"] == 8
        assert client.get(url(prop, m), headers=h).json()["recognition"] == VALID["recognition"]
        assert client.put(url(prop, m), json={**VALID, "decimals": 4}, headers=h).json()["decimals"] == 4
        assert client.delete(url(prop, m), headers=h).status_code == 204
        assert client.get(url(prop, m), headers=h).json() is None

    def test_rights(self, client, db, setup):
        prop, m, admin, _ = setup
        client.put(url(prop, m), json=VALID, headers=auth_headers(admin))
        reader = make_user(db, username="reader", email="reader@example.com")
        assign(db, reader, prop, PropertyUserRole.user)
        manager = make_user(db, username="mgr", email="mgr@example.com")
        assign(db, manager, prop, PropertyUserRole.manager)
        stranger = make_user(db, username="str", email="str@example.com")
        assert client.get(url(prop, m), headers=auth_headers(reader)).status_code == 200
        assert client.put(url(prop, m), json=VALID, headers=auth_headers(reader)).status_code == 403
        assert client.put(url(prop, m), json=VALID, headers=auth_headers(manager)).status_code == 200
        assert client.get(url(prop, m), headers=auth_headers(stranger)).status_code in (403, 404)
        assert client.get(url(prop, m)).status_code == 401

    @pytest.mark.parametrize("bad", [
        {"recognition": "x" * 301}, {"instruction": "x" * 801}, {"digits": 13}, {"decimals": 7},
        {"register": "1.8.0; DROP"}, {"recognition": ""},
    ])
    def test_validation(self, client, setup, bad):
        prop, m, admin, _ = setup
        assert client.put(url(prop, m), json={**VALID, **bad}, headers=auth_headers(admin)).status_code == 422


class TestPropose:
    def test_returns_a_proposal_without_saving(self, client, db, setup):
        prop, m, admin, tmp_path = setup
        photo_reading(db, m, tmp_path, 110.731, 1)
        answer = json.dumps({"recognition": "Round water meter MOM", "instruction": "5 drums, 4 dials.",
                             "digits": 8, "decimals": 3, "register": None})
        with patch("app.services.profile_reading.llm_client.complete", return_value=answer):
            r = client.post(url(prop, m, "/propose"), json={}, headers=auth_headers(admin))
        assert r.status_code == 200 and r.json()["instruction"] == "5 drums, 4 dials."
        assert db.get(MeterReadingProfile, m.id) is None

    def test_no_photo_is_409(self, client, setup):
        prop, m, admin, _ = setup
        assert client.post(url(prop, m, "/propose"), json={}, headers=auth_headers(admin)).status_code == 409

    def test_no_model_is_503(self, client, db, setup, monkeypatch):
        prop, m, admin, tmp_path = setup
        photo_reading(db, m, tmp_path, 1.0, 1)
        monkeypatch.setattr(llm_client.settings, "gateway_base_url", "")
        assert client.post(url(prop, m, "/propose"), json={}, headers=auth_headers(admin)).status_code == 503

    def test_reader_cannot_propose(self, client, db, setup):
        prop, m, _, tmp_path = setup
        reader = make_user(db, username="r2", email="r2@example.com")
        assign(db, reader, prop, PropertyUserRole.user)
        assert client.post(url(prop, m, "/propose"), json={}, headers=auth_headers(reader)).status_code == 403


class SeqModel:
    """Reads by instruction: the old instruction misreads the corrected photo."""

    def __init__(self, new_instruction="5 drums (first is 0), 4 dials."):
        self.new = new_instruction

    def __call__(self, b64, prompt, schema, profile, timeout):
        if "Rewrite the instructions" in prompt:
            return json.dumps({"instruction": self.new})
        if self.new in prompt:
            return json.dumps({"reading": "00110.729", "register": None})
        return json.dumps({"reading": "01110.729", "register": None})


class TestImprove:
    def test_offers_a_better_profile_with_measurement(self, client, db, setup):
        prop, m, admin, tmp_path = setup
        client.put(url(prop, m), json=VALID, headers=auth_headers(admin))
        corrected = photo_reading(db, m, tmp_path, 1110.729, 1)
        with patch("app.services.profile_reading.llm_client.complete", SeqModel()):
            r = client.post(url(prop, m, "/improve"), json={"reading_id": corrected.id, "correct_value": "110.729"},
                            headers=auth_headers(admin))
        body = r.json()
        assert r.status_code == 200
        assert body["offer"] is True and body["proposed_ok"] == 1 and body["current_ok"] == 0
        assert body["proposal"]["instruction"].startswith("5 drums")
        assert db.get(MeterReadingProfile, m.id).instruction == VALID["instruction"]  # nothing saved

    def test_not_offered_when_worse_on_stored_photos(self, client, db, setup):
        prop, m, admin, tmp_path = setup
        client.put(url(prop, m), json=VALID, headers=auth_headers(admin))
        photo_reading(db, m, tmp_path, 1110.729, 5)  # the old instruction reads this one right
        corrected = photo_reading(db, m, tmp_path, 1110.729, 1)

        def model(b64, prompt, schema, profile, timeout):
            if "Rewrite the instructions" in prompt:
                return json.dumps({"instruction": "NEW"})
            return json.dumps({"reading": "99999.999" if "NEW" in prompt else "01110.729", "register": None})

        with patch("app.services.profile_reading.llm_client.complete", model):
            body = client.post(url(prop, m, "/improve"), json={"reading_id": corrected.id, "correct_value": "110.729"},
                               headers=auth_headers(admin)).json()
        assert body["offer"] is False and body["reason"] == "corrected_photo_still_wrong"

    def test_measures_at_most_10_photos(self, client, db, setup):
        prop, m, admin, tmp_path = setup
        client.put(url(prop, m), json=VALID, headers=auth_headers(admin))
        for d in range(2, 16):
            photo_reading(db, m, tmp_path, 1.0, d)
        corrected = photo_reading(db, m, tmp_path, 1.0, 1)
        with patch("app.services.profile_reading.llm_client.complete", SeqModel()):
            body = client.post(url(prop, m, "/improve"), json={"reading_id": corrected.id, "correct_value": "110.729"},
                               headers=auth_headers(admin)).json()
        assert len(body["photos"]) == 10

    def test_without_profile_is_409(self, client, db, setup):
        prop, m, admin, tmp_path = setup
        corrected = photo_reading(db, m, tmp_path, 1.0, 1)
        r = client.post(url(prop, m, "/improve"), json={"reading_id": corrected.id, "correct_value": "1.0"},
                        headers=auth_headers(admin))
        assert r.status_code == 409

    def test_bad_value_is_422(self, client, db, setup):
        prop, m, admin, tmp_path = setup
        corrected = photo_reading(db, m, tmp_path, 1.0, 1)
        r = client.post(url(prop, m, "/improve"), json={"reading_id": corrected.id, "correct_value": "1e9; rm"},
                        headers=auth_headers(admin))
        assert r.status_code == 422
