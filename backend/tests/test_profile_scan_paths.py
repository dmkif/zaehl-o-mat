"""Feature 019: scan paths use the meter's reading profile (model stubbed)."""
import json
from unittest.mock import patch

import pytest

from app.models import MeterReadingProfile, MeterType, MeterUnit, PropertyUserRole
from tests.conftest import auth_headers, make_meter, make_property, make_reading, make_user
from tests.test_ocr_gateway_endpoint import gateway  # noqa: F401  (autouse fixture: gateway settings)
from tests.test_ocr_endpoint import _JPEG
from tests.test_oil_deliveries import assign


def add_profile(db, meter, **kw):
    p = MeterReadingProfile(meter_id=meter.id, recognition=kw.pop("recognition", f"Meter {meter.name}"),
                            instruction=kw.pop("instruction", "Read it."), **kw)
    db.add(p)
    db.commit()
    return p


class FakeModel:
    """Answers identification and reading prompts; records which prompts it got."""

    def __init__(self, reading="000263", register="1.8.0", identify=None):
        self.reading, self.register, self.identify, self.prompts = reading, register, identify, []

    def __call__(self, b64, prompt, schema, profile, timeout):
        self.prompts.append(prompt)
        if prompt.startswith("Which of these meters"):
            return json.dumps({"meter": self.identify, "confidence": "high"})
        return json.dumps({"reading": self.reading, "register": self.register})


@pytest.fixture
def home(db):
    prop = make_property(db, "Casa")
    user = make_user(db, username="owner", email="owner@example.com")
    assign(db, user, prop, PropertyUserRole.admin)
    return prop, user


def scan(client, user, meter):
    return client.post("/api/ocr/scan", data={"engine": "auto", "meter_id": str(meter.id)},
                       files={"file": ("m.jpg", _JPEG, "image/jpeg")}, headers=auth_headers(user))


class TestScanWithProfile:
    def test_profile_prompt_and_format(self, client, db, home):
        prop, user = home
        m = make_meter(db, prop.id, meter_type=MeterType.electricity, unit=MeterUnit.kwh, name="Zweirichtung")
        add_profile(db, m, instruction="Six digits, whole kWh.", digits=6, decimals=0, register="1.8.0")
        fake = FakeModel(reading="00026.3")
        with patch("app.services.profile_reading.llm_client.complete", fake), \
             patch("app.routers.ocr._llm_fallback") as generic:
            r = scan(client, user, m)
        body = r.json()
        assert r.status_code == 200
        assert body["detected_value"] == "000263" and body["profile_used"] is True
        assert body["register"] == "1.8.0" and body["needs_review"] is False
        assert "Six digits, whole kWh." in fake.prompts[0]
        generic.assert_not_called()

    def test_meter_without_profile_uses_generic_path(self, client, db, home):
        prop, user = home
        m = make_meter(db, prop.id, meter_type=MeterType.water, unit=MeterUnit.m3, name="W")
        with patch("app.routers.ocr._llm_fallback", return_value=("165.539", None)) as generic, \
             patch("app.services.profile_reading.llm_client.complete") as prof:
            body = scan(client, user, m).json()
        assert body["detected_value"] == "165.539"
        assert "profile_used" not in body
        generic.assert_called()
        prof.assert_not_called()

    def test_digit_mismatch_needs_review(self, client, db, home):
        prop, user = home
        m = make_meter(db, prop.id, meter_type=MeterType.water, unit=MeterUnit.m3, name="MOM")
        add_profile(db, m, digits=8, decimals=3)
        with patch("app.services.profile_reading.llm_client.complete", FakeModel(reading="0111.750", register=None)):
            body = scan(client, user, m).json()
        assert body["needs_review"] is True and body["detected_value"] == "0111.750"

    def test_empty_profile_answer_falls_back_to_generic(self, client, db, home):
        prop, user = home
        m = make_meter(db, prop.id, meter_type=MeterType.water, unit=MeterUnit.m3, name="W2")
        add_profile(db, m, digits=6, decimals=3)
        with patch("app.services.profile_reading.llm_client.complete", FakeModel(reading=None)), \
             patch("app.routers.ocr._llm_fallback", return_value=("165.539", None)):
            body = scan(client, user, m).json()
        assert body["detected_value"] == "165.539"


