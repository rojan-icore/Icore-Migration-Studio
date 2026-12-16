"""Deterministic, closed mapping interpreter. Source rows never leave this module."""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
import signal
import sqlite3
import tempfile
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Iterator

try:
    import jsonschema
except ImportError:  # clear error on mapping use, while profile remains usable
    jsonschema = None

SCHEMA_PATH = Path(__file__).with_name("mapping_schema.json")
OPS = {"trim", "upper", "lower", "blank_to_null", "concat", "coalesce", "substring",
       "regex_extract", "parse_date", "parse_datetime", "add_minutes", "money", "value_map",
       "case", "split_list", "join_list", "tooth_universal", "surfaces", "phone10", "bool",
       "lookup", "row_number", "abs", "negate", "as_of"}
CONDITIONS = {"eq", "ne", "in", "not_in", "blank", "not_blank", "gt", "lt", "and", "or", "not"}
SURFACES = {"M": "mesial", "O": "occlusal", "D": "distal", "B": "buccal", "F": "facial", "L": "lingual", "I": "incisal", "W": "whole"}


def schema_for_target(fields: list[str]) -> dict:
    schema = json.loads(SCHEMA_PATH.read_text())
    columns = schema["properties"]["sources"]["items"]["properties"]["columns"]
    columns["properties"] = {name: {"anyOf": [{"$ref": "#/$defs/expression"}, {"type": "null"}]} for name in fields}
    columns["required"] = fields
    return schema


def safe_regex(pattern: str) -> re.Pattern[str]:
    if len(pattern) > 120 or re.search(r"\(\?[=!<]|\\[1-9]|\([^)]*[+*][^)]*\)[+*{]|\{\d+,\d*\}.*\{", pattern):
        raise ValueError("Unsafe regular expression")
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise ValueError("Invalid regular expression") from exc


def regex_search(pattern: str, value: str) -> re.Match[str] | None:
    compiled = safe_regex(pattern)
    def timeout(_signum: int, _frame: Any) -> None:
        raise ValueError("Regular expression timed out")
    previous = signal.signal(signal.SIGALRM, timeout)
    signal.setitimer(signal.ITIMER_REAL, .05)
    try:
        return compiled.search(value[:4096])
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def validate_expression(expr: dict | None, available: set[str], value_maps: dict) -> None:
    if expr is None:
        return
    if not isinstance(expr, dict):
        raise ValueError("Expression must be an object")
    if "col" in expr:
        if expr["col"] not in available:
            raise ValueError(f"Unknown source column: {expr['col']}")
        return
    if "const" in expr:
        return
    op = expr.get("op")
    if op not in OPS:
        raise ValueError(f"Unknown operation: {op}")
    if op == "lookup":
        if expr.get("col") not in available:
            raise ValueError(f"Unknown lookup column: {expr.get('col')}")
        return
    if op == "regex_extract":
        safe_regex(expr.get("pattern", ""))
    if op == "value_map" and value_maps is not None and expr.get("map") not in value_maps:
        raise ValueError(f"Unknown value map: {expr.get('map')}")
    for arg in expr.get("args", []):
        validate_expression(arg, available, value_maps)
    for case in expr.get("cases", []):
        validate_condition(case["when"], available, value_maps)
        validate_expression(case["then"], available, value_maps)
    if "else" in expr:
        validate_expression(expr["else"], available, value_maps)
    for part in expr.get("partition_by", []):
        validate_expression(part, available, value_maps)


def validate_condition(condition: dict | None, available: set[str], value_maps: dict) -> None:
    if condition is None:
        return
    op = condition.get("op")
    if op not in CONDITIONS:
        raise ValueError(f"Unknown condition: {op}")
    for arg in condition.get("args", []):
        if op in {"and", "or", "not"}:
            validate_condition(arg, available, value_maps)
        else:
            validate_expression(arg, available, value_maps)


def normalize_table_names(spec: dict, tables: set[str]) -> None:
    """Rewrite `patient.csv` / `patient.csv.sex` to `patient` / `patient.sex` in place.

    Models sometimes name a table by its file; this is unambiguous, so fix it rather
    than rejecting an otherwise valid mapping.
    """
    def fix_table(name: str) -> str:
        return name[:-4] if name.endswith(".csv") and name[:-4] in tables else name

    def fix_column(name: str) -> str:
        table, dot, rest = name.partition(".csv.")
        return f"{table}.{rest}" if dot and table in tables else name

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if isinstance(value.get("col"), str):
                value["col"] = fix_column(value["col"])
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    for source in spec.get("sources", []):
        source["from"] = fix_table(source["from"])
        for join in source.get("joins", []):
            join["table"] = fix_table(join["table"])
            join["on"] = [[fix_column(part) for part in pair] for pair in join["on"]]
        for path_spec in source.get("file_paths", []):
            path_spec["template"] = re.sub(r"\{([A-Za-z0-9_]+)\.csv\.", r"{\1.", path_spec["template"])
        walk([source.get("where"), source.get("group_by"), source.get("aggregates"), source.get("columns")])


