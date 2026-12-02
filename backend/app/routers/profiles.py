"""Reading profile per meter (feature 019): view/edit, propose from a photo, improve from a correction."""
import asyncio
import uuid
from pathlib import Path
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import settings
from app.database import get_db
from app.limiter import limiter
from app.models import MeterReadingProfile, Reading, User, utcnow
from app.permissions import get_meter_with_access
from app.schemas.profiles import ImproveOut, ImproveRequest, ProfileIn, ProfileOut, ProposalOut, ProposeRequest
from app.services import profile_reading
from app.services.llm_client import LLMError, llm_enabled

router = APIRouter(prefix="/properties/{property_id}/meters/{meter_id}/profile", tags=["profiles"])

MAX_MEASURE_PHOTOS = 10


def _llm_error(exc: LLMError) -> HTTPException:
    # Same mapping as the scan endpoints (fixed, user-safe texts)
    from app.routers.ocr import _llm_http_error

    return _llm_http_error(exc)


def _require_model() -> None:
    if not llm_enabled():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="No vision model configured")


def _photo_path(reading: Reading) -> Path | None:
    if not reading.image_path:
        return None
    path = (Path(settings.upload_path) / Path(reading.image_path).name).resolve()
    return path if path.is_file() else None


def _as_profile(row) -> SimpleNamespace:
    return SimpleNamespace(recognition=row.recognition, instruction=row.instruction,
                           digits=row.digits, decimals=row.decimals, register=row.register)


@router.get("", response_model=ProfileOut)
def get_profile(property_id: uuid.UUID, meter_id: uuid.UUID,
                db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    get_meter_with_access(db, property_id, meter_id, current_user, level="read")
    row = db.get(MeterReadingProfile, meter_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No profile")
    return row


@router.put("", response_model=ProfileOut)
def put_profile(property_id: uuid.UUID, meter_id: uuid.UUID, body: ProfileIn,
                db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    get_meter_with_access(db, property_id, meter_id, current_user, level="write")
    row = db.get(MeterReadingProfile, meter_id) or MeterReadingProfile(meter_id=meter_id)
    for field, value in body.model_dump().items():
        setattr(row, field, value)
    row.updated_by_id = current_user.id
    row.updated_at = utcnow()
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(property_id: uuid.UUID, meter_id: uuid.UUID,
                   db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    get_meter_with_access(db, property_id, meter_id, current_user, level="write")
    row = db.get(MeterReadingProfile, meter_id)
    if row is not None:
        db.delete(row)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _reading_with_photo(db: Session, meter_id: uuid.UUID, reading_id: int | None) -> tuple[Reading, Path]:
    q = db.query(Reading).filter(Reading.meter_id == meter_id, Reading.image_path.isnot(None))
    if reading_id is not None:
        q = q.filter(Reading.id == reading_id)
    for reading in q.order_by(Reading.read_at.desc()).limit(20):
        path = _photo_path(reading)
        if path is not None:
            return reading, path
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No stored photo for this meter")


@router.post("/propose", response_model=ProposalOut)
@limiter.limit("6/minute")
async def propose(request: Request, property_id: uuid.UUID, meter_id: uuid.UUID, body: ProposeRequest,
                  db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    get_meter_with_access(db, property_id, meter_id, current_user, level="write")
    _require_model()
    _, path = _reading_with_photo(db, meter_id, body.reading_id)
    try:
        return await asyncio.to_thread(profile_reading.propose_profile, path)
    except LLMError as exc:
        raise _llm_error(exc) from None


@router.post("/improve", response_model=ImproveOut)
@limiter.limit("4/minute")
async def improve(request: Request, property_id: uuid.UUID, meter_id: uuid.UUID, body: ImproveRequest,
                  db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Ask the model what was missing for the corrected photo, rewrite the instruction and
    measure current vs. proposed on up to 10 recent stored photos of the meter."""
    get_meter_with_access(db, property_id, meter_id, current_user, level="write")
    _require_model()
    row = db.get(MeterReadingProfile, meter_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Meter has no profile yet")
    current = _as_profile(row)
    corrected, corrected_path = _reading_with_photo(db, meter_id, body.reading_id)
    right = body.correct_value.replace(",", ".")

    photos = [(corrected.id, corrected_path, right)]
    recent = (
        db.query(Reading)
        .filter(Reading.meter_id == meter_id, Reading.image_path.isnot(None), Reading.id != corrected.id)
        .order_by(Reading.read_at.desc())
        .limit(40)
    )
    for reading in recent:
        if len(photos) >= MAX_MEASURE_PHOTOS:
            break
        path = _photo_path(reading)
        if path is not None:
            photos.append((reading.id, path, str(reading.value)))

    try:
        wrong = (await asyncio.to_thread(profile_reading.read_with_profile, corrected_path, current))["detected_value"]
        instruction = await asyncio.to_thread(profile_reading.propose_improvement, corrected_path, current, wrong, right)
        if not instruction:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="The model gave no proposal")
        proposed = SimpleNamespace(**{**vars(current), "instruction": instruction})
        result = await asyncio.to_thread(profile_reading.measure, photos, {"current": current, "proposed": proposed})
    except LLMError as exc:
        raise _llm_error(exc) from None

    corrected_ok = result["photos"][0]["proposed_ok"]
    offer = corrected_ok and result["proposed_ok"] >= result["current_ok"]
    reason = None
    if not corrected_ok:
        reason = "corrected_photo_still_wrong"
    elif result["proposed_ok"] < result["current_ok"]:
        reason = "worse_on_stored_photos"
    return {
        "proposal": {**vars(proposed)},
        "photos": result["photos"],
        "current_ok": result["current_ok"],
        "proposed_ok": result["proposed_ok"],
        "offer": offer,
        "reason": reason,
    }
