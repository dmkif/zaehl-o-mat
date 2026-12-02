import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects import sqlite as _sqlite
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


# SQLite does not support BigInteger as an autoincrement PK.
# Use this type for such columns so tests work without PostgreSQL.
_BigIntPK = BigInteger().with_variant(_sqlite.INTEGER(), "sqlite")


# ── Enums ──────────────────────────────────────────────────────────────────────

class UserRole(str, enum.Enum):
    superadmin = "superadmin"
    admin = "admin"
    manager = "manager"
    user = "user"


class PropertyUserRole(str, enum.Enum):
    admin = "admin"
    manager = "manager"
    user = "user"


class MeterType(str, enum.Enum):
    water = "water"
    electricity = "electricity"
    oil = "oil"


class MeterUnit(str, enum.Enum):
    m3 = "m³"
    kwh = "kWh"
    liter = "L"


class IntegrationType(str, enum.Enum):
    manual = "manual"
    smart_meter = "smart_meter"
    shelly = "shelly"
    homeassistant = "homeassistant"


class PropertyType(str, enum.Enum):
    residential = "residential"
    commercial = "commercial"
    industrial = "industrial"
    other = "other"


class ReadingSource(str, enum.Enum):
    manual = "manual"
    auto = "auto"
    archived = "archived"


class OilPriceSource(str, enum.Enum):
    heizoel_aktuell = "heizoel-aktuell"
    tankerkoenig = "tankerkoenig"
    custom = "custom"


# ── Models ─────────────────────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)  # null for OIDC-only users
    oidc_sub: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), nullable=False, default=UserRole.user)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Session revocation (F-007): embedded in every token as `tv`; bumping it
    # invalidates all tokens issued before.
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    property_users: Mapped[list["PropertyUser"]] = relationship(back_populates="user", cascade="all, delete-orphan", passive_deletes=True)


class Property(Base):
    __tablename__ = "properties"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    property_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    property_users: Mapped[list["PropertyUser"]] = relationship(back_populates="prop", cascade="all, delete-orphan")
    meters: Mapped[list["Meter"]] = relationship(back_populates="prop", cascade="all, delete-orphan")
    oil_deliveries: Mapped[list["OilDelivery"]] = relationship(back_populates="property", cascade="all, delete-orphan")


