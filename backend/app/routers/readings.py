import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import settings
from app.database import get_db
import logging

from app.models import Meter, MeterType, Reading, ReadingSource, User
from app.permissions import accessible_property_ids, get_meter_with_access, has_property_access, is_global_admin
from app.schemas.readings import DeliveryQuestion, ReadingCreate, ReadingResponse, ReadingUpdate
from app.services.delivery_checks import current_rate, suggest_delivery
from app.services.oil_loader import load_oil_results
from app.upload_registry import filename_of, get_upload, may_use_upload, other_references

router = APIRouter(prefix="/properties/{property_id}/meters/{meter_id}/readings", tags=["readings"])
logger = logging.getLogger(__name__)


def _delivery_question(db: Session, meter: Meter, reading_id: int, user: User) -> DeliveryQuestion | None:
    """Feature 018: the probable delivery (feature 005 rule) that the saved oil reading
    starts or ends, with a suggested amount. None for other meter types or no jump.

    Never fails the save: the reading is already stored when this runs."""
    if meter.meter_type != MeterType.oil:
        return None
    try:
        now = datetime.now(timezone.utc)
        tanks = (
            db.query(Meter)
            .filter(Meter.property_id == meter.property_id, Meter.meter_type == MeterType.oil,
                    Meter.replaced_at.is_(None))
            .all()
        )
        result = load_oil_results(db, tanks, now).get(meter.id)
        if result is None:
            return None
        probable = next(
            (p for p in result.probable if reading_id in (p.from_reading_id, p.to_reading_id)), None
        )
        if probable is None:
            return None
        before = db.get(Reading, probable.from_reading_id)
        after = db.get(Reading, probable.to_reading_id)
        rate, basis = current_rate(result.intervals, now)
        s = suggest_delivery(float(before.value), float(after.value), probable.from_at, probable.to_at, rate)
        return DeliveryQuestion(
            meter_id=meter.id,
            property_id=meter.property_id,
            from_reading_id=probable.from_reading_id,
            to_reading_id=probable.to_reading_id,
            from_at=probable.from_at,
            to_at=probable.to_at,
            rise=s["rise"],
            estimated_consumption=s["estimated_consumption"],
            rate_basis=basis,
            suggested_liters=s["suggested_liters"],
            can_record=has_property_access(db, meter.property_id, user, "write"),
        )
    except Exception:
        logger.warning("delivery question for meter %s failed", meter.id, exc_info=True)
        return None


def _duplicate_response(existing: Reading | None) -> HTTPException:
    detail: dict = {"code": "duplicate_image"}
    if existing is not None:
        detail.update(
            reading_id=existing.id,
            value=str(existing.value),
            read_at=existing.read_at.isoformat(),
        )
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _find_duplicate_reading(db: Session, image_hash: str, user: User) -> Reading | None:
    """Find an existing reading with the same image hash.

    Scoped to properties the user can access — the duplicate check must not
    leak readings (value, timestamp) from other tenants.
    """
    q = db.query(Reading).join(Meter, Reading.meter_id == Meter.id).filter(
        Reading.image_hash == image_hash
    )
    if not is_global_admin(user):
        q = q.filter(Meter.property_id.in_(accessible_property_ids(user)))
    return q.first()


# Kept as a separate name so tests can simulate a lost race (F-022): the
# pre-check says "free", the unique index still decides.
_precheck_duplicate = _find_duplicate_reading