def qualify_columns(spec: dict, source_headers: dict[str, list[str]]) -> None:
    """Rewrite a bare `practice_id` to `practice.practice_id` in place, but only when
    exactly one table in that source (its base table or a join) has the column."""
    def owners(name: str, tables: list[str]) -> list[str]:
        return [table for table in tables if name in source_headers.get(table, [])]

    aggregates: set[str] = set()

    def fix(name: str, tables: list[str]) -> str:
        if "." in name:
            return name
        found = [f"{table}.{name}" for table in owners(name, tables)]
        if name in aggregates:
            found.append(f"agg.{name}")  # an aggregate referred to by its bare name
        return found[0] if len(found) == 1 else name

    def walk(value: Any, tables: list[str]) -> None:
        if isinstance(value, dict):
            if isinstance(value.get("col"), str):
                value["col"] = fix(value["col"], tables)
            for item in value.values():
                walk(item, tables)
        elif isinstance(value, list):
            for item in value:
                walk(item, tables)

    for source in spec.get("sources", []):
        tables = [source["from"]]
        aggregates.clear()
        for join in source.get("joins", []):
            join["on"] = [[fix(pair[0], tables), fix(pair[1], [join["table"]])] if len(pair) == 2 else pair
                          for pair in join["on"]]
            tables.append(join["table"])
        walk([source.get("where"), source.get("group_by"), source.get("aggregates")], tables)
        aggregates.update(item.get("name", "") for item in source.get("aggregates", []))
        walk(source.get("columns"), tables)  # only output columns may read aggregates


def validate_mapping(spec: dict, target_fields: list[str], source_headers: dict[str, list[str]], value_maps: dict) -> None:
    if jsonschema is None:
        raise RuntimeError("Install jsonschema to validate mapping specs")
    normalize_table_names(spec, set(source_headers))
    qualify_columns(spec, source_headers)
    jsonschema.validate(spec, schema_for_target(target_fields))
    for source in spec["sources"]:
        base = source["from"]
        if base not in source_headers:
            raise ValueError(f"Unknown source table: {base}")
        available = {f"{base}.{name}" for name in source_headers[base]}
        for join in source["joins"]:
            table = join["table"]
            if table not in source_headers:
                raise ValueError(f"Unknown joined table: {table}")
            right = {f"{table}.{name}" for name in source_headers[table]}
            if not join["on"]:
                raise ValueError("A join needs at least one column pair")
            for pair in join["on"]:
                if len(pair) != 2 or pair[0] not in available or pair[1] not in right:
                    raise ValueError("Join references an unknown column")
            available |= right
        validate_condition(source["where"], available, value_maps)
        for expr in source["group_by"]:
            validate_expression(expr, available, value_maps)
        aggregate_names = {item["name"] for item in source["aggregates"]}
        if len(aggregate_names) != len(source["aggregates"]):
            raise ValueError("Duplicate aggregate name")
        for item in source["aggregates"]:
            validate_expression(item["expr"], available, value_maps)
        available |= {f"agg.{name}" for name in aggregate_names}
        for expr in source["columns"].values():
            validate_expression(expr, available, value_maps)
        for review in source["reviews"]:
            if review["target_column"] not in target_fields:
                raise ValueError("Review references an unknown target column")


def _as_text(value: Any) -> str:
    return "" if value is None else str(value)


def expression_columns(expr: Any, found: set[str] | None = None) -> set[str]:
    """Every qualified source column an expression or condition reads."""
    found = set() if found is None else found
    if isinstance(expr, dict):
        if isinstance(expr.get("col"), str):
            found.add(expr["col"])
        for value in expr.values():
            expression_columns(value, found)
    elif isinstance(expr, list):
        for value in expr:
            expression_columns(value, found)
    return found


def new_map_stats() -> dict:
    return {"rows": 0, "blank": 0, "unmatched": 0, "distinct_unmatched": set()}


