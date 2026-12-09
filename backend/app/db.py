from __future__ import annotations

import os
import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, create_engine, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./qeymatban.db")
IS_POSTGRES = DATABASE_URL.startswith(("postgresql", "postgres"))

if IS_POSTGRES:
    from sqlalchemy.dialects.postgresql import UUID as PGUUID

    IdType = PGUUID(as_uuid=False)
else:
    IdType = String(36)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Property(Base):
    __tablename__ = "properties"

    id: Mapped[str] = mapped_column(IdType, primary_key=True, default=lambda: str(uuid.uuid4()))
    title: Mapped[str] = mapped_column(String(200), default="ملک جدید")
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    neighborhood: Mapped[str] = mapped_column(String(100), index=True)
    city: Mapped[str] = mapped_column(String(100), default="تهران")
    area_sqm: Mapped[float] = mapped_column(Float)
    year_built: Mapped[int] = mapped_column(Integer)
    floor: Mapped[int] = mapped_column(Integer)
    total_floors: Mapped[int] = mapped_column(Integer)
    rooms: Mapped[int] = mapped_column(Integer)
    has_parking: Mapped[bool] = mapped_column(Boolean, default=False)
    has_elevator: Mapped[bool] = mapped_column(Boolean, default=False)
    has_storage: Mapped[bool] = mapped_column(Boolean, default=False)
    renovated: Mapped[bool] = mapped_column(Boolean, default=False)
    light_score: Mapped[int] = mapped_column(Integer)
    view_score: Mapped[int] = mapped_column(Integer)
    access_score: Mapped[int] = mapped_column(Integer)
    listed_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Coordinates are optional: the model imputes and lowers confidence when they
    # are absent, but they are the strongest single predictor when present.
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Standardized feature vector for comparable lookups. Stored as JSON so the
    # same ORM works on SQLite and PostgreSQL; a pgvector column can replace it
    # later without changing the write path.
    feature_embedding: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    transactions: Mapped[list[Transaction]] = relationship(back_populates="property", cascade="all, delete-orphan")
    valuations: Mapped[list[Valuation]] = relationship(back_populates="property", cascade="all, delete-orphan")
    rentals: Mapped[list[RentalListing]] = relationship(cascade="all, delete-orphan")


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(IdType, primary_key=True, default=lambda: str(uuid.uuid4()))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    sold_price: Mapped[float] = mapped_column(Float)
    sold_date: Mapped[date] = mapped_column(Date)
    source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    property: Mapped[Property] = relationship(back_populates="transactions")


class Valuation(Base):
    __tablename__ = "valuations"

    id: Mapped[str] = mapped_column(IdType, primary_key=True, default=lambda: str(uuid.uuid4()))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    price_low: Mapped[float] = mapped_column(Float)
    price_mid: Mapped[float] = mapped_column(Float)
    price_high: Mapped[float] = mapped_column(Float)
    confidence_level: Mapped[float] = mapped_column(Float, default=0.8)
    # Per-factor confidence breakdown, stored so a past estimate can be audited.
    confidence_factors: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    shap_values: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    model_version: Mapped[str] = mapped_column(String(100), default="unversioned")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    property: Mapped[Property] = relationship(back_populates="valuations")
    comparables: Mapped[list[ValuationComparable]] = relationship(cascade="all, delete-orphan")


class ValuationComparable(Base):
    __tablename__ = "valuation_comparables"

    valuation_id: Mapped[str] = mapped_column(ForeignKey("valuations.id", ondelete="CASCADE"), primary_key=True)
    comparable_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True)
    similarity: Mapped[float] = mapped_column(Float)
    rank: Mapped[int] = mapped_column(Integer)


