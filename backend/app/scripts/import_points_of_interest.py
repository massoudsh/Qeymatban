"""Import the point-of-interest reference table used for location features.

    python -m app.scripts.import_points_of_interest pois.csv

CSV columns: ``name``, ``kind``, ``latitude``, ``longitude``, optional ``city``.
``kind`` is one of metro, arterial, park, school, hospital, mall. Rows are matched
on name+kind+coordinates, so re-running the same export does not duplicate.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from app.db import IS_POSTGRES, PointOfInterest, SessionLocal, create_tables, upgrade_postgres_schema
from app.ml.location import POI_KINDS

REQUIRED_COLUMNS = ["name", "kind", "latitude", "longitude"]


def load_points(source: Path, city: str = "تهران") -> dict[str, int]:
    frame = pd.read_csv(source)
    missing = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    unknown = sorted(set(frame["kind"].astype(str)) - set(POI_KINDS))
    if unknown:
        raise ValueError(f"Unknown POI kinds: {', '.join(unknown)}; expected one of {', '.join(POI_KINDS)}")
    if frame[["latitude", "longitude"]].isna().any().any():
        raise ValueError("latitude and longitude are required for every POI")

    create_tables()
    if IS_POSTGRES:
        upgrade_postgres_schema()

    inserted = 0
    skipped = 0
    with SessionLocal() as session:
        existing = {
            (row.name, row.kind, round(float(row.latitude), 6), round(float(row.longitude), 6))
            for row in session.query(PointOfInterest).all()
        }
        for _, row in frame.iterrows():
            key = (
                str(row["name"]),
                str(row["kind"]),
                round(float(row["latitude"]), 6),
                round(float(row["longitude"]), 6),
            )
            if key in existing:
                skipped += 1
                continue
            session.add(
                PointOfInterest(
                    name=str(row["name"]),
                    kind=str(row["kind"]),
                    city=str(row.get("city") or city),
                    latitude=float(row["latitude"]),
                    longitude=float(row["longitude"]),
                )
            )
            existing.add(key)
            inserted += 1
        session.commit()

    return {"inserted": inserted, "skipped": skipped}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--city", default="تهران")
    args = parser.parse_args()
    print(json.dumps(load_points(args.source, city=args.city), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
