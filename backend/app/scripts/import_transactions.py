"""Normalize a partner transaction export into Qeymatban's training schema."""

import argparse
import uuid
from pathlib import Path

import pandas as pd

from app.ml.pricing_pipeline import FEATURE_COLUMNS

REQUIRED_COLUMNS = [*FEATURE_COLUMNS, "sold_price"]
# Carried through when present. Dropping neighborhood or coordinates here would
# silently strip the strongest predictors before they ever reach the database.
OPTIONAL_COLUMNS = ["id", "sold_date", "source", "neighborhood", "city", "latitude", "longitude"]

def normalize_transactions(source: Path, destination: Path) -> int:
    frame = pd.read_csv(source)
    missing = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    output = frame[[column for column in [*OPTIONAL_COLUMNS, *REQUIRED_COLUMNS] if column in frame]].copy()
    if "id" not in output:
        output.insert(0, "id", [str(uuid.uuid4()) for _ in range(len(output))])
    output["id"] = output["id"].astype(str).str.strip()
    if output["id"].eq("").any() or output["id"].duplicated().any():
        raise ValueError("Transaction ids must be unique and non-empty")
    for column in [*FEATURE_COLUMNS, "sold_price"]:
        output[column] = pd.to_numeric(output[column], errors="coerce")
    if "sold_date" in output:
        parsed_dates = pd.to_datetime(output["sold_date"], errors="coerce")
        if parsed_dates.isna().any():
            raise ValueError("sold_date must contain valid dates")
        output["sold_date"] = parsed_dates.dt.strftime("%Y-%m-%d")
    if output[REQUIRED_COLUMNS].isna().any().any():
        raise ValueError("Required training values cannot be empty or non-numeric")
    if (output["area_sqm"] <= 0).any() or (output["sold_price"] <= 0).any():
        raise ValueError("area_sqm and sold_price must be positive")
    if (output["year_built"] > 1500).any() or (output["year_built"] < 1300).any():
        raise ValueError("year_built must be between 1300 and 1500")
    if (output["floor"] > output["total_floors"]).any():
        raise ValueError("floor cannot exceed total_floors")
    # Coordinates are optional, but half a location is worse than none.
    coordinates = [column for column in ("latitude", "longitude") if column in output.columns]
    if coordinates:
        for column in coordinates:
            output[column] = pd.to_numeric(output[column], errors="coerce")
        limits = {"latitude": 90, "longitude": 180}
        for column in coordinates:
            present = output[column].notna()
            if output.loc[present, column].abs().gt(limits[column]).any():
                raise ValueError(f"{column} must be between -{limits[column]} and {limits[column]}")
        if len(coordinates) == 2:
            both = output[coordinates[0]].notna() & output[coordinates[1]].notna()
            neither = output[coordinates[0]].isna() & output[coordinates[1]].isna()
            if not (both | neither).all():
                raise ValueError("latitude and longitude must be provided together for every row")
        elif output[coordinates[0]].notna().any():
            raise ValueError("latitude and longitude must be provided together for every row")

    for score in ("light_score", "view_score", "access_score"):
        if not output[score].between(1, 5).all():
            raise ValueError(f"{score} must be between 1 and 5")

    destination.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(destination, index=False)
    return len(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--to-database",
        action="store_true",
        help="Also load the validated rows into the properties/transactions tables",
    )
    parser.add_argument("--neighborhood", default="نامشخص", help="Fallback neighborhood when the CSV omits it")
    parser.add_argument("--city", default="تهران", help="Fallback city when the CSV omits it")
    args = parser.parse_args()

    rows = normalize_transactions(args.source, args.destination)
    print(f"Imported {rows} validated transactions into {args.destination}")

    if args.to_database:
        from app.scripts.load_database import load_transactions

        summary = load_transactions(args.destination, neighborhood=args.neighborhood, city=args.city)
        print(
            f"Loaded {summary['transactions']} transactions and {summary['properties']} properties "
            f"into the database ({summary['skipped']} duplicates skipped)"
        )


if __name__ == "__main__":
    main()
