"""Import operator-approved CSV exports into an atomic decision snapshot."""

import argparse
import csv
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.ml.decision import CONTEXT, PRIORS, Observation, Outcome, finite_number

MAX_ROWS = 30_000
MAX_BYTES = 16 * 1024 * 1024


def text(row: dict, key: str, *, optional: bool = False) -> str:
    raw = row.get(key)
    value = "" if raw is None else str(raw).strip()
    if (not value and not optional) or len(value) > 200:
        raise ValueError(f"invalid {key}")
    return value


def iso(value: str) -> date:
    return date.fromisoformat(value)


def market(row: dict) -> str:
    value = text(row, "market")
    if value not in {"sale", "rent"}:
        raise ValueError("market must be sale or rent")
    return value


def observation(row: dict) -> Observation:
    kind = text(row, "kind")
    if kind not in PRIORS and kind not in CONTEXT:
        raise ValueError("unknown source kind")
    segment = market(row)
    aggregate = kind in CONTEXT
    age = text(row, "age", optional=True)
    parking = text(row, "parking", optional=True)
    if parking not in {"", "yes", "no"}:
        raise ValueError("parking must be yes, no or empty")
    return Observation(
        provider=text(row, "provider"), kind=kind, market=segment, city=text(row, "city"),
        neighborhood=text(row, "neighborhood", optional=aggregate), key=text(row, "key"),
        observed=iso(text(row, "observed")), reference=text(row, "reference"),
        amount=finite_number(text(row, "amount"), -1 if aggregate else 0 if segment == "rent" else 1,
                             10 if aggregate else 1e15),
        area=0 if aggregate else finite_number(text(row, "area"), 10, 3000),
        age=finite_number(age, 0, 150) if age and not aggregate else None,
        parking=None if not parking or aggregate else parking == "yes",
        deposit=finite_number(row.get("deposit") or "0", 0, 1e15) if segment == "rent" and not aggregate else 0,
    )


def outcome(row: dict) -> Outcome:
    predicted_on = iso(text(row, "predicted_on"))
    closed_on = iso(text(row, "closed_on"))
    if predicted_on >= closed_on:
        raise ValueError("prediction must predate close")
    return Outcome(text(row, "provider"), market(row), text(row, "key"), predicted_on, closed_on,
                   finite_number(text(row, "predicted"), 1, 1e15), finite_number(text(row, "actual"), 1, 1e15),
                   text(row, "reference"))


def validate(observations: list[Observation], outcomes: list[Outcome]) -> None:
    roles: dict[str, str] = {}
    for row in observations:
        if roles.setdefault(row.provider, row.kind) != row.kind:
            raise ValueError("a provider ID must have a single source role")
        if row.kind not in CONTEXT and row.amount == row.deposit == 0:
            raise ValueError("empty rental price")
    seen: set[tuple[str, str, str]] = set()
    for result in outcomes:
        key = (result.provider, result.market, result.key)
        if key in seen:
            raise ValueError("duplicate provider outcome")
        seen.add(key)


def load_snapshot(path: Path) -> tuple[list[Observation], list[Outcome]]:
    with path.open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("snapshot exceeds size limit")
    raw = json.loads(data)
    if not isinstance(raw, dict) or raw.get("schema") != 1:
        raise ValueError("unsupported snapshot version")
    for field in ("observations", "outcomes"):
        rows = raw.get(field)
        if not isinstance(rows, list) or len(rows) > MAX_ROWS or any(not isinstance(row, dict) for row in rows):
            raise ValueError(f"invalid snapshot {field}")
    observations = [observation(row) for row in raw["observations"]]
    outcomes = [outcome(row) for row in raw["outcomes"]]
    validate(observations, outcomes)
    return observations, outcomes


def read_csv(path: Path, parser, remaining: int) -> list:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("CSV exceeds size limit")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        result = []
        for number, row in enumerate(csv.DictReader(handle), 2):
            if len(result) >= remaining:
                raise ValueError("too many CSV rows")
            try:
                result.append(parser(row))
            except ValueError as exc:
                raise ValueError(f"{path.name}:{number}: {exc}") from exc
        if not result:
            raise ValueError(f"{path.name}: no data rows")
        return result


def write_snapshot(path: Path, observations: list[Observation], outcomes: list[Outcome]) -> None:
    validate(observations, outcomes)
    serialized = [{**asdict(row), "parking": "" if row.parking is None else "yes" if row.parking else "no"}
                  for row in observations]
    payload = json.dumps({"schema": 1, "observations": serialized, "outcomes": [asdict(row) for row in outcomes]},
                         ensure_ascii=False, default=str).encode()
    if len(payload) > MAX_BYTES:
        raise ValueError("snapshot exceeds size limit")
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        staged = Path(handle.name)
        try:
            handle.write(payload)
            handle.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", type=Path, action="append", required=True)
    parser.add_argument("--verified-outcomes", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    observations: list[Observation] = []
    for path in args.feed:
        observations.extend(read_csv(path, observation, MAX_ROWS - len(observations)))
    outcomes = read_csv(args.verified_outcomes, outcome, MAX_ROWS) if args.verified_outcomes else []
    write_snapshot(args.output, observations, outcomes)
    print(f"Imported {len(observations)} observations and {len(outcomes)} verified outcomes")


if __name__ == "__main__":
    main()
