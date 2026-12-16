#!/usr/bin/env python3
"""Local CSV export inspector and iCoreOS package builder. JSON in/out on stdio."""
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import re
import subprocess
import sys
import zipfile
from decimal import Decimal, InvalidOperation

SPEC_TOOLS = pathlib.Path(__file__).resolve().parents[1] / "icore_format/icoreos-data-schema/tools"
sys.path.insert(0, str(SPEC_TOOLS))
from spec import ENTITIES, SPEC_VERSION  # noqa: E402

csv.field_size_limit(50 * 1024 * 1024)
MAX_FILE = 512 * 1024 * 1024
MAX_TOTAL = 2 * 1024 * 1024 * 1024


def source_files(path):
    path = pathlib.Path(path).expanduser().resolve()
    if not path.exists():
        raise ValueError("Source path does not exist")
    if path.is_dir():
        for item in sorted(path.rglob("*")):
            if item.is_file() and item.suffix.lower() in (".csv", ".tsv", ".txt"):
                if item.stat().st_size > MAX_FILE:
                    raise ValueError(f"Source file is too large: {item.name}")
                yield item.relative_to(path).as_posix(), item.read_bytes()
    elif path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            total = 0
            for info in archive.infolist():
                name = pathlib.PurePosixPath(info.filename)
                if info.is_dir() or name.suffix.lower() not in (".csv", ".tsv", ".txt"):
                    continue
                if name.is_absolute() or ".." in name.parts:
                    raise ValueError("ZIP contains an unsafe path")
                total += info.file_size
                if info.file_size > MAX_FILE or total > MAX_TOTAL:
                    raise ValueError("ZIP CSV content exceeds the size limit")
                yield info.filename, archive.read(info)
    elif path.suffix.lower() in (".csv", ".tsv", ".txt"):
        if path.stat().st_size > MAX_FILE:
            raise ValueError("Source file is too large")
        yield path.name, path.read_bytes()
    else:
        raise ValueError("Choose a CSV, TSV, ZIP of CSVs, or folder of CSVs")


def parse_csv(name, raw):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp1252")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Cannot decode {name}: {exc}") from exc
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = "\t" if name.lower().endswith(".tsv") else ","
    rows = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header = next(rows, None)
    if not header:
        raise ValueError(f"{name} is empty")
    header = [cell.strip() for cell in header]
    if len(set(header)) != len(header) or not all(header):
        raise ValueError(f"{name} has blank or repeated column names")
    data = []
    for number, row in enumerate(rows, 2):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != len(header):
            raise ValueError(f"{name}, row {number}: expected {len(header)} columns, found {len(row)}")
        data.append(dict(zip(header, row)))
    return header, data, delimiter


def load_source(path):
    tables = {}
    for name, raw in source_files(path):
        if name in tables:
            raise ValueError(f"Repeated source table: {name}")
        header, rows, delimiter = parse_csv(name, raw)
        tables[name] = {"columns": header, "rows": rows, "delimiter": delimiter}
    if not tables:
        raise ValueError("No CSV or TSV files found in the selected source")
    return tables


def public_spec():
    return [{"name": entity["file"][:-4], "file": entity["file"],
             "required": entity["required"], "about": entity["about"],
             "fields": [{"name": field["name"], "required": field["required"],
                         "type": field["type"], "description": field["desc"]}
                        for field in entity["fields"]]} for entity in ENTITIES]


def inspect(payload):
    tables = load_source(payload["path"])
    return {"tables": [{"name": name, "columns": table["columns"],
                        "rows": len(table["rows"]), "delimiter": table["delimiter"]}
                       for name, table in tables.items()], "spec": public_spec(),
            "specVersion": SPEC_VERSION}


def normalize(value, field_type):
    value = str(value).strip()
    if not value or value.upper() in ("NULL", "N/A", "NA", "NONE", "NIL"):
        return ""
    if field_type == "phone":
        digits = re.sub(r"\D", "", value)
        return digits[1:] if len(digits) == 11 and digits.startswith("1") else digits
    if field_type == "bool":
        return {"yes": "true", "y": "true", "1": "true", "no": "false",
                "n": "false", "0": "false"}.get(value.lower(), value.lower())
    if field_type in ("money", "percent"):
        cleaned = value.replace("$", "").replace(",", "")
        if field_type == "percent":
            cleaned = cleaned.rstrip("%")
        try:
            number = Decimal(cleaned)
            return format(number, "f")
        except InvalidOperation:
            return value
    if field_type in ("date", "datetime"):
        if field_type == "datetime":
            try:
                return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat(timespec="seconds")
            except ValueError:
                pass
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%m-%d-%Y"):
            try:
                date = dt.datetime.strptime(value, fmt)
                return date.date().isoformat() if field_type == "date" else date.isoformat(timespec="seconds")
            except ValueError:
                pass
    if field_type == "enum":
        return value.lower().replace(" ", "_").replace("-", "_")
    if field_type in ("enum_list", "tooth_list"):
        return "|".join(part.strip().lower() if field_type == "enum_list" else part.strip()
                        for part in value.split("|"))
    return value


