"""Import authorised Sari/Babolsar listing exports, qualify them and emit sample JSON.

Input is a CSV or JSON export supplied by the operator (official feed, cooperation
export or manually prepared classifieds data). This command never fetches network
pages and does not accept personal contact details.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.ml.listings import (
    MIN_QUALITY_DEFAULT,
    Listing,
    decision_csv_rows,
    parse_date,
    qualify,
    snapshot_payload,
)

MAX_ROWS = 30_000
MAX_BYTES = 16 * 1024 * 1024
FIELDS = ("source", "source_id", "market", "city", "neighborhood", "address", "area", "age",
          "parking", "price", "deposit", "observed", "reference")
ALIASES = {
    "source": ("source", "platform", "منبع", "پلتفرم", "سایت"),
    "source_id": ("source_id", "id", "کد", "شناسه", "کد آگهی", "شناسه آگهی"),
    "market": ("market", "deal", "نوع معامله", "نوع", "معامله", "برای"),
    "city": ("city", "شهر"),
    "neighborhood": ("neighborhood", "region", "محله", "منطقه", "ناحیه"),
    "address": ("address", "آدرس", "نشانی", "آدرس ملک"),
    "area": ("area", "متراژ", "مساحت", "متراژ (مترمربع)", "متراژ کل"),
    "age": ("age", "سن", "سن بنا"),
    "parking": ("parking", "پارکینگ"),
    "price": ("price", "amount", "قیمت", "مبلغ", "اجاره", "اجاره ماهانه", "قیمت کل", "قیمت فروش"),
    "deposit": ("deposit", "ودیعه", "رهن", "ودیعه (تومان)"),
    "observed": ("observed", "published_at", "date", "تاریخ", "تاریخ انتشار", "تاریخ آگهی"),
    "reference": ("reference", "url", "لینک", "لینک آگهی", "مرجع"),
}


def _header(value: str) -> str:
    return re.sub(r"[\s\u200c\u200d_()\-]+", "", str(value).strip().casefold())


COLUMNS = {key: canonical for canonical, names in ALIASES.items() for key in map(_header, names)}


def canonicalize(row: dict, overrides: dict[str, str]) -> dict:
    result: dict = {}
    for raw_key, value in row.items():
        if raw_key is None:
            continue
        key = _header(raw_key)
        target = overrides.get(key) or COLUMNS.get(key)
        if target and target not in result:
            result[target] = value
    return result


def read_rows(path: Path, overrides: dict[str, str]) -> list[dict]:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name}: file exceeds size limit")
    if path.suffix.casefold() == ".json":
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        rows = raw.get("listings") if isinstance(raw, dict) else raw
        if not isinstance(rows, list) or any(not isinstance(item, dict) for item in rows):
            raise ValueError(f"{path.name}: expected a list of listing objects")
    else:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
    if len(rows) > MAX_ROWS:
        raise ValueError(f"{path.name}: too many rows (max {MAX_ROWS})")
    return [canonicalize(row, overrides) for row in rows]


def write_json(path: Path, payload: dict) -> None:
    data = json.dumps(payload, ensure_ascii=False, indent=1).encode()
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        staged = Path(handle.name)
        try:
            handle.write(data)
            handle.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def write_decision_csv(path: Path, listings: list[Listing]) -> None:
    rows = decision_csv_rows(listings)
    columns = ["provider", "kind", "market", "city", "neighborhood", "key", "observed",
               "reference", "amount", "area", "age", "parking", "deposit"]
    with NamedTemporaryFile("w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False) as handle:
        staged = Path(handle.name)
        try:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
            handle.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def parse_overrides(values: list[str]) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for value in values:
        name, separator, target = value.partition("=")
        if not separator or target not in FIELDS:
            raise SystemExit(f"invalid --map value: {value}; use '<header>=<field>'")
        overrides[_header(name)] = target
    return overrides


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, action="append", required=True, help="CSV or JSON export file")
    parser.add_argument("--output", type=Path, required=True, help="qualified sample snapshot (JSON)")
    parser.add_argument("--decision-csv", type=Path, help="optional listing feed for import_decision_feeds")
    parser.add_argument("--map", action="append", default=[], help="extra header mapping, e.g. 'ستون قیمت=price'")
    parser.add_argument("--limit", type=int, help="cap accepted samples after quality ranking")
    parser.add_argument("--min-quality", type=int, default=MIN_QUALITY_DEFAULT)
    parser.add_argument("--today", help="reference date (ISO or Jalali) for deterministic runs")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        raise SystemExit("--limit must be positive")
    if not 0 <= args.min_quality <= 100:
        raise SystemExit("--min-quality must be between 0 and 100")
    today = parse_date(args.today) if args.today else date.today()
    if today is None:
        raise SystemExit("invalid --today")
    overrides = parse_overrides(args.map)
    raw_rows: list[dict] = []
    for path in args.input:
        rows = read_rows(path, overrides)
        if len(raw_rows) + len(rows) > MAX_ROWS:
            raise SystemExit(f"too many rows across inputs (max {MAX_ROWS})")
        raw_rows.extend(rows)
    listings, rejections, summary = qualify(
        raw_rows, today=today, min_quality=args.min_quality, limit=args.limit
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, snapshot_payload(listings, summary, today=today))
    if args.decision_csv:
        args.decision_csv.parent.mkdir(parents=True, exist_ok=True)
        write_decision_csv(args.decision_csv, listings)
    print(json.dumps({"summary": summary, "sample_rejections": [
        {"row": item.row, "reason": item.reason} for item in rejections[:10]
    ]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