class PropertyUser(Base):
    __tablename__ = "property_users"
    __table_args__ = (UniqueConstraint("property_id", "user_id"),)

    id: Mapped[int] = mapped_column(_BigIntPK, primary_key=True, autoincrement=True)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("properties.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[PropertyUserRole] = mapped_column(Enum(PropertyUserRole), nullable=False, default=PropertyUserRole.user)

    prop: Mapped["Property"] = relationship(back_populates="property_users")
    user: Mapped["User"] = relationship(back_populates="property_users")


class Meter(Base):
    __tablename__ = "meters"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("properties.id", ondelete="CASCADE"), nullable=False)
    meter_type: Mapped[MeterType] = mapped_column(Enum(MeterType), nullable=False)
    unit: Mapped[MeterUnit] = mapped_column(Enum(MeterUnit), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    serial_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    integration_type: Mapped[IntegrationType] = mapped_column(Enum(IntegrationType), nullable=False, default=IntegrationType.manual)
    integration_config: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON: url, token, entity_id etc.
    # Lifecycle
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("meters.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    prop: Mapped["Property"] = relationship(back_populates="meters")
    readings: Mapped[list["Reading"]] = relationship(back_populates="meter", cascade="all, delete-orphan")
    price_entries: Mapped[list["PriceEntry"]] = relationship(back_populates="meter", cascade="all, delete-orphan")
    replaced_by: Mapped["Meter | None"] = relationship("Meter", foreign_keys=[replaced_by_id], remote_side="Meter.id")

    @property
    def is_replaced(self) -> bool:
        return self.replaced_at is not None


class Reading(Base):
    __tablename__ = "readings"
    __table_args__ = (
        Index("idx_readings_meter_read_at", "meter_id", "read_at"),
        Index("idx_readings_auto_source", "meter_id", "read_at",
              postgresql_where="source IN ('auto', 'archived')"),
        # F-022: the duplicate-image check is enforced by the database, not only
        # by a check-then-insert.  Per meter; NULL hashes never collide.
        Index("uq_readings_meter_image_hash", "meter_id", "image_hash", unique=True,
              postgresql_where=text("image_hash IS NOT NULL"),
              sqlite_where=text("image_hash IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(_BigIntPK, primary_key=True, autoincrement=True)
    meter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("meters.id", ondelete="CASCADE"), nullable=False)
    value: Mapped[float] = mapped_column(Numeric(precision=12, scale=3), nullable=False)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    source: Mapped[ReadingSource] = mapped_column(Enum(ReadingSource), nullable=False, default=ReadingSource.manual)
    image_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    serial_image_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    image_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    meter: Mapped["Meter"] = relationship(back_populates="readings")


class PriceEntry(Base):
    __tablename__ = "price_entries"

    id: Mapped[int] = mapped_column(_BigIntPK, primary_key=True, autoincrement=True)
    meter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("meters.id", ondelete="CASCADE"), nullable=False)
    price_per_unit: Mapped[float] = mapped_column(Numeric(precision=10, scale=4), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    meter: Mapped["Meter"] = relationship(back_populates="price_entries")


class MeterReadingProfile(Base):
    """How to recognise and read one meter (feature 019). Optional, one per meter."""
    __tablename__ = "meter_reading_profiles"

    meter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("meters.id", ondelete="CASCADE"), primary_key=True)
    recognition: Mapped[str] = mapped_column(Text, nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    digits: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decimals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    register: Mapped[str | None] = mapped_column(String(16), nullable=True)
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OilDelivery(Base):
    __tablename__ = "oil_deliveries"

    id: Mapped[int] = mapped_column(_BigIntPK, primary_key=True, autoincrement=True)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("properties.id", ondelete="CASCADE"), nullable=False)
    liters: Mapped[float] = mapped_column(Numeric(precision=10, scale=2), nullable=False)
    total_price: Mapped[float | None] = mapped_column(Numeric(precision=10, scale=2), nullable=True)
    price_per_liter: Mapped[float | None] = mapped_column(Numeric(precision=8, scale=4), nullable=True)
    delivered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    supplier: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The operator confirmed an amount that does not fit the readings (feature 018);
    # reset whenever the litres change.
    amount_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    property: Mapped["Property"] = relationship(back_populates="oil_deliveries")


class OilDeliveryDismissal(Base):
    """A jump between two readings the user declared a reading error (not a delivery)."""
    __tablename__ = "oil_delivery_dismissals"
    __table_args__ = (UniqueConstraint("from_reading_id", "to_reading_id"),)

    id: Mapped[int] = mapped_column(_BigIntPK, primary_key=True, autoincrement=True)
    meter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("meters.id", ondelete="CASCADE"), nullable=False)
    from_reading_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("readings.id", ondelete="CASCADE"), nullable=False)
    to_reading_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("readings.id", ondelete="CASCADE"), nullable=False)
    dismissed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UploadFile(Base):
    """Registry of stored meter images: who uploaded a file, for which property.

    Written by scan / bulk-scan; consulted before a file may be attached to a
    reading, served or re-scanned (F-004).  ``property_id`` is NULL while the
    scan was not tied to a meter - such a file belongs to its uploader only.
    """
    __tablename__ = "upload_files"

    id: Mapped[int] = mapped_column(_BigIntPK, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    property_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("properties.id", ondelete="CASCADE"), nullable=True, index=True)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OilMarketPrice(Base):
    __tablename__ = "oil_market_prices"
    __table_args__ = (UniqueConstraint("price_date", "source"),)

    id: Mapped[int] = mapped_column(_BigIntPK, primary_key=True, autoincrement=True)
    price_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    price_per_100l: Mapped[float] = mapped_column(Numeric(precision=8, scale=2), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OidcPkceState(Base):
    """Short-lived PKCE state used during the OIDC authorization code flow.

    Rows are cleaned up automatically at insert time (rows older than 10 minutes
    are deleted) so the table stays small without requiring a background job.
    """
    __tablename__ = "oidc_pkce_states"

    state: Mapped[str] = mapped_column(String(64), primary_key=True)
    code_verifier: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class LoginCode(Base):
    """Single-use, short-lived code handed to the SPA after the OIDC callback (F-008).

    Only the SHA-256 hash is stored; the code is exchanged for the session JWT via
    ``POST /auth/exchange`` so the token never travels in a URL.
    """
    __tablename__ = "login_codes"

    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