class ModelVersion(Base):
    """Registry entry for one trained artifact: metrics plus promotion state.

    Exactly one row may be `promoted` at a time; the retrain job flips that flag
    only when a candidate is not worse than the current version, which is also
    the rollback path (promote the previous row again).
    """

    __tablename__ = "model_versions"

    version: Mapped[str] = mapped_column(String(100), primary_key=True)
    model_family: Mapped[str] = mapped_column(String(40), default="xgboost")
    artifact_path: Mapped[str] = mapped_column(String(500))
    trained_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    training_rows: Mapped[int] = mapped_column(Integer, default=0)
    validation_rows: Mapped[int] = mapped_column(Integer, default=0)
    mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    mape: Mapped[float | None] = mapped_column(Float, nullable=True)
    dataset_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_source: Mapped[str] = mapped_column(String(200), default="unknown")
    promoted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ValuationFeedback(Base):
    """Outcome reported after the fact: the price the property actually fetched.

    This is the correction loop rivals offer (an owner editing the estimate);
    keeping it separate from ``valuations`` means the original estimate is never
    overwritten, so the model can be scored against reality later.
    """

    __tablename__ = "valuation_feedback"

    id: Mapped[str] = mapped_column(IdType, primary_key=True, default=lambda: str(uuid.uuid4()))
    valuation_id: Mapped[str] = mapped_column(ForeignKey("valuations.id", ondelete="CASCADE"), index=True)
    reported_price: Mapped[float] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ReviewRequest(Base):
    """Queue entry for a human appraisal, the workflow Kilid and Aloomelk sell."""

    __tablename__ = "review_requests"

    id: Mapped[str] = mapped_column(IdType, primary_key=True, default=lambda: str(uuid.uuid4()))
    valuation_id: Mapped[str] = mapped_column(ForeignKey("valuations.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PointOfInterest(Base):
    """Reference geography for micro-location features (metro, arterial, park, ...).

    Kept as a table rather than a hard-coded list so the reference data can be
    imported and updated without shipping a new model.
    """

    __tablename__ = "points_of_interest"

    id: Mapped[str] = mapped_column(IdType, primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30), index=True)
    city: Mapped[str] = mapped_column(String(100), default="تهران", index=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)


class RentalListing(Base):
    """Asking or achieved monthly rent, the training data for the rental model."""

    __tablename__ = "rental_listings"

    id: Mapped[str] = mapped_column(IdType, primary_key=True, default=lambda: str(uuid.uuid4()))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    monthly_rent: Mapped[float] = mapped_column(Float)
    listed_date: Mapped[date] = mapped_column(Date, index=True)
    source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    property: Mapped[Property] = relationship(back_populates="rentals")


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


def upgrade_postgres_schema() -> list[str]:
    """Add ORM columns missing from an older hand-written schema, without dropping data."""
    if not IS_POSTGRES:
        return []
    statements = {
        "properties": {
            "listed_price": "ALTER TABLE properties ADD COLUMN IF NOT EXISTS listed_price NUMERIC(16,0)",
            "feature_embedding": "ALTER TABLE properties ADD COLUMN IF NOT EXISTS feature_embedding JSONB",
            "latitude": "ALTER TABLE properties ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION",
            "longitude": "ALTER TABLE properties ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION",
            "status": "ALTER TABLE properties ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active'",
            "created_at": "ALTER TABLE properties ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now()",
            "updated_at": "ALTER TABLE properties ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now()",
        },
        "valuations": {
            "confidence_level": "ALTER TABLE valuations ADD COLUMN IF NOT EXISTS confidence_level NUMERIC(4,3) NOT NULL DEFAULT 0.8",
            "confidence_factors": "ALTER TABLE valuations ADD COLUMN IF NOT EXISTS confidence_factors JSONB",
            "created_at": "ALTER TABLE valuations ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now()",
        },
    }
    added: list[str] = []
    with engine.begin() as connection:
        for table, definitions in statements.items():
            exists = connection.execute(text("SELECT to_regclass(:name)"), {"name": table}).scalar()
            if exists is None:
                continue
            existing = {
                row[0]
                for row in connection.execute(
                    text("SELECT column_name FROM information_schema.columns WHERE table_name = :name"),
                    {"name": table},
                )
            }
            for column, statement in definitions.items():
                if column not in existing:
                    connection.execute(text(statement))
                    added.append(f"{table}.{column}")

        # The geo-complete schema (migrations/001_init.sql) declares
        # `location GEOGRAPHY NOT NULL`, but the API never writes coordinates to
        # that column: it uses latitude/longitude. Leaving the constraint in place
        # makes every insert fail, which is exactly what breaks startup on a
        # database initialised from that file.
        added.extend(_relax_legacy_not_null(connection))
    return added


def _relax_legacy_not_null(connection) -> list[str]:
    """Drop NOT NULL from legacy geo columns the ORM does not populate."""
    relaxed: list[str] = []
    legacy = {"properties": ["location"]}
    for table, columns in legacy.items():
        rows = connection.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = :table AND is_nullable = 'NO'"
            ),
            {"table": table},
        ).fetchall()
        not_null = {row[0] for row in rows}
        for column in columns:
            if column in not_null:
                connection.execute(text(f"ALTER TABLE {table} ALTER COLUMN {column} DROP NOT NULL"))
                relaxed.append(f"{table}.{column} (nullable)")
    return relaxed


def seed_demo_properties() -> int:
    """Insert demo rows when the table is empty. Returns the number inserted.

    Demo data is a convenience, never a requirement: a schema mismatch here must
    not stop the API from serving, so the caller handles failures.
    """
    with SessionLocal() as session:
        if session.scalar(select(Property.id).limit(1)):
            return 0
        demo = [
            ("آپارتمان دوخوابه، نیاوران", 148, 1400, 3, 5, 3, True, True, True, True, 5, 4, 5, 24_800_000_000),
            ("واحد نوساز، کامرانیه", 155, 1402, 5, 7, 3, True, True, True, False, 5, 5, 4, 27_200_000_000),
            ("آپارتمان خوش‌نقشه، دزاشیب", 136, 1399, 2, 4, 3, True, True, False, True, 4, 4, 5, 22_900_000_000),
            ("واحد نورگیر، نیاوران", 142, 1401, 4, 6, 3, True, True, True, False, 5, 4, 5, 24_100_000_000),
            ("آپارتمان خانوادگی، جماران", 160, 1398, 1, 4, 4, True, True, True, True, 4, 5, 4, 25_600_000_000),
            ("واحد دنج، فرمانیه", 130, 1397, 3, 5, 2, False, True, True, True, 4, 4, 5, 21_700_000_000),
        ]
        for item in demo:
            title, area, year, floor, total_floors, rooms, parking, elevator, storage, renovated, light, view, access, price = item
            session.add(Property(title=title, neighborhood="نیاوران", city="تهران", area_sqm=area, year_built=year, floor=floor, total_floors=total_floors, rooms=rooms, has_parking=parking, has_elevator=elevator, has_storage=storage, renovated=renovated, light_score=light, view_score=view, access_score=access, listed_price=price))
        session.commit()
        return len(demo)
