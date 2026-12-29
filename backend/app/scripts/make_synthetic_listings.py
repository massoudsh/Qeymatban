"""Generate a clearly marked SYNTHETIC Sari/Babolsar listing export for pipeline tests.

The output is not real market data. It exists to exercise the importer/normaliser on
1000 rows of Persian classified-style records (Persian digits, mixed spellings,
multiple sources, duplicate entries).
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

CITIES = {
    "ساری": ("ارگ", "چهل‌دست", "قلیچ", "امیریه", "مهدیه", "سعدی", "فردوسی", "فرهنگ‌شهر",
             "طبرستان", "بهارستان", "شهرک نفت", "رازی", "کشاورز", "ملت", "آفتاب"),
    "بابلسر": ("مرکز شهر", "امیرآباد", "کلمو", "عرب‌خیل", "باغ فلاحت", "بندر", "شهرک دانشگاه",
               "بهنمیر", "فریدون‌کنار", "دریاکنار", "رودبست"),
}
STREETS = ("خیابان آزادی", "بلوار طالقانی", "خیابان فرهنگ", "بلوار امام", "خیابان شهید بهشتی",
           "کوچه گلستان", "بلوار دانشگاه", "خیابان دریا")
SOURCES = (("sheypoor", "شیپور"), ("divar", "دیوار"), ("classified", "آگهی نامه"), ("office", "دفتر مشاور"))
DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa(number: int) -> str:
    return str(number).translate(DIGITS)


def _amount(value: float) -> str:
    """Render in a mix of plain and Persian-word styles."""
    if value >= 1e9 and value % 1e8 == 0:
        billions = int(value // 1e9)
        rest = int((value % 1e9) // 1e6)
        if billions and rest:
            return f"{_fa(billions)} میلیارد و {_fa(rest)} میلیون"
        if billions:
            return f"{_fa(billions)} میلیارد"
    return _fa(int(value))


def generate(rows: int, seed: int, today: date) -> list[dict]:
    rng = random.Random(seed)
    records: list[dict] = []
    for index in range(rows):
        city = rng.choices(tuple(CITIES), weights=(6, 4))[0]
        neighborhood = rng.choice(CITIES[city])
        source, source_label = rng.choice(SOURCES)
        market = "sale" if rng.random() < 0.65 else "rent"
        area = rng.randint(42, 180)
        age = rng.randint(0, 22)
        parking = rng.random() < 0.7
        observed = today - timedelta(days=rng.randint(0, 150))
        if market == "sale":
            price = round(area * rng.randint(35, 95) * 1_000_000, -6)
            deposit = 0
        else:
            price = round(area * rng.randint(180, 650) * 100_000, -5)
            deposit = round(rng.randint(0, 400) * 1_000_000, -6)
        records.append({
            "source": source if rng.random() < 0.8 else source_label,
            "source_id": f"SYN-{index + 1:05d}",
            "market": market,
            "city": city if rng.random() < 0.85 else ("sari" if city == "ساری" else "babolsar"),
            "neighborhood": neighborhood,
            "address": (f"{rng.choice(STREETS)}، {neighborhood}" if rng.random() < 0.85
                        else f"{rng.choice(STREETS)} پلاک {rng.randint(1, 90)} کد {rng.randint(10000000, 99999999)}"),
            "area": str(area) if rng.random() < 0.75 else _fa(area),
            "age": str(age) if rng.random() < 0.8 else "",
            "parking": "دارد" if parking else "ندارد",
            "price": _amount(price) if rng.random() < 0.7 else str(int(price)),
            "deposit": _amount(deposit) if deposit else "0",
            "observed": observed.isoformat(),
            "reference": f"synthetic://listing/{index + 1}",
            "synthetic": "yes",
        })
    # Mix in purposeful near-duplicates across sources (~4%).
    for index in range(rows // 25):
        clone = dict(records[index * 25])
        clone["source"] = "divar" if clone["source"] != "divar" else "sheypoor"
        clone["source_id"] = f"SYN-D{index + 1:04d}"
        clone["reference"] = f"synthetic://dup/{index + 1}"
        records.append(clone)
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=1404)
    parser.add_argument("--today", default="2026-12-29")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    records = generate(args.rows, args.seed, date.fromisoformat(args.today))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(f"synthetic rows written: {len(records)} (NOT real listings)")


if __name__ == "__main__":
    main()