def safe_package_id(value):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value) or not 3 <= len(value) <= 81:
        raise ValueError("Package ID must be 3–81 lower-case letters, digits, and hyphens")
    return value


def copy_referenced_attachments(source_path, package_root):
    """Copy only files named by mapped document/image rows when available."""
    references = set()
    for name in ("documents.csv", "imaging_images.csv"):
        path = package_root / "data" / name
        if not path.exists():
            continue
        with path.open(encoding="utf-8", newline="") as handle:
            references.update(row.get("file_path", "") for row in csv.DictReader(handle))
    source_path = pathlib.Path(source_path).resolve()
    count = total = 0
    archive = zipfile.ZipFile(source_path) if source_path.is_file() and source_path.suffix.lower() == ".zip" else None
    try:
        for reference in sorted(references):
            if not reference:
                continue
            relative = pathlib.PurePosixPath(reference)
            if relative.is_absolute() or ".." in relative.parts or not relative.parts or relative.parts[0] != "files":
                continue  # The iCoreOS validator reports unsafe paths.
            target = package_root / pathlib.Path(*relative.parts)
            content = None
            if archive:
                candidates = [info for info in archive.infolist() if not info.is_dir() and
                              (info.filename == reference or info.filename.endswith("/" + reference))]
                if len(candidates) == 1 and candidates[0].file_size <= MAX_FILE:
                    content = archive.read(candidates[0])
            elif source_path.is_dir():
                candidate = (source_path / pathlib.Path(*relative.parts)).resolve()
                if (candidate == source_path or source_path in candidate.parents) and candidate.is_file() and candidate.stat().st_size <= MAX_FILE:
                    content = candidate.read_bytes()
            if content is not None:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
                count += 1
                total += len(content)
    finally:
        if archive:
            archive.close()
    return count, total


