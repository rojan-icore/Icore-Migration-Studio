"""Streaming source profiling. No row values are persisted except safe code values."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path
from .privacy import is_pii, safe_label_values, visible_codes

csv.field_size_limit(50 * 1024 * 1024)
MAX_EXACT = 512
MAX_SAMPLE = 256


def shape(value: str) -> str:
    return "".join("9" if char.isdigit() else "A" if char.isupper() else "a" if char.islower() else char
                   for char in value[:80])


def kind(value: str) -> str:
    if re.fullmatch(r"[-+]?\d+", value):
        return "int"
    if re.fullmatch(r"[-+]?\d+\.\d+", value):
        return "decimal"
    if re.fullmatch(r"\d{4}-\d\d-\d\d(?:[ T].*)?", value):
        return "datetime" if " " in value or "T" in value else "date"
    if value.lower() in {"true", "false", "yes", "no", "y", "n", "t", "f"}:
        return "bool-like"
    return "text"


class ColumnStats:
    def __init__(self, name: str):
        self.name = name
        self.nulls = 0
        self.min_length = 10**9
        self.max_length = 0
        self.types: Counter[str] = Counter()
        self.shapes: Counter[str] = Counter()
        self.values: Counter[str] = Counter()
        self.exact: set[str] | None = set()
        self.registers = bytearray(256)

    def add(self, raw: str) -> None:
        value = raw.strip()
        if not value:
            self.nulls += 1
            return
        self.min_length = min(self.min_length, len(value))
        self.max_length = max(self.max_length, len(value))
        self.types[kind(value)] += 1
        value_shape = shape(value)
        if value_shape in self.shapes or len(self.shapes) < 64:
            self.shapes[value_shape] += 1
        if len(self.values) < 64 or value in self.values:
            self.values[value] += 1
        if self.exact is not None:
            self.exact.add(value)
            if len(self.exact) > MAX_EXACT:
                self.exact = None
        digest = int.from_bytes(hashlib.blake2b(value.encode(), digest_size=8).digest(), "big")
        slot = digest & 255
        bits = digest >> 8
        rank = 57 - bits.bit_length() if bits else 57
        self.registers[slot] = max(self.registers[slot], rank)

    def distinct(self) -> int:
        if self.exact is not None:
            return len(self.exact)
        m = len(self.registers)
        z = sum(2.0 ** -x for x in self.registers)
        estimate = .7213 / (1 + 1.079 / m) * m * m / z
        empty = self.registers.count(0)
        return round(m * math.log(m / empty)) if empty and estimate < 2.5 * m else round(estimate)

    def public(self, rows: int, privacy: str) -> dict:
        nonblank = rows - self.nulls
        distinct = self.distinct()
        values = list(self.values)
        pii = is_pii(self.name, values[:100])
        dominant = self.types.most_common(1)[0][0] if self.types else "text"
        inferred = "id" if self.name.lower().endswith("_id") else "code" if not pii and distinct <= 40 else dominant
        exact_unique = self.exact is not None and nonblank == rows and distinct == rows
        candidate_key = exact_unique or (self.exact is None and self.nulls == 0 and self.name.lower().endswith("_id") and distinct >= rows * .95)
        result = {"name": self.name, "type": inferred, "null_pct": round(self.nulls * 100 / rows, 2) if rows else 0,
                  "distinct_count": distinct, "distinct_approximate": self.exact is None,
                  "min_length": 0 if not nonblank else self.min_length, "max_length": self.max_length,
                  "unique": exact_unique if self.exact is not None else None, "candidate_key": candidate_key,
                  "shapes": [item for item, _ in self.shapes.most_common(5)], "pii": pii,
                  "top_values": visible_codes(self.name, values, distinct) if self.exact is not None else []}
        if privacy == "samples" and not result["top_values"]:
            result["sample_values"] = values[:5]
        return result


MAX_LOOKUP_ROWS = 200
LABEL_NAMES = {"description", "descript", "name", "label", "title", "abbreviation", "abbrev"}


def mark_lookup_label(public: list[dict], stats: dict[str, ColumnStats], rows: int) -> None:
    """Expose the label of a small catalog table (e.g. paytype: id + description).

    Such tables are practice configuration, not patient data, and their labels are the
    only way to know what codes like adjustment_type 1..5 mean. A table qualifies only
    when it is small, has exactly one label column, and every other column is an ID or
    a safe code; each label must also look like a short label, not personal data.
    """
    if not rows or rows > MAX_LOOKUP_ROWS:
        return
    others = [column for column in public if column["name"].lower() not in LABEL_NAMES]
    labels = [column for column in public if column["name"].lower() in LABEL_NAMES]
    if len(labels) != 1 or not all(column["type"] in {"id", "code"} for column in others):
        return
    label = labels[0]
    column = stats[label["name"]]
    values = list(column.values)
    if column.exact is None or len(column.exact) > 64 or not safe_label_values(values):
        return
    label.update({"pii": False, "type": "code", "lookup_label": True, "top_values": sorted(values)})


def profile_source(source: Path, privacy: str = "strict") -> dict:
    tables = []
    samples: dict[tuple[str, str], set[str]] = {}
    for path in sorted(source.glob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            columns = reader.fieldnames or []
            if not columns or len(columns) != len(set(columns)):
                raise ValueError(f"Invalid CSV header in {path.name}")
            stats = {name: ColumnStats(name) for name in columns}
            rows = 0
            for row in reader:
                rows += 1
                for name in columns:
                    value = row.get(name) or ""
                    stats[name].add(value)
                    if name.lower().endswith("_id") and len(samples.setdefault((path.stem, name), set())) < MAX_SAMPLE and value.strip():
                        samples[(path.stem, name)].add(value.strip())
            public = [stats[name].public(rows, privacy) for name in columns]
            mark_lookup_label(public, stats, rows)
            tables.append({"name": path.stem, "file": path.name, "rows": rows,
                           "columns": public,
                           "candidate_primary_keys": [column["name"] for column in public if column["candidate_key"]]})
    if not tables:
        raise ValueError("No CSV files found in source folder")
    fks = []
    for (left_table, left_col), left in samples.items():
        if not left or left_col.lower() in {"id"}:
            continue
        for (right_table, right_col), right in samples.items():
            if left_table == right_table and left_col == right_col:
                continue
            if right_col.lower() not in {"id", right_table + "_id"} and not right_col.lower().endswith("_id"):
                continue
            if not (left_col.lower().replace("_id", "") in right_col.lower() or right_table in left_col.lower()):
                continue
            overlap = len(left & right) / len(left)
            if overlap >= .95:
                fks.append({"from": f"{left_table}.{left_col}", "to": f"{right_table}.{right_col}", "overlap": round(overlap, 3)})
    return {"tables": tables, "candidate_foreign_keys": fks, "privacy": privacy}


def write_profile(source: Path, run_dir: Path, privacy: str) -> dict:
    result = profile_source(source, privacy)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "profile.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result
