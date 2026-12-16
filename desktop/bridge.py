#!/usr/bin/env python3
"""Desktop IPC bridge for the streaming pms2icore backend. JSON in/out on stdio."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import shutil
import sys
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pms2icore import cli  # noqa: E402
from pms2icore.package import ENTITIES, source_headers  # noqa: E402
from pms2icore.profile import write_profile  # noqa: E402

csv.field_size_limit(50 * 1024 * 1024)
TABLE_EXTENSIONS = {".csv", ".tsv", ".txt"}
# Eaglesoft tables read by the images and documents stage (backend/pms2icore/eaglesoft_files.py).
FILE_STAGE_SOURCES = {"documents.csv": ["document", "document_group"], "imaging_exams.csv": ["images"],
                      "imaging_images.csv": ["images"]}
ASSET_FOLDERS = {"files", "files-decrypted", "images", "documents", "metafile", "dicom", "xray", "xrays"}
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024 * 1024


def progress(message: str) -> None:
    print("PROGRESS\t" + message, file=sys.stderr, flush=True)


def signature(path: Path) -> str:
    digest = hashlib.sha256(str(path.resolve()).encode())
    if path.is_file():
        stat = path.stat()
        digest.update(f"{stat.st_size}:{stat.st_mtime_ns}".encode())
    else:
        for item in sorted(path.rglob("*")):
            if item.is_file() and (item.suffix.lower() in TABLE_EXTENSIONS or item.parent.name.lower() in ASSET_FOLDERS):
                stat = item.stat()
                digest.update(f"{item.relative_to(path)}:{stat.st_size}:{stat.st_mtime_ns}".encode())
    return digest.hexdigest()[:20]


def choose_table_folder(names: list[PurePosixPath]) -> PurePosixPath:
    counts = Counter(name.parent for name in names if name.suffix.lower() in TABLE_EXTENSIONS)
    if not counts:
        raise ValueError("No CSV or TSV tables were found in this export")
    def score(item: tuple[PurePosixPath, int]) -> tuple[int, int, int]:
        folder, count = item
        parts = {part.lower() for part in folder.parts}
        return (int("db" in parts or "database" in parts) * 1000 -
                int("icoreos-package" in parts or "data" in parts) * 1000 + count,
                count, -len(folder.parts))
    return max(counts.items(), key=score)[0]


def encoding_for(open_file: Callable[[], object]) -> str:
    with open_file() as handle:
        sample = handle.read(65536)
    try:
        sample.decode("utf-8-sig")
        return "utf-8-sig"
    except UnicodeDecodeError:
        return "cp1252"


def stage_csv(open_file: Callable[[], object], target: Path, suffix: str) -> None:
    encoding = encoding_for(open_file)
    delimiter = "\t" if suffix.lower() == ".tsv" else ","
    if suffix.lower() == ".txt":
        with open_file() as raw, io.TextIOWrapper(raw, encoding=encoding, newline="") as sample_file:
            sample = sample_file.read(8192)
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",\t;|").delimiter
        except csv.Error:
            pass
    with open_file() as raw, io.TextIOWrapper(raw, encoding=encoding, newline="") as handle:
        reader = csv.reader(handle, delimiter=delimiter)
        with target.open("w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out, lineterminator="\r\n")
            for row in reader:
                writer.writerow(row)


def stage_export(path: Path, workspace: Path) -> tuple[Path, Path]:
    staged = workspace / "source"
    files = workspace / "files"
    if (workspace / "staged.json").is_file() and staged.is_dir():
        return staged, files
    if staged.exists():
        shutil.rmtree(staged)
    if files.exists():
        shutil.rmtree(files)
    staged.mkdir(parents=True)
    files.mkdir(parents=True)

    if path.is_file() and path.suffix.lower() != ".zip":
        if path.suffix.lower() not in TABLE_EXTENSIONS:
            raise ValueError("Choose a CSV, TSV, ZIP, or folder")
        with path.open("rb") as _:  # check readability before creating a table
            pass
        stage_csv(lambda: path.open("rb"), staged / f"{path.stem}.csv", path.suffix)
        selected = path.name
    elif path.is_file():
        with zipfile.ZipFile(path) as archive:
            members = []
            total = 0
            for info in archive.infolist():
                name = PurePosixPath(info.filename)
                if info.is_dir():
                    continue
                if name.is_absolute() or ".." in name.parts:
                    raise ValueError("ZIP contains an unsafe path")
                total += info.file_size
                if total > MAX_ARCHIVE_BYTES:
                    raise ValueError("ZIP expanded size exceeds the configured limit")
                members.append((name, info))
            folder = choose_table_folder([name for name, _ in members])
            tables = [(name, info) for name, info in members if name.parent == folder and name.suffix.lower() in TABLE_EXTENSIONS]
            for name, info in tables:
                stage_csv(lambda item=info: archive.open(item), staged / f"{name.stem}.csv", name.suffix)
            asset_root = folder.parent if folder.name.lower() == "db" else folder
            for name, info in members:
                if name.suffix.lower() in TABLE_EXTENSIONS or not name.is_relative_to(asset_root):
                    continue
                relative = name.relative_to(asset_root)
                if not relative.parts or relative.parts[0].lower() not in ASSET_FOLDERS:
                    continue
                destination = files.joinpath(*relative.parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as inp, destination.open("wb") as out:
                    shutil.copyfileobj(inp, out, 1024 * 1024)
            selected = str(folder)
    elif path.is_dir():
        all_tables = [item for item in path.rglob("*") if item.is_file() and item.suffix.lower() in TABLE_EXTENSIONS]
        folder = choose_table_folder([PurePosixPath(item.relative_to(path).as_posix()) for item in all_tables])
        table_dir = path.joinpath(*folder.parts)
        tables = [item for item in all_tables if item.parent == table_dir]
        for item in tables:
            stage_csv(lambda source=item: source.open("rb"), staged / f"{item.stem}.csv", item.suffix)
        asset_root = table_dir.parent if table_dir.name.lower() == "db" else table_dir
        for directory in ASSET_FOLDERS:
            candidate = next((item for item in asset_root.iterdir() if item.is_dir() and item.name.lower() == directory), None)
            if candidate:
                shutil.copytree(candidate, files / candidate.name, dirs_exist_ok=True)
        selected = str(folder)
    else:
        raise ValueError("Source path does not exist")
    if not list(staged.glob("*.csv")):
        raise ValueError("No source tables were staged")
    (workspace / "staged.json").write_text(json.dumps({"selected_folder": selected}) + "\n")
    return staged, files


def context(payload: dict) -> tuple[Path, Path, Path, Path, dict]:
    path = Path(payload["sourcePath"]).expanduser().resolve()
    if not path.exists():
        raise ValueError("Source path does not exist")
    workspace = Path(payload["workspaceRoot"]) / signature(path)
    workspace.mkdir(parents=True, exist_ok=True)
    source, files = stage_export(path, workspace)
    run_dir = workspace / "run"
    profile_path = run_dir / "profile.json"
    profile = json.loads(profile_path.read_text()) if profile_path.is_file() else write_profile(source, run_dir, "strict")
    return source, files, run_dir, workspace, profile


def target_spec() -> list[dict]:
    return [{"name": entity["file"][:-4], "file": entity["file"], "about": entity["about"],
             "required": entity["required"],
             "fields": [{"name": field["name"], "type": field["type"], "required": field["required"]}
                        for field in entity["fields"]]} for entity in ENTITIES]


def inspect(payload: dict) -> dict:
    progress("Reading source tables locally")
    source, _, run_dir, workspace, profile = context(payload)
    return {"workspace": str(workspace), "sourceFolder": str(source), "runDir": str(run_dir),
            "tables": [{"name": table["name"], "rows": table["rows"],
                        "columns": [column["name"] for column in table["columns"]]}
                       for table in profile["tables"]], "spec": target_spec()}


def mapping_summary(mapping: dict, spec: dict) -> dict:
    target = spec["target"]
    entity = next(entity for entity in ENTITIES if entity["file"] == target)
    rows = []
    for source in spec["sources"]:
        reviews = {item["target_column"]: item for item in source["reviews"]}
        for field in entity["fields"]:
            expression = source["columns"].get(field["name"])
            if expression is None and not field["required"]:
                continue
            review = reviews.get(field["name"], {})
            confidence = review.get("confidence", source["confidence"])
            rows.append({"column": field["name"], "required": field["required"],
                         "source": source["name"], "expression": expression,
                         "confidence": confidence, "reason": review.get("reason", source["reason"])})
    return {"target": target, "sources": [source["from"] for source in spec["sources"]],
            "rows": rows, "unmappedRequired": spec["unmapped_required"],
            "lowConfidence": sum(row["confidence"] < .8 for row in rows)}


def map_source(payload: dict) -> dict:
    cli.load_env()
    source, _, run_dir, _, profile = context(payload)
    headers = source_headers(source)
    mapping_file = run_dir / "mapping.json"
    origin = "ai"
    if mapping_file.is_file():
        mapping = cli.load_mapping(mapping_file, source)
        if len(mapping.get("files", {})) == len(ENTITIES):
            progress("Using this export's saved mapping")
            origin = "saved"
        else:
            mapping_file.unlink()
            mapping = None
    else:
        mapping = None
    if mapping is None:
        approved = cli.cache_path(headers)
        if approved.is_file():
            mapping = cli.load_mapping(approved, source)
            mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")
            progress("Using approved mapping cache; no API calls")
            origin = "approved"
        else:
            progress("Identifying PMS tables with OpenAI")
            client = cli.MapperClient(run_dir)
            mapping = cli.generate_mapping(source, run_dir, profile, client, payload.get("pms"), progress)
    references = []
    for spec in mapping["files"].values():
        for item in spec["sources"]:
            cli.find_value_map_expressions(item["columns"], references)
    if any(reference["map"] not in mapping.get("value_maps", {}) for reference in references):
        client = cli.MapperClient(run_dir)
        cli.create_value_maps(client, mapping, profile, source)
        mapping_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")
    cli.write_review(mapping, profile, run_dir)
    summaries = [mapping_summary(mapping, mapping["files"][entity["file"]]) for entity in ENTITIES]
    return {"mappingPath": str(mapping_file), "reviewPath": str(run_dir / "MAPPING-REVIEW.md"),
            "sourceSystem": mapping["source_system"], "files": summaries,
            "lowConfidence": sum(item["lowConfidence"] for item in summaries),
            "unmappedRequired": sum(len(item["unmappedRequired"]) for item in summaries),
            "origin": origin}


def build(payload: dict) -> dict:
    cli.load_env()
    source, files, run_dir, _, profile = context(payload)
    mapping = cli.load_mapping(Path(payload["mappingPath"]), source)
    package_id = payload.get("packageId", "").strip()
    if not package_id:
        raise ValueError("Enter a package ID")
    output = Path(payload["outputPath"]).expanduser().resolve() / package_id
    mapping["practice_name"] = payload.get("practiceName", "").strip() or cli.practice_name_from_source(source)
    mapping["cutover_date"] = payload.get("cutoverDate", "").strip()
    mapping["ledger_mode"] = payload.get("ledgerMode", "full_history")
    if not mapping.get("extracted_at"):
        mapping["extracted_at"] = cli.source_timestamp(source)
    progress("Converting CSVs locally and validating package")
    report = cli.run_conversion(source, output, mapping, run_dir, files if files.is_dir() else None)
    source_tables = {table["name"]: table["rows"] for table in profile["tables"]}
    specs = mapping["files"]
    counts = []
    used = set()
    for entity in ENTITIES:
        target = entity["file"]
        source_names = [item["from"] for item in specs.get(target, {}).get("sources", [])]
        if report.get("file_stage") and target in FILE_STAGE_SOURCES:
            source_names = [name for name in FILE_STAGE_SOURCES[target] if name in source_tables]
        used.update(source_names)
        counts.append({"name": target, "sourceTables": source_names,
                       "sourceRows": sum(source_tables.get(name, 0) for name in source_names),
                       "outputRows": report["counts"].get(target, 0)})
    return {"valid": report["valid"], "ready": report.get("ready", report["valid"]),
            "reviewRequired": report.get("review_required", []), "summary": report["summary"], "counts": counts,
            "errors": report["errors"], "warnings": report["warnings"],
            "warningGroups": report["warning_groups"],
            "filesNotFound": report["files_not_found"], "packagePath": str(output),
            "reviewPath": str(run_dir / "MAPPING-REVIEW.md"),
            "sourceTables": len(profile["tables"]), "mappedTables": sum(bool(spec["sources"]) for spec in specs.values()),
            "unmappedSourceTables": sorted(set(source_tables) - used),
            "fileStage": report.get("file_stage")}


def main() -> None:
    payload = json.load(sys.stdin)
    action = payload.get("action")
    try:
        result = {"inspect": inspect, "map": map_source, "build": build}[action](payload)
        print(json.dumps({"ok": True, "result": result}, ensure_ascii=False))
    except Exception as exc:
        message = str(exc)
        safe = ("Source path does not exist", "No CSV or TSV", "ZIP contains an unsafe path",
                "ZIP expanded size", "Choose a CSV", "No source tables", "OPENAI_API_KEY is missing",
                "Enter a package ID", "Output package already exists", "Output package folder already exists",
                "Output folder name must be")
        if not message.startswith(safe):
            message = f"{type(exc).__name__}: mapping or conversion failed; see local run files"
        print(json.dumps({"ok": False, "error": message}))


if __name__ == "__main__":
    main()
