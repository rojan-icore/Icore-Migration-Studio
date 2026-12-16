"""Write exact iCoreOS CSV package and run its official tools."""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from .engine import TableStore, mapped_rows, new_map_stats, validate_mapping
from . import eaglesoft_files as eaglesoft_file_stage
from .files import attach
from .privacy import safe_validator_errors, safe_validator_warnings

SPEC_TOOLS = Path(__file__).resolve().parents[2] / "icore_format/icoreos-data-schema/tools"
sys.path.insert(0, str(SPEC_TOOLS))
from spec import ENTITIES, SPEC_VERSION  # noqa: E402


def source_headers(source: Path) -> dict[str, list[str]]:
    headers = {}
    for path in source.glob("*.csv"):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            fields = next(csv.reader(handle), None)
        if not fields or len(fields) != len(set(fields)):
            raise ValueError(f"Invalid source header in {path.name}")
        headers[path.stem] = fields
    return headers


def convert(source: Path, output: Path, mapping: dict, files_root: Path | None = None) -> dict:
    headers = source_headers(source)
    specs = mapping.get("files", {})
    value_maps = mapping.get("value_maps", {})
    if not PACKAGE_ID.fullmatch(output.name):
        raise ValueError("Output folder name must be a valid package_id: 3-81 lower-case letters, digits and hyphens")
    if not mapping.get("extracted_at"):
        raise ValueError("Mapping needs a fixed extracted_at timestamp for deterministic output")
    if output.exists():
        raise ValueError("Output package folder already exists")
    for entity in ENTITIES:
        spec = specs.get(entity["file"])
        if spec:
            if spec.get("target") != entity["file"]:
                raise ValueError(f"Mapping target mismatch for {entity['file']}")
            validate_mapping(spec, [field["name"] for field in entity["fields"]], headers, value_maps)
    output.mkdir(parents=True)
    (output / "data").mkdir()
    counts = {}
    missing = []
    roots = [root for root in [files_root, files_root / "files" if files_root else None,
                               source / "files", source.parent / "files", source.parent, source]
             if root and root.is_dir()]
    map_stats = defaultdict(new_map_stats)
    # A one-office practice: a blank office on a row can only mean that office, which is
    # also what the iCoreOS importer falls back to. Fee schedules stay blank (blank means
    # "every office"); documents come from the file stage or the mapping as given.
    single_location_fields = location_ref_fields()
    only_location = ""
    filled: defaultdict[str, int] = defaultdict(int)
    # Eaglesoft X-rays, photos, SmartDocs and signatures come from a fixed, tested stage
    # that mirrors iCoreOS's own Eaglesoft ingest, never from an AI mapping.
    eaglesoft_files = (mapping.get("source_system", "").lower() == "eaglesoft"
                       and eaglesoft_file_stage.is_eaglesoft_files_source(source))
    with tempfile.TemporaryDirectory(prefix="pms2icore-") as directory:
        store = TableStore(source, headers, Path(directory))
        try:
            for entity in ENTITIES:
                target = entity["file"]
                fieldnames = [field["name"] for field in entity["fields"]]
                count = 0
                with (output / "data" / target).open("w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\r\n")
                    writer.writeheader()
                    spec = None if eaglesoft_files and target in eaglesoft_file_stage.OUTPUTS else specs.get(target)
                    if spec:
                        rows = mapped_rows(spec, store, value_maps, Path(directory), map_stats, as_of_for(mapping))
                        if target == "claims.csv":
                            rows = secondaries_after_primaries(rows)
                        for row in rows:
                            if target in {"documents.csv", "imaging_images.csv"}:
                                row = attach(row, target, roots, output, missing, count + 2)
                                if row is None:
                                    continue
                            if only_location:
                                for name in single_location_fields.get(target, ()):
                                    if not str(row.get(name) or "").strip():
                                        row[name] = only_location
                                        filled[f"{target}.{name}"] += 1
                            writer.writerow({name: row.get(name, "") for name in fieldnames})
                            count += 1
                counts[target] = count
                if target == "locations.csv":
                    only_location = single_location_id(output / "data" / target)
        finally:
            store.close()
    file_stage = None
    if eaglesoft_files:
        file_stage = eaglesoft_file_stage.build(source, output, files_root, *eaglesoft_file_stage.patient_context(output))
        counts.update(file_stage["rows"])
    manifest = {"spec_version": SPEC_VERSION, "package_id": output.name,
                "practice": {"name": mapping.get("practice_name", "Unknown practice")},
                "source": {"system": mapping.get("source_system", "other")},
                "extracted_at": mapping["extracted_at"],
                "ledger_mode": mapping.get("ledger_mode", "full_history"), "files": []}
    if mapping.get("cutover_date"):
        manifest["cutover_date"] = mapping["cutover_date"]
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    subprocess.run([sys.executable, str(SPEC_TOOLS / "make_manifest.py"), str(output)], capture_output=True, check=True)
    report = validate(output)
    review = code_map_issues(specs, value_maps, map_stats)
    return {**report, "counts": counts, "files_not_found": missing, "package": str(output),
            "review_required": review, "ready": report["valid"] and not review, "file_stage": file_stage,
            "single_location_filled": dict(sorted(filled.items()))}


