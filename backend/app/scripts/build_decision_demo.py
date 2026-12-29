"""Generate the offline website demo from explicitly fictional observations."""

import json
from datetime import date, timedelta
from pathlib import Path

from app.ml.decision import Observation, decide

AS_OF = date(2026, 12, 15)
OUTPUT = Path(__file__).resolve().parents[3] / "frontend/lib/decision-demo.json"


def demo() -> dict:
    cases = {}
    for key, neighborhood, area, age, parking, sale, rent in (
        ("saadat", "سعادت‌آباد", 92, 8, True, 18_400_000_000, 42_000_000),
        ("poonak", "پونک", 76, 15, False, 10_400_000_000, 29_000_000),
    ):
        subject = {"city": "تهران", "neighborhood": neighborhood, "area": area, "age": age, "parking": parking}
        rows = []
        for market, target in (("sale", sale), ("rent", rent)):
            for i, (kind, provider, ratio) in enumerate((
                ("contract", "قراردادهای ثبت‌شده", .88), ("contract", "قراردادهای ثبت‌شده", .96),
                ("contract", "قراردادهای ثبت‌شده", 1), ("contract", "قراردادهای ثبت‌شده", 1.06),
                ("contract", "قراردادهای ثبت‌شده", 1.11), ("broker", "دفاتر مشاور املاک", 1.05),
                ("broker", "دفاتر مشاور املاک", .97), ("community", "گزارش محلی", 1.03),
                ("listing", "فید مجاز آگهی", 1.17), ("listing", "فید مجاز آگهی", 1.22),
            )):
                sample_area = area + i - 4
                total = target * ratio * sample_area / area
                rows.append(Observation(provider, kind, market, "تهران", neighborhood, f"{market}-{i}",
                                        AS_OF - timedelta(days=8 + i * 4), "نمونهٔ ساختگی", total * .7
                                        if market == "rent" else total, sample_area, age + i % 4, parking,
                                        total * .3 / .03 if market == "rent" else 0))
            for kind, provider, change in (("statistics", "مرکز آمار ایران", .045),
                                           ("housing", "وزارت راه و شهرسازی", .032),
                                           ("guild", "صنف مشاوران املاک", .021)):
                rows.append(Observation(provider, kind, market, "تهران", "", kind,
                                        AS_OF - timedelta(days=30), "انتساب نمایشی؛ آمار رسمی نیست", change))
        modes = {
            mode: decide(rows, [], mode=mode, **subject, offer=offer, deposit=deposit, today=AS_OF)
            for mode, offer, deposit in (("buy", sale * 1.14, 0), ("price", None, 0),
                                         ("rent", rent * .7, rent * .3 / .03))
        }
        cases[key] = {"subject": subject, "modes": modes}
    return cases


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(demo(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
