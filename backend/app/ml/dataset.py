"""Load canonical training rows from the database and maintain feature embeddings.

The valuation engine trains on structural attributes plus neighborhood encoding
and, when coordinates exist, micro-location features. Those live across
``properties``, ``transactions`` and ``points_of_interest``, so this module is the
single place that assembles the frame the models expect.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import select

from app.db import PointOfInterest, Property, RentalListing, SessionLocal, Transaction

EMBEDDING_DIMENSIONS = 12


def load_points_of_interest() -> list[dict]:
    """POI reference rows used to derive distance and density features."""
    with SessionLocal() as session:
        rows = session.scalars(select(PointOfInterest)).all()
        return [
            {
                "kind": row.kind,
                "latitude": float(row.latitude),
                "longitude": float(row.longitude),
            }
            for row in rows
        ]


def _location_columns(property_record: Property, pois: list[dict]) -> dict[str, float | None]:
    from app.ml.location import location_features

    latitude = getattr(property_record, "latitude", None)
    longitude = getattr(property_record, "longitude", None)
    return location_features(latitude, longitude, pois)


def training_frame_from_db(min_rows: int = 0) -> pd.DataFrame:
    """One row per transaction joined with its property attributes and location."""
    from app.ml.pricing_pipeline import STRUCTURAL_FEATURES

    pois = load_points_of_interest()

    with SessionLocal() as session:
        rows = session.execute(
            select(Transaction, Property).join(Property, Transaction.property_id == Property.id)
        ).all()

    records: list[dict[str, object]] = []
    for transaction, property_record in rows:
        record: dict[str, object] = {
            "id": str(transaction.id),
            "property_id": str(property_record.id),
            "neighborhood": property_record.neighborhood,
            "city": property_record.city,
            "sold_date": transaction.sold_date.isoformat(),
            "sold_price": float(transaction.sold_price),
            "source": transaction.source or "database",
        }
        for column in STRUCTURAL_FEATURES:
            record[column] = getattr(property_record, column)
        record.update(_location_columns(property_record, pois))
        records.append(record)

    frame = pd.DataFrame(records)
    if frame.empty:
        raise ValueError("No transactions in the database; import data before training")
    if len(frame) < min_rows:
        raise ValueError(f"Need at least {min_rows} transactions, found {len(frame)}")
    return frame


def rental_frame_from_db(min_rows: int = 0) -> pd.DataFrame:
    """One row per rental listing, with the property attributes the model uses."""
    from app.ml.pricing_pipeline import STRUCTURAL_FEATURES

    pois = load_points_of_interest()
    with SessionLocal() as session:
        rows = session.execute(
            select(RentalListing, Property).join(Property, RentalListing.property_id == Property.id)
        ).all()

    records: list[dict[str, object]] = []
    for listing, property_record in rows:
        record: dict[str, object] = {
            "id": str(listing.id),
            "property_id": str(property_record.id),
            "neighborhood": property_record.neighborhood,
            "city": property_record.city,
            "listed_date": listing.listed_date.isoformat(),
            "monthly_rent": float(listing.monthly_rent),
            "sold_price": float(property_record.listed_price or 0.0),
        }
        for column in STRUCTURAL_FEATURES:
            record[column] = getattr(property_record, column)
        record.update(_location_columns(property_record, pois))
        records.append(record)

    frame = pd.DataFrame(records)
    if frame.empty:
        raise ValueError("No rental listings in the database")
    if len(frame) < min_rows:
        raise ValueError(f"Need at least {min_rows} rental listings, found {len(frame)}")
    return frame


def compute_embedding(features: dict[str, float], baseline: dict[str, float] | None = None) -> list[float]:
    """Deterministic, dependency-light feature vector for comparable search.

    Values are divided by a reference scale so no single large column (area in
    square metres) dominates the cosine distance, then L2-normalized.
    """
    from app.ml.pricing_pipeline import FEATURE_COLUMNS

    reference = baseline or DEFAULT_BASELINE
    vector = np.array(
        [float(features.get(column, 0.0)) / reference.get(column, 1.0) for column in FEATURE_COLUMNS],
        dtype=float,
    )
    norm = float(np.linalg.norm(vector))
    if norm == 0.0:
        return [0.0] * len(vector)
    return [float(value) for value in vector / norm]


# Typical Tehran apartment values; only the ratios matter for cosine distance.
DEFAULT_BASELINE: dict[str, float] = {
    "area_sqm": 120.0,
    "year_built": 1400.0,
    "floor": 5.0,
    "total_floors": 6.0,
    "rooms": 3.0,
    "has_parking": 1.0,
    "has_elevator": 1.0,
    "has_storage": 1.0,
    "renovated": 1.0,
    "light_score": 5.0,
    "view_score": 5.0,
    "access_score": 5.0,
}


def backfill_embeddings() -> int:
    """Compute ``feature_embedding`` for properties that do not have one yet."""
    from app.ml.pricing_pipeline import FEATURE_COLUMNS

    updated = 0
    with SessionLocal() as session:
        pending = session.scalars(select(Property).where(Property.feature_embedding.is_(None))).all()
        for property_record in pending:
            features = {column: float(getattr(property_record, column)) for column in FEATURE_COLUMNS}
            property_record.feature_embedding = compute_embedding(features)
            updated += 1
        session.commit()
    return updated


def parse_sold_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])