@router.get("/", response_model=List[ReadingResponse])
def list_readings(
    property_id: uuid.UUID,
    meter_id: uuid.UUID,
    from_dt: Optional[datetime] = Query(None, alias="from"),
    to_dt: Optional[datetime] = Query(None, alias="to"),
    limit: int = Query(200, ge=1, le=10000),
    offset: int = Query(0, ge=0, le=2_147_483_647),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_meter_with_access(db, property_id, meter_id, current_user, level="read")
    q = db.query(Reading).filter(Reading.meter_id == meter_id)
    if from_dt:
        q = q.filter(Reading.read_at >= from_dt)
    if to_dt:
        q = q.filter(Reading.read_at <= to_dt)
    return q.order_by(Reading.read_at.desc()).offset(offset).limit(limit).all()


@router.post("/", response_model=ReadingResponse, status_code=status.HTTP_201_CREATED)
def create_reading(
    property_id: uuid.UUID,
    meter_id: uuid.UUID,
    body: ReadingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    meter = get_meter_with_access(db, property_id, meter_id, current_user, level="write")

    # F-004: only files the caller uploaded (or that belong to this property)
    # may be attached.  Unknown and foreign files get the same answer.
    for stored in (body.image_path, body.serial_image_path):
        if stored and not may_use_upload(db, get_upload(db, filename_of(stored)), current_user, property_id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown image")

    # Compute SHA-256 of the uploaded image so we can detect duplicate readings
    # in future import sessions.
    image_hash: str | None = None
    if body.image_path:
        img_file = Path(settings.upload_path) / filename_of(body.image_path)
        try:
            image_hash = hashlib.sha256(img_file.read_bytes()).hexdigest()
        except OSError:
            pass  # file missing → proceed without hash

    # Duplicate check: if this exact image (same hash) was already saved, reject.
    # The partial unique index (meter_id, image_hash) closes the race between
    # this lookup and the insert (F-022).
    if image_hash:
        existing = _precheck_duplicate(db, image_hash, current_user)
        if existing:
            raise _duplicate_response(existing)

    reading = Reading(
        meter_id=meter_id,
        value=body.value,
        read_at=body.read_at or datetime.now(timezone.utc),
        # F-021: the source is server-derived.  A client-supplied 'auto' /
        # 'archived' would hand the reading to the retention job.
        source=ReadingSource.manual,
        image_path=body.image_path,
        serial_image_path=body.serial_image_path,
        image_hash=image_hash,
        note=body.note,
    )
    db.add(reading)
    try:
        db.flush()
        # F-035: build the response before the commit, so a failing read after
        # a successful commit cannot turn an acknowledged write into an error.
        response = ReadingResponse.model_validate(reading)
        db.commit()
    except IntegrityError:
        db.rollback()
        if not image_hash:
            raise
        raise _duplicate_response(_find_duplicate_reading(db, image_hash, current_user)) from None
    response.delivery_question = _delivery_question(db, meter, response.id, current_user)
    return response


@router.delete("/{reading_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reading(
    property_id: uuid.UUID,
    meter_id: uuid.UUID,
    reading_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_meter_with_access(db, property_id, meter_id, current_user, level="delete")
    reading = db.query(Reading).filter(Reading.id == reading_id, Reading.meter_id == meter_id).first()
    if not reading:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    paths = [p for p in (reading.image_path, reading.serial_image_path) if p]
    reading_id_deleted = reading.id
    db.delete(reading)
    db.commit()
    # Unlink only files no other reading still references (the same upload
    # can back several readings); never follow a legacy value outside the dir.
    upload_root = Path(settings.upload_path).resolve()
    for stored in paths:
        name = filename_of(stored)
        if other_references(db, name, reading_id_deleted):
            continue
        target = (upload_root / name).resolve()
        if target.parent == upload_root:
            target.unlink(missing_ok=True)
        row = get_upload(db, name)
        if row is not None:
            db.delete(row)
            db.commit()


@router.patch("/{reading_id}", response_model=ReadingResponse)
def update_reading(
    property_id: uuid.UUID,
    meter_id: uuid.UUID,
    reading_id: int,
    body: ReadingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    meter = get_meter_with_access(db, property_id, meter_id, current_user, level="write")
    reading = db.query(Reading).filter(Reading.id == reading_id, Reading.meter_id == meter_id).first()
    if not reading:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    # PATCH semantics: only fields present in the request body are changed;
    # note may be explicitly set to null to clear it.
    updates = body.model_dump(exclude_unset=True)
    if "value" in updates and updates["value"] is not None:
        reading.value = updates["value"]
    if "read_at" in updates and updates["read_at"] is not None:
        reading.read_at = updates["read_at"]
    if "note" in updates:
        reading.note = updates["note"]
    db.flush()
    response = ReadingResponse.model_validate(reading)  # before commit, see create_reading
    db.commit()
    response.delivery_question = _delivery_question(db, meter, response.id, current_user)
    return response
