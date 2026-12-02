import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, field_validator
from app.models import ReadingSource
from app.schemas.common import ReadingValue, str_with_limit
from app.upload_registry import is_valid_stored_path


class ReadingCreate(BaseModel):
    value: ReadingValue
    read_at: Optional[datetime] = None
    # F-021: accepted for client compatibility (an unknown value is still a 422)
    # but ignored - the server always stores API-created readings as 'manual'.
    source: Optional[ReadingSource] = ReadingSource.manual
    image_path: Optional[str] = None
    serial_image_path: Optional[str] = None
    image_hash: Optional[str_with_limit(128)] = None  # ignored, the server hashes the stored file
    note: Optional[str_with_limit(5000)] = None

    @field_validator("image_path", "serial_image_path")
    @classmethod
    def _stored_path_shape(cls, v: Optional[str]) -> Optional[str]:
        # Only values produced by scan/bulk-scan are accepted on input (F-004);
        # responses for legacy readings are not validated.
        if v is None or v == "":
            return None
        if not is_valid_stored_path(v):
            raise ValueError("invalid image path")
        return v


class DeliveryQuestion(BaseModel):
    """Feature 018: the saved oil reading closes or opens a probable delivery interval."""
    meter_id: uuid.UUID
    property_id: uuid.UUID
    from_reading_id: int
    to_reading_id: int
    from_at: datetime
    to_at: datetime
    rise: int
    estimated_consumption: Optional[int]
    rate_basis: Optional[str]
    suggested_liters: int
    can_record: bool


class ReadingResponse(BaseModel):
    id: int
    meter_id: uuid.UUID
    value: Decimal
    read_at: datetime
    source: ReadingSource
    image_path: Optional[str]
    serial_image_path: Optional[str]
    image_hash: Optional[str]
    note: Optional[str]
    # only on create/update of oil readings (feature 018)
    delivery_question: Optional[DeliveryQuestion] = None

    model_config = {"from_attributes": True}


class ReadingUpdate(BaseModel):
    value: Optional[ReadingValue] = None
    read_at: Optional[datetime] = None
    note: Optional[str_with_limit(5000)] = None