class Evaluator:
    def __init__(self, value_maps: dict, map_stats: dict | None = None, as_of: str = ""):
        self.value_maps = value_maps
        # Midnight of the package's cutover (or extraction) day: "now" for past/future rules.
        self.as_of = as_of
        self.counters: dict[tuple, int] = defaultdict(int)
        # Local-only counts of code lookups; values never leave this process.
        self.map_stats = map_stats if map_stats is not None else defaultdict(new_map_stats)

    def expr(self, item: dict | None, row: dict[str, Any]) -> Any:
        if item is None:
            return ""
        if "col" in item and "op" not in item:
            return row.get(item["col"], "")
        if "const" in item:
            return item["const"]
        op = item["op"]
        if op == "lookup":
            return row.get(item["col"], "")
        if op == "case":
            for branch in item["cases"]:
                if self.condition(branch["when"], row):
                    return self.expr(branch["then"], row)
            return self.expr(item["else"], row)
        if op == "as_of":
            return self.as_of
        if op == "row_number":
            key = tuple(_as_text(self.expr(part, row)) for part in item["partition_by"])
            self.counters[(id(item), key)] += 1
            return str(self.counters[(id(item), key)])
        args = [self.expr(arg, row) for arg in item.get("args", [])]
        first = _as_text(args[0]) if args else ""
        if op == "trim": return first.strip()
        if op == "upper": return first.upper()
        if op == "lower": return first.lower()
        if op == "blank_to_null": return "" if not first.strip() else first
        if op == "concat": return item["sep"].join(_as_text(arg) for arg in args)
        if op == "coalesce": return next((_as_text(arg) for arg in args if _as_text(arg).strip()), "")
        if op == "substring": return first[item["start"]: item["start"] + item["length"]]
        if op == "regex_extract":
            match = regex_search(item["pattern"], first)
            return match.group(item["group"]) if match else ""
        if op in {"parse_date", "parse_datetime"}:
            if not first: return ""
            parsed = parse_auto(first) if item["format"] == "auto" else dt.datetime.strptime(first, item["format"])
            return parsed.date().isoformat() if op == "parse_date" else parsed.isoformat(timespec="seconds")
        if op == "add_minutes":
            if not first: return ""
            return (dt.datetime.fromisoformat(first) + dt.timedelta(minutes=int(_as_text(args[1])))).isoformat(timespec="seconds")
        if op in {"money", "abs", "negate"}:
            if not first: return ""
            number = Decimal(first.replace("$", "").replace(",", ""))
            if op == "money":
                if item["abs"]: number = abs(number)
                if item["negate"]: number = -number
            elif op == "abs": number = abs(number)
            else: number = -number
            return str(number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        if op == "value_map":
            table = self.value_maps[item["map"]]
            values = table.get("values", {})
            stats = self.map_stats[item["map"]]
            stats["rows"] += 1
            if first in values:
                return values[first]
            if not first.strip():
                stats["blank"] += 1
            else:
                # A real source code with no mapping: never silently accept the default.
                stats["unmatched"] += 1
                stats["distinct_unmatched"].add(first)
            return table.get("default", "")
        if op == "split_list": return [part.strip() for part in first.split(item["sep"]) if part.strip()]
        if op == "join_list": return item["sep"].join(part for arg in args for part in (arg if isinstance(arg, list) else _as_text(arg).split("|")) if part)
        if op == "tooth_universal": return tooth_universal(first, item.get("notation", "universal"))
        if op == "surfaces": return "|".join(SURFACES.get(char, char.lower()) for char in first.upper() if char.isalpha())
        if op == "phone10":
            digits = re.sub(r"\D", "", first)
            return digits[1:] if len(digits) == 11 and digits.startswith("1") else digits if len(digits) == 10 else ""
        if op == "bool": return {"y": "true", "yes": "true", "1": "true", "t": "true", "true": "true", "n": "false", "no": "false", "0": "false", "f": "false", "false": "false"}.get(first.lower(), "")
        raise ValueError(f"Unknown operation: {op}")

    def condition(self, item: dict, row: dict[str, Any]) -> bool:
        op = item["op"]
        if op == "and": return all(self.condition(part, row) for part in item["args"])
        if op == "or": return any(self.condition(part, row) for part in item["args"])
        if op == "not": return not self.condition(item["args"][0], row)
        args = [_as_text(self.expr(arg, row)) for arg in item["args"]]
        if op == "blank": return not args[0].strip()
        if op == "not_blank": return bool(args[0].strip())
        if op == "eq": return args[0] == args[1]
        if op == "ne": return args[0] != args[1]
        if op == "in": return args[0] in args[1:]
        if op == "not_in": return args[0] not in args[1:]
        if op in {"gt", "lt"}:
            try:
                left, right = Decimal(args[0]), Decimal(args[1])
            except InvalidOperation:
                left, right = args[0], args[1]
            return left > right if op == "gt" else left < right
        raise ValueError(f"Unknown condition: {op}")


AUTO_FORMATS = ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d %H:%M", "%Y-%m-%d", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M",
                "%m/%d/%Y", "%Y%m%d")