def build(payload):
    tables = load_source(payload["sourcePath"])
    mapping = payload.get("mapping", {})
    pms = payload.get("pms")
    if pms not in ("dentrix", "eaglesoft"):
        raise ValueError("Select Dentrix or Eaglesoft")
    practice = str(payload.get("practiceName", "")).strip()
    if not practice:
        raise ValueError("Practice name is required")
    package_id = safe_package_id(str(payload.get("packageId", "")))
    output_parent = pathlib.Path(payload["outputPath"]).expanduser().resolve()
    if not output_parent.is_dir():
        raise ValueError("Choose an existing output folder")
    root = output_parent / package_id
    if root.exists():
        raise ValueError("A package with this ID already exists in the output folder")
    cutover = str(payload.get("cutoverDate", "")).strip()
    if cutover:
        try:
            dt.date.fromisoformat(cutover)
        except ValueError as exc:
            raise ValueError("Cutover date must be YYYY-MM-DD") from exc
    ledger_mode = payload.get("ledgerMode", "full_history")
    if ledger_mode not in ("full_history", "balance_forward"):
        raise ValueError("Invalid ledger mode")
    if not mapping.get("patients", {}).get("sourceTable"):
        raise ValueError("Map a patient source table before building")

    for entity in ENTITIES:
        name = entity["file"][:-4]
        config = mapping.get(name, {})
        source_name = config.get("sourceTable")
        if not source_name:
            continue
        if source_name not in tables:
            raise ValueError(f"Mapped source table no longer exists: {source_name}")
        source_columns = set(tables[source_name]["columns"])
        valid_targets = {field["name"] for field in entity["fields"]}
        for target, source in config.get("fields", {}).items():
            if target not in valid_targets or (source and source not in source_columns):
                raise ValueError(f"Invalid mapping for {name}.{target}: {source!r}")
        for target in config.get("constants", {}):
            if target not in valid_targets:
                raise ValueError(f"Invalid constant for {name}.{target}")

    root.mkdir()
    data_dir = root / "data"
    data_dir.mkdir()
    counts = []
    for entity in ENTITIES:
        name = entity["file"][:-4]
        config = mapping.get(name, {})
        source_name = config.get("sourceTable")
        if not source_name and not entity["required"]:
            continue
        source_rows = tables[source_name]["rows"] if source_name else []
        field_map = config.get("fields", {})
        constants = config.get("constants", {})
        fields = entity["fields"]
        with (data_dir / entity["file"]).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=[field["name"] for field in fields], lineterminator="\r\n")
            writer.writeheader()
            for source_row in source_rows:
                row = {}
                for field in fields:
                    target = field["name"]
                    source = field_map.get(target)
                    raw = source_row.get(source, "") if source else constants.get(target, "")
                    row[target] = normalize(raw, field["type"])
                writer.writerow(row)
        counts.append({"name": name, "sourceRows": len(source_rows), "outputRows": len(source_rows)})

    attachment_count, attachment_bytes = copy_referenced_attachments(payload["sourcePath"], root)
    manifest = {"spec_version": SPEC_VERSION, "package_id": package_id,
                "practice": {"name": practice}, "source": {"system": pms},
                "extracted_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                "ledger_mode": ledger_mode, "files": [],
                "attachments": {"file_count": attachment_count, "total_bytes": attachment_bytes}}
    if cutover:
        manifest["cutover_date"] = cutover
    for entity in ENTITIES:
        file = data_dir / entity["file"]
        if file.exists():
            rows = next((count["outputRows"] for count in counts if count["name"] == entity["file"][:-4]), 0)
            manifest["files"].append({"name": entity["file"], "rows": rows,
                                      "sha256": hashlib.sha256(file.read_bytes()).hexdigest()})
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    result = subprocess.run([sys.executable, str(SPEC_TOOLS / "validate.py"), str(root), "--max-errors", "200"],
                            capture_output=True, text=True, check=False)
    lines = result.stdout.splitlines()
    errors = [line for line in lines if line.startswith("ERROR ")]
    warnings = [line for line in lines if line.startswith("WARN ")]
    ledger_sum = Decimal("0")
    source_ledger_sum = Decimal("0")
    ledger_mapping = mapping.get("ledger_transactions", {})
    ledger_source = tables.get(ledger_mapping.get("sourceTable"))
    if ledger_source:
        amount_column = ledger_mapping.get("fields", {}).get("amount")
        amount_constant = ledger_mapping.get("constants", {}).get("amount", "")
        for source_row in ledger_source["rows"]:
            raw = source_row.get(amount_column, "") if amount_column else amount_constant
            try:
                source_ledger_sum += Decimal(normalize(raw, "money"))
            except InvalidOperation:
                pass
    ledger_csv = data_dir / "ledger_transactions.csv"
    with ledger_csv.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                ledger_sum += Decimal(row["amount"])
            except (InvalidOperation, KeyError):
                pass
    zip_path = None
    if result.returncode == 0:
        destination = output_parent / f"{package_id}.zip"
        if destination.exists():
            raise ValueError("A ZIP with this package ID already exists in the output folder")
        with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for file in root.rglob("*"):
                if file.is_file():
                    archive.write(file, file.relative_to(output_parent).as_posix())
        zip_path = str(destination)
    return {"packagePath": str(root), "valid": result.returncode == 0,
            "zipPath": zip_path,
            "summary": lines[-1] if lines else result.stderr.strip(),
            "errors": errors, "warnings": warnings, "counts": counts,
            "ledgerTotal": format(ledger_sum, ".2f"),
            "sourceLedgerTotal": format(source_ledger_sum, ".2f"),
            "ledgerDifference": format(ledger_sum - source_ledger_sum, ".2f"),
            "sourceTables": len(tables), "mappedTables": sum(bool(mapping.get(e["file"][:-4], {}).get("sourceTable")) for e in ENTITIES),
            "unmappedSourceTables": sorted(set(tables) - {config.get("sourceTable") for config in mapping.values() if config.get("sourceTable")})}


def main():
    try:
        request = json.load(sys.stdin)
        action = request.get("action")
        if action == "inspect":
            result = inspect(request)
        elif action == "build":
            result = build(request)
        else:
            raise ValueError("Unknown action")
        print(json.dumps({"ok": True, "result": result}))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))


if __name__ == "__main__":
    main()
