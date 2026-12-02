"""Schemas for reading profiles (feature 019)."""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.services.profile_reading import MAX_INSTRUCTION, MAX_RECOGNITION

_REGISTER = r"^[0-9A-Z.:*]{1,16}$"


class ProfileIn(BaseModel):
    recognition: str = Field(min_length=3, max_length=MAX_RECOGNITION)
    instruction: str = Field(min_length=3, max_length=MAX_INSTRUCTION)
    digits: Optional[int] = Field(None, ge=1, le=12)
    decimals: Optional[int] = Field(None, ge=0, le=6)
    register: Optional[str] = Field(None, pattern=_REGISTER)


class ProfileOut(ProfileIn):
    meter_id: uuid.UUID
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProposalOut(BaseModel):
    recognition: str
    instruction: str
    digits: Optional[int]
    decimals: Optional[int]
    register: Optional[str]


class ProposeRequest(BaseModel):
    reading_id: Optional[int] = Field(None, ge=1, le=2**63 - 1)


class ImproveRequest(BaseModel):
    reading_id: int = Field(ge=1, le=2**63 - 1)
    correct_value: str = Field(min_length=1, max_length=32, pattern=r"^\d{1,12}([.,]\d{1,6})?$")


class MeasurementRow(BaseModel):
    reading_id: int
    expected: str
    current: Optional[str]
    current_ok: bool
    proposed: Optional[str]
    proposed_ok: bool


class ImproveOut(BaseModel):
    proposal: ProposalOut
    photos: list[MeasurementRow]
    current_ok: int
    proposed_ok: int
    offer: bool
    reason: Optional[str] = None