def parse_auto(value: str) -> dt.datetime:
    """Dates as PMS exports write them: ISO or SQL Anywhere, or US month/day/year."""
    value = value.strip()
    if value.endswith("Z") or re.search(r"[+-]\d\d:\d\d$", value):
        value = re.sub(r"(Z|[+-]\d\d:\d\d)$", "", value)
    for fmt in AUTO_FORMATS:
        try:
            return dt.datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError("Unrecognized date format")


def tooth_universal(value: str, notation: str = "universal") -> str:
    value = value.strip().upper()
    if notation == "universal" and (value in {str(n) for n in range(1, 33)} or value in "ABCDEFGHIJKLMNOPQRST"):
        return value
    if notation == "fdi" and re.fullmatch(r"[1-4][1-8]", value):
        quadrant, position = int(value[0]), int(value[1])
        return str([9-position, 8+position, 25-position, 24+position][quadrant-1])
    if notation == "fdi" and re.fullmatch(r"[5-8][1-5]", value):
        quadrant, position = int(value[0]), int(value[1])
        return ["EDCBA", "FGHIJ", "ONMLK", "PQRST"][quadrant-5][position-1]
    return value


class TableStore:
    """Streams base rows; materializes only joined tables in a temporary SQLite file."""
    def __init__(self, source: Path, headers: dict[str, list[str]], temp_dir: Path):
        self.source, self.headers = source, headers
        self.db = sqlite3.connect(temp_dir / "joins.sqlite")
        self.indexed: set[tuple[str, tuple[str, ...]]] = set()
        self.loaded: set[str] = set()

    def rows(self, table: str) -> Iterator[dict[str, str]]:
        with (self.source / f"{table}.csv").open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                yield {f"{table}.{key}": value or "" for key, value in row.items()}

    @staticmethod
    def q(identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'

    def prepare(self, table: str, columns: list[str]) -> None:
        if table not in self.loaded:
            fields = self.headers[table]
            self.db.execute(f"CREATE TABLE {self.q(table)} ({', '.join(self.q(f) + ' TEXT' for f in fields)})")
            marks = ",".join("?" for _ in fields)
            query = f"INSERT INTO {self.q(table)} VALUES ({marks})"
            with (self.source / f"{table}.csv").open(encoding="utf-8-sig", newline="") as handle:
                self.db.executemany(query, ([row.get(field, "").strip() for field in fields] for row in csv.DictReader(handle)))
            self.db.commit()
            self.loaded.add(table)
        key = (table, tuple(columns))
        if key not in self.indexed:
            index_name = "idx_" + str(len(self.indexed))
            self.db.execute(f"CREATE INDEX {self.q(index_name)} ON {self.q(table)} ({', '.join(self.q(c) for c in columns)})")
            self.indexed.add(key)

    def joined(self, base_row: dict[str, str], join: dict) -> Iterator[dict[str, str]]:
        table = join["table"]
        pairs = join["on"]
        right_columns = [pair[1].split(".", 1)[1] for pair in pairs]
        self.prepare(table, right_columns)
        where = " AND ".join(f"{self.q(col)} = ?" for col in right_columns)
        values = [_as_text(base_row.get(pair[0], "")).strip() for pair in pairs]
        cursor = self.db.execute(f"SELECT * FROM {self.q(table)} WHERE {where} ORDER BY rowid", values)
        found = False
        for row in cursor:
            found = True
            yield {**base_row, **{f"{table}.{field}": value for field, value in zip(self.headers[table], row)}}
        if not found and join["type"] == "left":
            yield {**base_row, **{f"{table}.{field}": "" for field in self.headers[table]}}

    def close(self) -> None:
        self.db.close()


def _aggregate(items: list[dict], row: dict, evaluator: Evaluator, state: dict) -> None:
    for item in items:
        name, op = item["name"], item["op"]
        value = _as_text(evaluator.expr(item["expr"], row))
        if op == "count": state[name] = state.get(name, 0) + 1
        elif op == "first": state.setdefault(name, value)
        elif op == "sum": state[name] = state.get(name, Decimal(0)) + (Decimal(value) if value else Decimal(0))
        elif op == "min": state[name] = min(state.get(name, value), value)
        elif op == "max": state[name] = max(state.get(name, value), value)
        elif op == "list":
            # Distinct non-blank values in source order, `|`-separated (iCoreOS list columns).
            parts = state.setdefault(name, [])
            if value.strip() and value not in parts:
                parts.append(value)


def _agg_context(state: dict) -> dict[str, str]:
    return {f"agg.{name}": "|".join(value) if isinstance(value, list) else _as_text(value) for name, value in state.items()}


def source_rows(source: dict, store: TableStore, evaluator: Evaluator) -> Iterator[dict]:
    """Base rows of one mapping source, joined and filtered by its `where`."""
    def apply_join(rows: Iterator[dict], join: dict) -> Iterator[dict]:
        for row in rows:
            yield from store.joined(row, join)
    for base in store.rows(source["from"]):
        joined = iter((base,))
        for join in source["joins"]:
            joined = apply_join(joined, join)
        for row in joined:
            if source["where"] is None or evaluator.condition(source["where"], row):
                yield row


class _UnknownMaps(dict):
    """Value maps not yet created evaluate to blank while probing inputs."""
    def __missing__(self, _key: str) -> dict:
        return {"values": {}, "default": ""}


def observed_inputs(source: dict, expressions: list[dict], store: TableStore, value_maps: dict,
                    limit: int = 200) -> list[list[str] | None]:
    """Distinct non-blank values each expression produces over this source's rows.

    Used to learn the exact codes a value_map will receive (after trim/upper/concat),
    so the map's keys match conversion. None means more than `limit` distinct values.
    Results stay local; callers decide whether they are safe to send anywhere.
    """
    evaluator = Evaluator(_UnknownMaps(value_maps))
    seen: list[set[str] | None] = [set() for _ in expressions]
    try:
        for row in source_rows(source, store, evaluator):
            for index, expression in enumerate(expressions):
                bucket = seen[index]
                if bucket is None:
                    continue
                try:
                    value = _as_text(evaluator.expr(expression, row)).strip()
                except Exception:
                    continue
                if value:
                    bucket.add(value)
                    if len(bucket) > limit:
                        seen[index] = None
            if all(bucket is None for bucket in seen):
                break
    except Exception:
        return [None for _ in expressions]
    return [sorted(bucket) if bucket is not None else None for bucket in seen]


def mapped_rows(spec: dict, store: TableStore, value_maps: dict, temp_dir: Path,
                map_stats: dict | None = None, as_of: str = "") -> Iterator[dict[str, str]]:
    for source in spec["sources"]:
        evaluator = Evaluator(value_maps, map_stats, as_of)
        def inputs() -> Iterator[dict]:
            yield from source_rows(source, store, evaluator)
        if source["group_by"]:
            grouped = sqlite3.connect(temp_dir / "groups.sqlite")
            grouped.execute("DROP TABLE IF EXISTS group_rows")
            grouped.execute("CREATE TABLE group_rows (key TEXT, payload TEXT)")
            grouped.executemany("INSERT INTO group_rows VALUES (?,?)", ((json.dumps([evaluator.expr(x, row) for x in source["group_by"]]), json.dumps(row)) for row in inputs()))
            current, first, aggregate_state = None, None, {}
            for key, payload in grouped.execute("SELECT key,payload FROM group_rows ORDER BY key,rowid"):
                row = json.loads(payload)
                if current is not None and key != current:
                    context = {**first, **_agg_context(aggregate_state)}
                    yield _render(source, context, evaluator)
                    aggregate_state = {}
                if key != current:
                    current, first = key, row
                _aggregate(source["aggregates"], row, evaluator, aggregate_state)
            if current is not None:
                context = {**first, **_agg_context(aggregate_state)}
                yield _render(source, context, evaluator)
            grouped.close()
        else:
            for row in inputs():
                yield _render(source, row, evaluator)


def _render(source: dict, row: dict, evaluator: Evaluator) -> dict[str, str]:
    result = {}
    for name, expression in source["columns"].items():
        try:
            value = evaluator.expr(expression, row)
        except Exception:
            raise ValueError(f"Expression failed for target column {name}") from None
        result[name] = "|".join(map(str, value)) if isinstance(value, list) else _as_text(value).strip()
    templates = []
    for path_spec in source["file_paths"]:
        def replace(match: re.Match[str]) -> str:
            return _as_text(row.get(match.group(1), "")).strip()
        templates.append((path_spec["kind"], re.sub(r"\{([A-Za-z0-9_.]+)\}", replace, path_spec["template"])))
    result["__file_candidates"] = templates  # local-only metadata, never a CSV column
    return result