def as_of_for(mapping: dict) -> str:
    """Midnight of the cutover day (else the extraction day), for past/future rules."""
    day = mapping.get("cutover_date") or str(mapping.get("extracted_at", ""))[:10]
    return f"{day}T00:00:00" if day else ""


def location_ref_fields() -> dict[str, list[str]]:
    """Per file, the office columns that a single-office practice may fill."""
    fields: dict[str, list[str]] = defaultdict(list)
    for entity in ENTITIES:
        if entity["file"] in {"fee_schedules.csv", "documents.csv"}:
            continue
        for field in entity["fields"]:
            if field["ref"] == "locations" or field["name"] == "location_source_ids":
                fields[entity["file"]].append(field["name"])
    return dict(fields)


def secondaries_after_primaries(rows):
    """iCoreOS numbers claims 1, 2, 3... in file order: put each secondary claim right after its primary."""
    rows = list(rows)
    primaries = {str(row.get("source_id") or "") for row in rows}
    follow: defaultdict[str, list] = defaultdict(list)
    ordered = []
    for row in rows:
        primary = str(row.get("primary_claim_source_id") or "")
        (follow[primary] if primary and primary in primaries else ordered).append(row)
    for row in ordered:
        yield row
        yield from follow.pop(str(row.get("source_id") or ""), [])
    for rest in follow.values():  # a secondary whose primary is itself a secondary
        yield from rest