def bulk(client, user, n=1):
    r = client.post("/api/ocr/bulk-scan",
                    files=[("files", (f"m{i}.jpg", _JPEG + bytes([i]), "image/jpeg")) for i in range(n)],
                    headers=auth_headers(user))
    assert r.status_code == 200
    return [json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data: ") and "original_filename" in l]


class TestBulkWithProfiles:
    def test_serial_match_reads_with_profile_without_identification(self, client, db, home):
        prop, user = home
        m = make_meter(db, prop.id, meter_type=MeterType.electricity, unit=MeterUnit.kwh, name="Strom")
        m.serial_number = "TESTSERIAL0001"
        db.commit()
        add_profile(db, m, digits=7, decimals=1)
        fake = FakeModel(reading="0344570", register=None)
        with patch("app.routers.ocr._llm_fallback", return_value=("034457.0", "TESTSERIAL0001")), \
             patch("app.services.profile_reading.llm_client.complete", fake):
            item = bulk(client, user)[0]
        assert item["identified_by"] == "serial" and item["profile_used"] is True
        assert item["detected_value"] == "034457.0"
        assert not any(p.startswith("Which of these meters") for p in fake.prompts)

    def test_no_serial_identifies_by_profile(self, client, db, home):
        prop, user = home
        oil = make_meter(db, prop.id, meter_type=MeterType.oil, unit=MeterUnit.liter, name="Tank")
        make_reading(db, oil.id, 1507.0)
        add_profile(db, oil, recognition="Oil gauge PROTEUS", digits=None, decimals=0)
        water = make_meter(db, prop.id, meter_type=MeterType.water, unit=MeterUnit.m3, name="W")
        add_profile(db, water, recognition="Water meter HYDRUS", digits=6, decimals=3)
        fake = FakeModel(reading="1460", register=None, identify="m1")
        with patch("app.routers.ocr._llm_fallback", return_value=("1460", None)), \
             patch("app.routers.ocr._llm_serial_zoom", return_value=[]), \
             patch("app.services.profile_reading.llm_client.complete", fake):
            item = bulk(client, user)[0]
        ident = next(p for p in fake.prompts if p.startswith("Which of these meters"))
        key = [l.split('"')[1] for l in ident.splitlines() if "PROTEUS" in l][0]
        assert key == "m1"  # first candidate in this test is the oil gauge
        assert item["identified_by"] == "profile"
        assert item["matched_meter"]["id"] == str(oil.id)
        assert item["detected_value"] == "1460" and item["profile_used"] is True
        assert any("Previous reading of this meter: 1507" in p for p in fake.prompts)

    def test_lookalikes_are_offered_as_choice(self, client, db, home):
        prop, user = home
        tanks = [make_meter(db, prop.id, meter_type=MeterType.oil, unit=MeterUnit.liter, name=f"Tank {i}") for i in range(3)]
        for t in tanks:
            add_profile(db, t, recognition="Oil gauge ROTEX", decimals=0)
        fake = FakeModel(reading="245", register=None, identify="m1")
        with patch("app.routers.ocr._llm_fallback", return_value=(None, None)), \
             patch("app.routers.ocr._llm_serial_zoom", return_value=[]), \
             patch("app.services.profile_reading.llm_client.complete", fake):
            item = bulk(client, user)[0]
        assert item["matched_meter"] is None
        assert {c["id"] for c in item["candidate_meters"]} == {str(t.id) for t in tanks}
        assert item["detected_value"] == "245"

    def test_unknown_answer_leaves_photo_unassigned(self, client, db, home):
        prop, user = home
        m = make_meter(db, prop.id, meter_type=MeterType.oil, unit=MeterUnit.liter, name="Tank")
        add_profile(db, m, recognition="Oil gauge", decimals=0)
        with patch("app.routers.ocr._llm_fallback", return_value=("999", None)), \
             patch("app.routers.ocr._llm_serial_zoom", return_value=[]), \
             patch("app.services.profile_reading.llm_client.complete", FakeModel(identify="zz")):
            item = bulk(client, user)[0]
        assert item["matched_meter"] is None and item["identified_by"] is None
        assert item["detected_value"] == "999" and item["profile_used"] is False

    def test_foreign_meters_are_never_candidates(self, client, db, home):
        prop, user = home
        other = make_property(db, "Fremd")
        foreign = make_meter(db, other.id, meter_type=MeterType.oil, unit=MeterUnit.liter, name="Fremd-Tank")
        add_profile(db, foreign, recognition="Secret foreign gauge", decimals=0)
        fake = FakeModel(identify=None)
        with patch("app.routers.ocr._llm_fallback", return_value=("1", None)), \
             patch("app.routers.ocr._llm_serial_zoom", return_value=[]), \
             patch("app.services.profile_reading.llm_client.complete", fake):
            bulk(client, user)
        assert not any("Secret foreign gauge" in p for p in fake.prompts)


class TestHintRescanWithProfile:
    def _upload(self, db, tmp_path, prop, user):
        from app.upload_registry import register_upload
        name = "hint.jpg"
        (tmp_path / name).write_bytes(_JPEG)
        register_upload(db, name, prop.id, user)
        db.commit()
        return f"uploads/{name}"

    def test_value_fitting_the_profile_needs_no_model_call(self, client, db, home, tmp_path):
        prop, user = home
        m = make_meter(db, prop.id, meter_type=MeterType.electricity, unit=MeterUnit.kwh, name="Z")
        add_profile(db, m, digits=6, decimals=0)
        path = self._upload(db, tmp_path, prop, user)
        with patch("app.services.profile_reading.llm_client.complete") as model:
            r = client.post("/api/ocr/hint-rescan", data={"image_path": path, "meter_id": str(m.id), "current_value": "000263"},
                            headers=auth_headers(user))
        assert r.json()["detected_value"] == "000263"
        model.assert_not_called()

    def test_value_not_fitting_reads_with_profile(self, client, db, home, tmp_path):
        prop, user = home
        m = make_meter(db, prop.id, meter_type=MeterType.water, unit=MeterUnit.m3, name="Garten")
        add_profile(db, m, digits=8, decimals=3, instruction="5 black + 3 red drums.")
        make_reading(db, m.id, 12.261)
        path = self._upload(db, tmp_path, prop, user)
        fake = FakeModel(reading="00012.261", register=None)
        with patch("app.services.profile_reading.llm_client.complete", fake):
            r = client.post("/api/ocr/hint-rescan", data={"image_path": path, "meter_id": str(m.id), "current_value": "0001226.01"},
                            headers=auth_headers(user))
        body = r.json()
        assert body["detected_value"] == "00012.261" and body["profile_used"] is True
        assert "5 black + 3 red drums." in fake.prompts[0] and "12.261" in fake.prompts[0]
