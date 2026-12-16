"""pms2icore command-line pipeline."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .engine import expression_columns, schema_for_target
from .llm import MapperClient, SYSTEM_MAP, identify_schema, map_target, value_map_schema
from .package import ENTITIES, convert, source_headers, validate
from .privacy import check_mode, safe_code_values
from .profile import write_profile

BACKEND = Path(__file__).resolve().parents[1]
CACHE = BACKEND / ".cache"


def load_env() -> None:
    env_file = BACKEND / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key in {"OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_INPUT_USD_PER_M", "OPENAI_OUTPUT_USD_PER_M"}:
            os.environ.setdefault(key, value.strip().strip('"').strip("'"))


def fingerprint(headers: dict[str, list[str]]) -> str:
    schema = [(table, sorted(columns)) for table, columns in sorted(headers.items())]
    return hashlib.sha256(json.dumps(schema, separators=(",", ":")).encode()).hexdigest()


def cache_path(headers: dict[str, list[str]]) -> Path:
    return CACHE / f"{fingerprint(headers)}.json"


def source_timestamp(source: Path) -> str:
    stamps = [path.stat().st_mtime for path in source.glob("*.csv")]
    return dt.datetime.fromtimestamp(max(stamps), dt.timezone.utc).isoformat(timespec="seconds")


def practice_name_from_source(source: Path) -> str:
    import csv
    for table in ("practice", "clinic", "office", "locations", "offices"):
        path = source / f"{table}.csv"
        if path.is_file():
            with path.open(encoding="utf-8-sig", newline="") as handle:
                first = next(csv.DictReader(handle), {})
            for column in ("practice_name", "name", "name_1", "clinic_name", "office_name"):
                if first.get(column, "").strip():
                    return first[column].strip()
    return ""


def hint(system: str) -> str:
    path = Path(__file__).with_name("hints") / f"{system.lower()}.md"
    return path.read_text() if path.is_file() else "No verified system-specific hints available. Use low confidence when unsure."


def entity_payload(entity: dict) -> dict:
    from spec import ENUMS
    return {"file": entity["file"], "about": entity["about"], "required_file": entity["required"],
            "fields": [{"name": field["name"], "type": field["type"], "required": field["required"],
                        "description": field["desc"], "ref": field["ref"],
                        "allowed_values": ENUMS[field["enum"]] if field["enum"] else []}
                       for field in entity["fields"]]}


def compact_prior(spec: dict) -> dict:
    """Keep expressions and joins needed for foreign keys, without prose or review text."""
    return {"target": spec["target"],
            "sources": [{"from": source["from"], "joins": source["joins"],
                         "columns": source["columns"]} for source in spec["sources"]]}


def identify(client: MapperClient, profile: dict, system_hint: str | None) -> dict:
    tables = [table["name"] for table in profile["tables"]]
    targets = [entity["file"][:-4] for entity in ENTITIES]
    schema = identify_schema(tables, targets)
    payload = {"tables": profile["tables"], "candidate_foreign_keys": profile["candidate_foreign_keys"],
               "available_targets": targets, "system_hint": system_hint or ""}
    def check(value: dict) -> None:
        from jsonschema import validate as json_validate
        json_validate(value, schema)
        if {item["table"] for item in value["tables"]} != set(tables):
            raise ValueError("Every source table must be classified")
    return client.ask("identify", "Identify the PMS and classify each source table as one or more iCoreOS entities or ignore. Use only the privacy-safe profiles.", payload, schema, check)


def dependency_waves() -> list[list[dict]]:
    names = {entity["file"][:-4] for entity in ENTITIES}
    dependencies = {}
    for entity in ENTITIES:
        name = entity["file"][:-4]
        dependencies[name] = {field["ref"] for field in entity["fields"] if field["ref"] in names and field["ref"] != name}
    pending = {entity["file"][:-4]: entity for entity in ENTITIES}
    done = set()
    waves = []
    while pending:
        ready = [entity for name, entity in pending.items() if dependencies[name] <= done]
        if not ready:
            ready = [next(iter(pending.values()))]
        waves.append(ready)
        done.update(entity["file"][:-4] for entity in ready)
        for entity in ready:
            del pending[entity["file"][:-4]]
    return waves


def find_value_map_expressions(expr, found: list[dict]) -> None:
    if isinstance(expr, dict):
        if expr.get("op") == "value_map":
            found.append(expr)
        for value in expr.values():
            find_value_map_expressions(value, found)
    elif isinstance(expr, list):
        for value in expr:
            find_value_map_expressions(value, found)


def safe_columns(profile: dict) -> set[str]:
    """Qualified columns whose values the profile already exposes as safe codes."""
    return {f"{table['name']}.{column['name']}" for table in profile["tables"] for column in table["columns"]
            if not column["pii"] and column["top_values"]}


def create_value_maps(client: MapperClient | None, mapping: dict, profile: dict, source: Path,
                      run_dir: Path | None = None) -> dict:
    """Create every missing value map from the exact codes it will receive.

    Each map's input is evaluated locally over the real rows (so `upper(trim(col))`,
    `concat(...)` and joined lookup labels yield the same keys the converter will look
    up). Codes are sent to OpenAI only when every column they come from is a safe code
    column; otherwise the map stays empty and conversion flags those rows for review.
    """
    from spec import ENUMS
    from .engine import TableStore, observed_inputs
    run_dir = run_dir or client.run_dir
    results = mapping["value_maps"]
    safe = safe_columns(profile)
    headers = source_headers(source)

    def save() -> None:
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")

    pending = []  # (entity, field, source spec, reference)
    for entity in ENTITIES:
        spec = mapping["files"].get(entity["file"])
        if not spec:
            continue
        for source_spec in spec["sources"]:
            for field in entity["fields"]:
                references: list[dict] = []
                find_value_map_expressions(source_spec["columns"].get(field["name"]), references)
                for reference in references:
                    if not reference["map"].isidentifier() or len(reference["map"]) > 60:
                        reference["map"] = "code_" + hashlib.sha256(
                            f"{entity['file']}.{field['name']}:{reference['map']}".encode()).hexdigest()[:16]
                    existing = results.get(reference["map"])
                    if existing is not None and not existing.get("values") and field["enum"]:
                        del results[reference["map"]]  # empty map from an earlier run: rebuild it
                        existing = None
                    if existing is None:
                        pending.append((entity, field, source_spec, reference))
    if not pending:
        return results
    save()

    observed: dict[int, list[str] | None] = {}
    with tempfile.TemporaryDirectory(prefix="pms2icore-codes-") as folder:
        store = TableStore(source, headers, Path(folder))
        try:
            by_source: dict[int, list] = {}
            for item in pending:
                by_source.setdefault(id(item[2]), []).append(item)
            for items in by_source.values():
                expressions = [(reference["args"] or [{"const": ""}])[0] for *_, reference in items]
                for item, values in zip(items, observed_inputs(items[0][2], expressions, store, results)):
                    observed[id(item[3])] = values
        finally:
            store.close()

    for entity, field, _source_spec, reference in pending:
        map_name = reference["map"]
        if map_name in results:
            continue
        target = f"{entity['file']}.{field['name']}"
        argument = (reference["args"] or [{"const": ""}])[0]
        columns = sorted(expression_columns(argument))
        values = observed.get(id(reference))
        allowed = ENUMS[field["enum"]] if field["enum"] else []
        sendable = (values is not None and len(values) <= 40 and set(columns) <= safe
                    and safe_code_values(values))
        if not allowed:
            results[map_name] = {"values": {}, "default": "", "confidence": 0.0,
                                 "reason": f"{target} has no allowed-value list, so a code map cannot be checked; "
                                           "replace this value_map with a direct column expression"}
        elif not values:
            results[map_name] = {"values": {}, "default": "", "confidence": 0.0 if values is None else 0.5,
                                 "reason": "No source codes reach this map" if values is not None else
                                           "Source has too many distinct values for a code map; review this expression"}
        elif not sendable or client is None:
            results[map_name] = {"values": {}, "default": "", "confidence": 0.0,
                                 "reason": f"Codes from {', '.join(columns) or 'this expression'} are withheld from OpenAI "
                                           "because they may identify a patient; add each code to `values` by hand"}
        else:
            payload = {"source_expression": argument, "source_columns": columns,
                       "observed_codes": values, "target_column": target, "allowed_values": allowed,
                       "source_hints": hint(mapping["source_system"]),
                       "default_rule": "default applies only to blank or missing source values; unknown non-blank codes are flagged for review"}
            schema = value_map_schema(values, allowed)
            def check(value: dict, schema: dict = schema) -> None:
                from jsonschema import validate as json_validate
                json_validate(value, schema)
            results[map_name] = client.ask(f"value-map-{map_name}",
                "Map each observed source code to exactly one allowed iCoreOS value, using the source hints and the meaning "
                "of the code. If a code's meaning is unclear, still choose the closest value and lower confidence below 0.8. "
                "The default is used only for blank source values. Never return patient data.",
                payload, schema, check)
        save()
    return results


def generate_mapping(source: Path, run_dir: Path, profile: dict, client: MapperClient,
                     system_hint: str | None = None, progress=None) -> dict:
    identification = identify(client, profile, system_hint)
    if progress:
        progress("Source tables identified")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "identification.json").write_text(json.dumps(identification, ensure_ascii=False, indent=2) + "\n")
    system = system_hint or identification["system"].lower().replace(" ", "")
    classified = {}
    for item in identification["tables"]:
        for name in item["entities"]:
            classified.setdefault(name, []).append(item["table"])
    headers = source_headers(source)
    profiles = {table["name"]: table for table in profile["tables"]}
    files = {}
    if system == "eaglesoft":
        # X-rays, photos, SmartDocs and signatures are built by the tested Eaglesoft file stage.
        from .eaglesoft_files import OUTPUTS
        for target in OUTPUTS:
            files[target] = {"target": target, "sources": [], "unmapped_required": [],
                             "notes": "Built by the Eaglesoft images and documents stage, not by AI"}
    from .templates import apply_template
    template_files, template_maps, _left = apply_template(system, headers, ENTITIES)
    for target, spec in template_files.items():
        files.setdefault(target, spec)
    if progress and template_files:
        progress(f"Checked {system} mapping covers {len(template_files)} target files")
    for wave in dependency_waves():
        with ThreadPoolExecutor(max_workers=4) as executor:
            jobs = {}
            for entity in wave:
                if entity["file"] in files:
                    continue
                name = entity["file"][:-4]
                candidates = [profiles[table] for table in classified.get(name, []) if table in profiles]
                prior = {target: compact_prior(spec) for target, spec in files.items() if target in
                         {field["ref"] + ".csv" for field in entity["fields"] if field["ref"]}}
                jobs[executor.submit(map_target, client, entity_payload(entity), candidates, hint(system), prior, headers)] = entity
            for future in as_completed(jobs):
                entity = jobs[future]
                files[entity["file"]] = future.result()
                if progress:
                    progress(f"Mapped {len(files)}/{len(ENTITIES)} target files")
    mapping = {"schema_fingerprint": fingerprint(headers), "source_system": system,
               "source_confidence": identification["confidence"], "practice_name": "",
               "extracted_at": source_timestamp(source),
               "ledger_mode": "full_history", "cutover_date": "", "files": files, "value_maps": template_maps,
               "identification": identification}
    if template_files:
        from .templates import load_template
        mapping["template_version"] = load_template(system)["template_version"]
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")
    create_value_maps(client, mapping, profile, source)
    if progress:
        progress("Code values mapped")
    write_review(mapping, profile, run_dir)
    return mapping


def write_review(mapping: dict, profile: dict, run_dir: Path) -> Path:
    lines = ["# Mapping review", "", "Generated mapping. Review low-confidence items before approval.", "",
             "| Target file | Target column | Source expression | Confidence | Reason |",
             "|---|---|---|---:|---|"]
    used = set()
    required_by_file = {entity["file"]: {field["name"] for field in entity["fields"] if field["required"]} for entity in ENTITIES}
    for target, spec in mapping.get("files", {}).items():
        for source in spec["sources"]:
            used.add(source["from"])
            used.update(join["table"] for join in source["joins"])
            reviews = {item["target_column"]: item for item in source["reviews"]}
            for column, expr in source["columns"].items():
                review = reviews.get(column, {})
                confidence = review.get("confidence", source["confidence"])
                references: list[dict] = []
                find_value_map_expressions(expr, references)
                for reference in references:
                    value_map = mapping.get("value_maps", {}).get(reference["map"], {})
                    confidence = min(confidence, value_map.get("confidence", confidence))
                flag = " **REVIEW**" if confidence < .8 else ""
                expression = json.dumps(expr, ensure_ascii=False, separators=(",", ":")) if expr else "unmapped"
                reason = review.get("reason", source["reason"])
                lines.append(f"| {target} | {column} | `{expression.replace('|', '&#124;')}` | {confidence:.2f}{flag} | {reason.replace('|', '/').replace(chr(10), ' ')} |")
        for item in spec["unmapped_required"]:
            lines.append(f"| {target} | {item['column']} | **UNMAPPED REQUIRED** | 0.00 **REVIEW** | {item['reason']} |")
        explicit = {item["column"] for item in spec["unmapped_required"]}
        for column in sorted(required_by_file.get(target, set()) - explicit):
            if not any(source["columns"].get(column) for source in spec["sources"]):
                lines.append(f"| {target} | {column} | **UNMAPPED REQUIRED** | 0.00 **REVIEW** | No expression supplied |")
    unused = sorted({table["name"] for table in profile["tables"]} - used)
    lines.extend(["", "## Unused source tables", "", *(f"- {table}" for table in unused or ["None"]), ""])
    flagged = {}
    unmapped = {}
    for line in lines:
        if not line.startswith("| ") or "**REVIEW**" not in line:
            continue
        target = line.split("|", 2)[1].strip()
        flagged[target] = flagged.get(target, 0) + 1
        if "**UNMAPPED REQUIRED**" in line:
            unmapped[target] = unmapped.get(target, 0) + 1
    summary = ["## Review priorities", "",
               f"{sum(flagged.values())} column mappings need review; {sum(unmapped.values())} required mappings are missing. "
               "Do not approve this mapping until these items and the validation report are resolved.", "",
               "| Target file | Needs review | Unmapped required |", "|---|---:|---:|"]
    summary.extend(f"| {target} | {flagged[target]} | {unmapped.get(target, 0)} |"
                   for target in sorted(flagged, key=lambda name: -flagged[name]))
    summary.extend(["", "## Full mapping", ""])
    lines = lines[:4] + summary + lines[4:]
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "MAPPING-REVIEW.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def load_mapping(path: Path, source: Path) -> dict:
    mapping = json.loads(path.read_text())
    if mapping.get("schema_fingerprint") != fingerprint(source_headers(source)):
        raise ValueError("Mapping source schema fingerprint does not match this export")
    return refresh_template(mapping, source_headers(source))


def refresh_template(mapping: dict, headers: dict[str, list[str]]) -> dict:
    """Bring a saved mapping up to the current checked template for its system.

    Mappings made before a template (or an older version of it) get the template's
    targets wherever the export supports them; other targets are left as they were.
    """
    from .templates import apply_template, load_template
    template = load_template(mapping.get("source_system", ""))
    if not template or mapping.get("template_version") == template["template_version"]:
        return mapping
    covered, maps, _left = apply_template(mapping["source_system"], headers, ENTITIES)
    mapping.setdefault("files", {}).update(covered)
    mapping.setdefault("value_maps", {}).update(maps)
    mapping["template_version"] = template["template_version"]
    return mapping


def run_conversion(source: Path, output: Path, mapping: dict, run_dir: Path, files_root: Path | None,
                   client: MapperClient | None = None) -> dict:
    if output.exists():
        raise ValueError("Output package already exists")
    last = None
    for attempt in range(4):
        with tempfile.TemporaryDirectory(prefix="pms2icore-attempt-") as folder:
            trial = Path(folder) / output.name
            last = convert(source, trial, mapping, files_root)
            if last["valid"]:
                shutil.copytree(trial, output)
                break
            if attempt == 3 or client is None:
                shutil.copytree(trial, output)
                break
        if attempt == 3 or client is None:
            break
        for target in sorted({error["file"] for error in last["errors"]}):
            entity = next((e for e in ENTITIES if e["file"] == target), None)
            if not entity or target not in mapping["files"]:
                continue
            current = mapping["files"][target]
            schema = schema_for_target([field["name"] for field in entity["fields"]])
            profile_path = run_dir / "profile.json"
            profile = json.loads(profile_path.read_text()) if profile_path.exists() else {"tables": []}
            used_tables = {s["from"] for s in current["sources"]}
            used_tables.update(j["table"] for s in current["sources"] for j in s["joins"])
            payload = {"target": entity_payload(entity), "mapping": current,
                       "sanitized_errors": [item for item in last["errors"] if item["file"] == target],
                       "source_profiles": [table for table in profile["tables"] if table["name"] in used_tables],
                       "prior_mappings": {name: compact_prior(spec) for name, spec in mapping["files"].items() if name in
                                          {field["ref"] + ".csv" for field in entity["fields"] if field["ref"]}},
                       "source_hints": hint(mapping["source_system"])}
            def check(value: dict) -> None:
                from .engine import validate_mapping
                if value["target"] != target:
                    raise ValueError("Wrong target")
                validate_mapping(value, [field["name"] for field in entity["fields"]], source_headers(source), mapping["value_maps"])
            mapping["files"][target] = client.ask(f"repair-{attempt}-{target[:-4]}",
                SYSTEM_MAP + " Correct only the listed validation errors. Keep all other expressions and source row coverage unchanged. Qualify every source column as table.column.",
                payload, schema, check)
            (run_dir / "mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")
    (run_dir / "validation.json").write_text(json.dumps(last, indent=2) + "\n")
    (run_dir / "mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")
    profile_path = run_dir / "profile.json"
    if profile_path.exists():
        write_review(mapping, json.loads(profile_path.read_text()), run_dir)
    return last


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pms2icore")
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("profile", "map", "convert", "run"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--source", required=True, type=Path)
        cmd.add_argument("--run-dir", type=Path, default=Path("run"))
        cmd.add_argument("--privacy", choices=("strict", "samples"), default="strict")
        cmd.add_argument("--i-have-a-baa", action="store_true")
        if name in {"convert", "run"}:
            cmd.add_argument("--out", required=True, type=Path)
            cmd.add_argument("--files", type=Path)
            cmd.add_argument("--mapping", type=Path)
            cmd.add_argument("--practice-name", type=str)
            cmd.add_argument("--cutover-date", type=str)
            cmd.add_argument("--extracted-at", type=str)
        if name == "run":
            cmd.add_argument("--repair", action="store_true", help="Allow LLM repair of an existing mapping")
        if name == "map":
            cmd.add_argument("--mapping", type=Path)
        if name in {"map", "run"}:
            cmd.add_argument("--system", type=str)
    check = sub.add_parser("validate")
    check.add_argument("package", type=Path)
    review = sub.add_parser("review")
    review.add_argument("--source", required=True, type=Path)
    review.add_argument("--mapping", required=True, type=Path)
    review.add_argument("--run-dir", type=Path, default=Path("run"))
    review.add_argument("--approve", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    load_env()
    if args.command == "validate":
        report = validate(args.package)
        print(report["summary"])
        return 0 if report["valid"] else 1
    source = args.source.resolve()
    if not source.is_dir():
        raise ValueError("--source must be a folder of CSV files")
    run_dir = args.run_dir.resolve()
    if args.command == "review":
        mapping = load_mapping(args.mapping, source)
        profile = write_profile(source, run_dir, "strict")
        path = write_review(mapping, profile, run_dir)
        if args.approve:
            CACHE.mkdir(parents=True, exist_ok=True)
            reusable = {**mapping, "practice_name": "", "cutover_date": "", "extracted_at": ""}
            cache_path(source_headers(source)).write_text(json.dumps(reusable, ensure_ascii=False, indent=2) + "\n")
            print("Mapping approved and cached for this source schema")
        print(path)
        return 0
    check_mode(args.privacy, args.i_have_a_baa)
    print("Privacy mode: strict (only metadata and safe code values may be sent)" if args.privacy == "strict" else
          "WARNING: samples mode may send real source values. You confirmed a signed BAA and zero data retention.")
    profile = write_profile(source, run_dir, args.privacy)
    if args.command == "profile":
        print(f"Profiled {len(profile['tables'])} tables; wrote {run_dir / 'profile.json'}")
        return 0
    client = None
    if getattr(args, "mapping", None):
        mapping = load_mapping(args.mapping, source)
        if args.command == "map":
            client = MapperClient(run_dir)
            create_value_maps(client, mapping, profile, source)
            (run_dir / "mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")
            write_review(mapping, profile, run_dir)
        elif args.command == "run" and args.repair:
            client = MapperClient(run_dir)
    elif cache_path(source_headers(source)).is_file():
        mapping = load_mapping(cache_path(source_headers(source)), source)
        print("Using approved cached mapping; 0 OpenAI calls")
    else:
        client = MapperClient(run_dir)
        mapping = generate_mapping(source, run_dir, profile, client, getattr(args, "system", None))
    if client is None:
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")
        write_review(mapping, profile, run_dir)
    if args.command == "map":
        print(f"Wrote {run_dir / 'mapping.json'} and MAPPING-REVIEW.md")
        return 0
    if args.practice_name:
        mapping["practice_name"] = args.practice_name
    if not mapping.get("practice_name"):
        mapping["practice_name"] = practice_name_from_source(source)
    if args.cutover_date:
        mapping["cutover_date"] = args.cutover_date
    if args.extracted_at:
        mapping["extracted_at"] = args.extracted_at
    if not mapping.get("extracted_at"):
        mapping["extracted_at"] = source_timestamp(source)
    if not mapping.get("practice_name"):
        raise ValueError("Practice name is missing; pass --practice-name or set it in mapping.json")
    if client is None:
        (run_dir / "usage.json").write_text(json.dumps({"calls": 0, "input_tokens": 0, "output_tokens": 0, "estimated_usd": 0}) + "\n")
    result = run_conversion(source, args.out.resolve(), mapping, run_dir, getattr(args, "files", None), client)
    print(result["summary"])
    for name, count in result["counts"].items():
        print(f"{name}: {count}")
    print(f"Files not found: {len(result['files_not_found'])}")
    for column, count in result.get("single_location_filled", {}).items():
        print(f"Filled blank office with the practice's only location: {column} ({count} rows)")
    if result.get("file_stage"):
        print("Eaglesoft images and documents:")
        for name, count in result["file_stage"]["counts"].items():
            print(f"  {name.replace('_', ' ')}: {count}")
        for problem, count in result["file_stage"]["unreadable"].items():
            print(f"  NOT MIGRATED ({count} files): {problem}")
    for issue in result.get("review_required", []):
        print(f"NEEDS REVIEW: {', '.join(issue['columns']) or issue['map']}: {issue['message']}")
    print(f"Low-confidence or unmapped items: {run_dir / 'MAPPING-REVIEW.md'}")
    usage = json.loads((run_dir / "usage.json").read_text())
    cost = f"estimated ${usage['estimated_usd']}" if usage.get("estimated_usd") is not None else "cost unknown for this model"
    print(f"OpenAI: {usage['calls']} calls, {usage['input_tokens']} input tokens, {usage['output_tokens']} output tokens, {cost}")
    if result["valid"] and result.get("review_required"):
        print("Package format is valid, but source codes above fell back to defaults; fix the value maps before import.")
    return 0 if result.get("ready", result["valid"]) else 1


def entry() -> int:
    try:
        return main()
    except Exception as exc:
        message = str(exc)
        safe = ("Unknown operation", "Unknown source column", "Unsafe regular expression", "Invalid regular expression",
                "Mapping source schema fingerprint", "Output package folder already exists", "Output package already exists",
                "Output folder name must be", "Practice name is missing",
                "OPENAI_API_KEY is missing", "OpenAI request failed (HTTP ", "Structured output failed validation",
                "--source must be", "--privacy samples requires")
        print(f"pms2icore: {message if message.startswith(safe) else type(exc).__name__ + ' (details withheld to protect source data)'}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(entry())
