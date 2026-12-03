"""Import rental listings, the training data for the rental and yield model.

    python -m app.scripts.import_rentals rentals.csv

CSV columns: every structural feature, plus ``monthly_rent`` and ``listed_date``.
Optional: ``id``, ``neighborhood``, ``city``, ``latitude``, ``longitude``,
``source``. Rows are matched on ``id``, so re-importing the same file is a no-op.
"""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path

import pandas as pd
from sqlalchemy import select

from app.db import IS_POSTGRES, Property, RentalListing, SessionLocal, create_tables, upgrade_postgres_schema
from app.ml.dataset import compute_embedding, parse_sold_date
from app.ml.pricing_pipeline import STRUCTURAL_FEATURES

REQUIRED_COLUMNS = [*STRUCTURAL_FEATURES, "monthly_rent", "listed_date"]


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "بله"}


def load_rentals(source: Path, neighborhood: str = "نامشخص", city: str = "تهران") -> dict[str, int]:
    frame = pd.read_csv(source)
    missing = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")
    if (frame["monthly_rent"] <= 0).any():
        raise ValueError("monthly_rent must be positive")

    create_tables()
    if IS_POSTGRES:
        upgrade_postgres_schema()

    inserted = 0
    skipped = 0
    with SessionLocal() as session:
        existing_ids = {str(value) for value in session.scalars(select(RentalListing.id))}
        for _, row in frame.iterrows():
            listing_id = str(row["id"]) if "id" in frame.columns and not pd.isna(row.get("id")) else str(uuid.uuid4())
            if listing_id in existing_ids:
                skipped += 1
                continue

            features = {column: row[column] for column in STRUCTURAL_FEATURES}
            property_record = Property(
                title=f"اجاره {listing_id[:8]}",
                neighborhood=str(row.get("neighborhood") or neighborhood),
                city=str(row.get("city") or city),
                area_sqm=float(row["area_sqm"]),
                year_built=int(row["year_built"]),
                floor=int(row["floor"]),
                total_floors=int(row["total_floors"]),
                rooms=int(row["rooms"]),
                has_parking=_as_bool(row["has_parking"]),
                has_elevator=_as_bool(row["has_elevator"]),
                has_storage=_as_bool(row["has_storage"]),
                renovated=_as_bool(row["renovated"]),
                light_score=int(row["light_score"]),
                view_score=int(row["view_score"]),
                access_score=int(row["access_score"]),
                latitude=float(row["latitude"]) if "latitude" in frame.columns and not pd.isna(row.get("latitude")) else None,
                longitude=float(row["longitude"]) if "longitude" in frame.columns and not pd.isna(row.get("longitude")) else None,
                status="active",
                feature_embedding=compute_embedding({key: float(value) for key, value in features.items()}),
            )
            property_record.rentals = [
                RentalListing(
                    id=listing_id,
                    monthly_rent=float(row["monthly_rent"]),
                    listed_date=parse_sold_date(row["listed_date"]),
                    source=str(row["source"]) if "source" in frame.columns and not pd.isna(row["source"]) else "import",
                )
            ]
            session.add(property_record)
            existing_ids.add(listing_id)
            inserted += 1
        session.commit()

    return {"rental_listings": inserted, "skipped": skipped}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--neighborhood", default="نامشخص")
    parser.add_argument("--city", default="تهران")
    args = parser.parse_args()
    print(json.dumps(load_rentals(args.source, neighborhood=args.neighborhood, city=args.city), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