def single_location_id(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as handle:
        ids = {row.get("source_id", "").strip() for row in csv.DictReader(handle)} - {""}
    return ids.pop() if len(ids) == 1 else ""


def code_map_issues(specs: dict, value_maps: dict, map_stats: dict) -> list[dict]:
    """Rows whose source code had no entry in its value map (counts only, no values).

    Such rows silently received the map's default (e.g. every write-off becoming a
    charge), so the package must not be treated as ready until the map is fixed.
    """
    targets: dict[str, set[str]] = defaultdict(set)
    for target, spec in specs.items():
        for source in spec.get("sources", []):
            for column, expression in source["columns"].items():
                found: list[dict] = []
                _find_maps(expression, found)
                for reference in found:
                    targets[reference["map"]].add(f"{target}.{column}")
    issues = []
    for name, stats in sorted(map_stats.items()):
        if stats["unmatched"]:
            issues.append({"category": "unmapped_codes", "map": name,
                           "columns": sorted(targets.get(name, [])), "rows": stats["unmatched"],
                           "distinct_codes": len(stats["distinct_unmatched"]),
                           "default_used": value_maps.get(name, {}).get("default", ""),
                           "message": f"{stats['unmatched']} rows had {len(stats['distinct_unmatched'])} source code(s) missing "
                                      f"from value map `{name}`; add them to mapping.json value_maps"})
    return issues


def _find_maps(expression, found: list[dict]) -> None:
    if isinstance(expression, dict):
        if expression.get("op") == "value_map":
            found.append(expression)
        for value in expression.values():
            _find_maps(value, found)
    elif isinstance(expression, list):
        for value in expression:
            _find_maps(value, found)


def importer_checks(output: Path) -> list[str]:
    """Rules the iCoreOS importer depends on that the bundled validate.py does not check.

    Messages name file, line and column only; never a cell value.
    """
    from spec import BY_NAME
    problems = []
    manifest_path = output / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text("utf-8"))
    except (OSError, ValueError):
        manifest = {}
    if not PACKAGE_ID.fullmatch(str(manifest.get("package_id", ""))):
        problems.append("manifest.json: package_id must be 3-81 lower-case letters, digits and hyphens, starting with a letter or digit")
    for key in ("cutover_date",):
        if manifest.get(key) and not _real_date(manifest[key]):
            problems.append(f"manifest.json: {key} is not a real calendar date")
    for name, entity in BY_NAME.items():
        path = output / "data" / entity["file"]
        if not path.is_file():
            continue
        types = {field["name"]: field["type"] for field in entity["fields"]}
        rows = 0
        with path.open(encoding="utf-8", newline="") as handle:
            for line, row in enumerate(csv.DictReader(handle), start=2):
                if not any((value or "").strip() for value in row.values()):
                    continue
                rows += 1
                for column, value in row.items():
                    if not value:
                        continue
                    where = f"{entity['file']}:{line}: `{column}`"
                    if "\x00" in value:
                        problems.append(f"{where} contains a NUL character, which the database rejects")
                    kind = types.get(column)
                    if kind == "date" and DATE_SHAPE.match(value) and not _real_date(value):
                        problems.append(f"{where} is not a real calendar date")
                    elif kind == "datetime" and DATETIME_SHAPE.match(value) and not _real_datetime(value):
                        problems.append(f"{where} is not a real date and time")
                    elif kind == "timezone" and not _real_timezone(value):
                        problems.append(f"{where} is not a timezone iCoreOS knows (use an IANA name such as America/Chicago)")
        if name == "locations" and rows == 0:
            problems.append("locations.csv: needs at least one office; the importer assigns every record to a location")
    return problems


PACKAGE_ID = re.compile(r"[a-z0-9][a-z0-9-]{2,80}")
DATE_SHAPE = re.compile(r"^\d{4}-\d\d-\d\d$")
DATETIME_SHAPE = re.compile(r"^\d{4}-\d\d-\d\dT")


def _real_date(value: str) -> bool:
    try:
        dt.date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _real_datetime(value: str) -> bool:
    try:
        dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _real_timezone(value: str) -> bool:
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(value)
        return True
    except Exception:
        return False


def validate(output: Path) -> dict:
    result = subprocess.run([sys.executable, str(SPEC_TOOLS / "validate.py"), str(output), "--max-errors", "100000"],
                            capture_output=True, text=True, check=False)
    lines = result.stdout.splitlines()
    summary = next((line for line in reversed(lines) if line.startswith(("VALID:", "INVALID:"))), "Validator did not return a summary")
    extra = importer_checks(output)
    errors = safe_validator_errors(lines + [f"ERROR {problem}" for problem in extra])
    if extra:
        summary = f"INVALID for the iCoreOS importer: {len(extra)} more error(s) beyond validate.py. {summary}"
    return {"valid": result.returncode == 0 and not extra, "summary": summary,
            "errors": errors,
            "warnings": sum(line.startswith("WARN ") for line in lines),
            "warning_groups": safe_validator_warnings(lines)}
