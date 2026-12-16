#!/usr/bin/env python3
"""Check an iCoreOS import package before it is sent.

    python3 tools/validate.py path/to/package [--max-errors 50]

Exit code 0 = package is valid (warnings may still be printed), 1 = errors.
Needs only the Python 3.8+ standard library.
"""
import argparse
import csv
import hashlib
import json
import pathlib
import re
import sys
from collections import defaultdict
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from build import pattern_for  # noqa: E402
from spec import BY_NAME, ENTITIES, ENUMS, LIST_REFS, SPEC_VERSION  # noqa: E402

csv.field_size_limit(50 * 1024 * 1024)


class Report:
    def __init__(self, max_errors):
        self.errors, self.warnings, self.max = [], [], max_errors

    def err(self, where, msg):
        self.errors.append(f"ERROR {where}: {msg}")

    def warn(self, where, msg):
        self.warnings.append(f"WARN  {where}: {msg}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path, rep):
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        rep.warn(path.name, "has a UTF-8 BOM; remove it")
        raw = raw[3:]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        rep.err(path.name, f"not UTF-8 ({e})")
        return None, []
    reader = csv.reader(text.splitlines(keepends=True))
    rows = list(reader)
    if not rows:
        rep.err(path.name, "empty file (header row required)")
        return None, []
    return rows[0], rows[1:]


def check_value(f, v, where, rep):
    if v == "":
        if f["required"]:
            rep.err(where, f"`{f['name']}` is required")
        return
    if v != v.strip():
        rep.err(where, f"`{f['name']}` has leading/trailing spaces")
    if f["type"] == "enum":
        if v not in ENUMS[f["enum"]]:
            rep.err(where, f"`{f['name']}`={v!r} not one of {ENUMS[f['enum']]}")
        return
    pat = pattern_for(f)
    if pat and not re.match(pat, v):
        rep.err(where, f"`{f['name']}`={v[:60]!r} is not a valid {f['type']}")
    limit = f["max"] or (200 if f["type"] in ("id", "ref") else None)
    if limit and len(v) > limit:
        rep.err(where, f"`{f['name']}` longer than {limit} characters")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("package")
    ap.add_argument("--max-errors", type=int, default=50)
    a = ap.parse_args()
    root = pathlib.Path(a.package).resolve()
    rep = Report(a.max_errors)

    # ---- manifest
    manifest = {}
    mpath = root / "manifest.json"
    if not mpath.exists():
        rep.err("manifest.json", "missing")
    else:
        try:
            manifest = json.loads(mpath.read_text("utf-8"))
        except ValueError as e:
            rep.err("manifest.json", f"invalid JSON: {e}")
        for k in ("spec_version", "package_id", "practice", "source", "extracted_at", "files"):
            if k not in manifest:
                rep.err("manifest.json", f"missing `{k}`")
        if manifest.get("spec_version") not in (None, SPEC_VERSION):
            rep.err("manifest.json", f"spec_version {manifest.get('spec_version')} != {SPEC_VERSION}")
        try:  # full JSON Schema check when the library is available
            import jsonschema
            schema_path = pathlib.Path(__file__).resolve().parent.parent / "schemas" / "manifest.schema.json"
            schema = json.loads(schema_path.read_text())
            for e in jsonschema.Draft202012Validator(schema).iter_errors(manifest):
                rep.err("manifest.json", f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}")
        except ImportError:
            pass
    listed = {f.get("name"): f for f in manifest.get("files", []) if isinstance(f, dict)}

    # ---- data files
    data = root / "data"
    known = {e["file"] for e in ENTITIES}
    if data.exists():
        for p in sorted(data.iterdir()):
            if p.name not in known:
                rep.err(f"data/{p.name}", "unknown file (not part of the spec)")
    tables = {}  # entity -> list of dict rows
    for e in ENTITIES:
        path = data / e["file"]
        name = e["file"][:-4]
        if not path.exists():
            if e["required"]:
                rep.err(f"data/{e['file']}", "required file missing")
            if e["file"] in listed:
                rep.err("manifest.json", f"lists {e['file']} but the file is missing")
            continue
        header, rows = read_csv(path, rep)
        if header is None:
            continue
        cols = [f["name"] for f in e["fields"]]
        missing = [c for c in cols if c not in header]
        extra = [c for c in header if c not in cols]
        dupes = {c for c in header if header.count(c) > 1}
        if missing:
            rep.err(e["file"], f"header missing columns {missing}")
        if extra:
            rep.err(e["file"], f"header has unknown columns {extra}")
        if dupes:
            rep.err(e["file"], f"duplicate header columns {sorted(dupes)}")
        fields = {f["name"]: f for f in e["fields"]}
        out = []
        for i, r in enumerate(rows, start=2):
            if not any(c.strip() for c in r):
                continue
            where = f"{e['file']}:{i}"
            if len(r) != len(header):
                rep.err(where, f"{len(r)} cells but header has {len(header)}")
                continue
            row = dict(zip(header, r))
            for c, f in fields.items():
                if c in row:
                    check_value(f, row[c], where, rep)
            row["_line"] = i
            out.append(row)
        tables[name] = out
        if e["file"] in listed:
            m = listed[e["file"]]
            if m.get("rows") != len(out):
                rep.err("manifest.json", f"{e['file']} rows={m.get('rows')} but file has {len(out)}")
            if m.get("sha256") and m["sha256"] != sha256(path):
                rep.err("manifest.json", f"{e['file']} sha256 does not match the file")
        else:
            rep.err("manifest.json", f"does not list data/{e['file']}")

    # ---- uniqueness
    ids = {}
    for name, rows in tables.items():
        e = BY_NAME[name]
        for f in e["fields"]:
            if f["type"] == "id" or f["unique"]:
                seen = {}
                for r in rows:
                    v = r.get(f["name"], "")
                    if v and v in seen:
                        rep.err(f"{e['file']}:{r['_line']}", f"`{f['name']}`={v!r} duplicates line {seen[v]}")
                    seen.setdefault(v, r["_line"])
                if f["type"] == "id":
                    ids[name] = seen

    # ---- composite primary keys (files with no source_id)
    for name, rows in tables.items():
        e = BY_NAME[name]
        if "key" not in e:
            continue
        seen = {}
        for r in rows:
            k = tuple(r.get(c, "") for c in e["key"])
            if k in seen:
                rep.err(f"{e['file']}:{r['_line']}", f"same ({', '.join(e['key'])}) as line {seen[k]}")
            seen.setdefault(k, r["_line"])

    # ---- references
    for name, rows in tables.items():
        e = BY_NAME[name]
        for f in e["fields"]:
            if not f["ref"]:
                continue
            target = ids.get(f["ref"])
            for r in rows:
                v = r.get(f["name"], "")
                if not v:
                    continue
                if target is None:
                    rep.err(f"{e['file']}:{r['_line']}", f"`{f['name']}` set but data/{f['ref']}.csv is absent")
                    break
                if v not in target:
                    rep.err(f"{e['file']}:{r['_line']}", f"`{f['name']}`={v!r} not found in {f['ref']}.csv")
        # `|`-separated reference lists
        for col, ref in LIST_REFS.items():
            if col in {f["name"] for f in e["fields"]}:
                for r in rows:
                    for v in filter(None, r.get(col, "").split("|")):
                        if v not in ids.get(ref, {}):
                            rep.err(f"{e['file']}:{r['_line']}", f"`{col}` value {v!r} not found in {ref}.csv")

    # ---- cross-field rules
    def by_id(name):
        return {r["source_id"]: r for r in tables.get(name, [])}

    for r in tables.get("appointments", []):
        if r["start_at"] and r["end_at"] and r["end_at"][:19] <= r["start_at"][:19]:
            rep.err(f"appointments.csv:{r['_line']}", "end_at is not after start_at")
        if not r["patient_source_id"] and not r["block_label"]:
            rep.warn(f"appointments.csv:{r['_line']}", "no patient and no block_label")
    for r in tables.get("procedures", []):
        if r["status"] == "completed" and r.get("provenance", "") in ("", "performed_here"):
            if not r["service_date"]:
                rep.err(f"procedures.csv:{r['_line']}", "completed procedure needs service_date")
            if not r["provider_source_id"]:
                rep.err(f"procedures.csv:{r['_line']}", "completed procedure needs provider_source_id")
    if "fee_schedules" in tables:
        priced = {r["code"] for r in tables["fee_schedules"]}
        unpriced = defaultdict(int)
        for r in tables.get("procedures", []):
            if r["code"] and r["code"] not in priced:
                unpriced[r["code"]] += 1
        for code, n in sorted(unpriced.items()):
            if not re.match(r"^D\d{4}$", code):
                rep.err("procedures.csv", f"practice code {code!r} ({n} rows) is not in fee_schedules.csv")
            else:
                rep.warn("procedures.csv", f"code {code} ({n} rows) has no fee in fee_schedules.csv")
    for r in tables.get("insurance_policies", []):
        if r["subscriber_relationship"] != "self" and not r["subscriber_source_id"] \
                and not (r["subscriber_first_name"] and r["subscriber_last_name"]):
            rep.err(f"insurance_policies.csv:{r['_line']}", "subscriber not identified (give subscriber_source_id or name)")
    for r in tables.get("tooth_conditions", []):
        if r["condition"] == "custom" and not r["custom_label"]:
            rep.err(f"tooth_conditions.csv:{r['_line']}", "condition=custom needs custom_label")
    lines = defaultdict(Decimal)
    for r in tables.get("claim_procedures", []):
        if r["fee"] and re.match(r"^\d+(\.\d+)?$", r["fee"]):
            lines[r["claim_source_id"]] += Decimal(r["fee"])
    for r in tables.get("claims", []):
        if r["source_id"] in lines and r["total_amount"]:
            if Decimal(r["total_amount"]) != lines[r["source_id"]]:
                rep.err(f"claims.csv:{r['_line']}", f"total_amount {r['total_amount']} != sum of lines {lines[r['source_id']]}")
        elif "claim_procedures" in tables:
            rep.warn(f"claims.csv:{r['_line']}", "claim has no lines in claim_procedures.csv")
    sign = {"charge": 1, "patient_payment": -1, "insurance_payment": -1, "writeoff": -1, "refund": 1}
    for r in tables.get("ledger_transactions", []):
        s = sign.get(r["kind"])
        if s and r["amount"] and re.match(r"^-?\d", r["amount"]):
            amt = Decimal(r["amount"])
            if amt != 0 and (amt > 0) != (s > 0):
                rep.warn(f"ledger_transactions.csv:{r['_line']}", f"{r['kind']} amount {r['amount']} has the unusual sign")
        if r["kind"] in ("patient_payment", "refund") and not r["payment_method"]:
            rep.warn(f"ledger_transactions.csv:{r['_line']}", f"{r['kind']} without payment_method")
        cut = manifest.get("cutover_date")
        if cut and r["posted_date"] and r["posted_date"] > cut:
            rep.warn(f"ledger_transactions.csv:{r['_line']}", "posted after cutover_date")
    exams = by_id("imaging_exams")
    for r in tables.get("imaging_images", []):
        ex = exams.get(r["exam_source_id"])
        if ex and ex["patient_source_id"] != r["patient_source_id"]:
            rep.err(f"imaging_images.csv:{r['_line']}", "patient differs from the exam's patient")
    patients = by_id("patients")
    for r in tables.get("patients", []):
        if r["patient_status"] in ("", "active") and not r["date_of_birth"]:
            rep.warn(f"patients.csv:{r['_line']}", "active patient without date_of_birth")
        g = r.get("guarantor_source_id")
        if g and g in patients and patients[g].get("guarantor_source_id") not in ("", g):
            rep.warn(f"patients.csv:{r['_line']}", "guarantor has a guarantor of their own")

    # ---- attached files
    referenced = set()
    for name in ("documents", "imaging_images"):
        for r in tables.get(name, []):
            fp = r.get("file_path", "")
            if not fp:
                continue
            p = (root / fp).resolve()
            if root not in p.parents:
                rep.err(f"{name}.csv:{r['_line']}", "file_path escapes the package")
                continue
            referenced.add(p)
            if not p.is_file():
                rep.err(f"{name}.csv:{r['_line']}", f"file not found: {fp}")
            elif r.get("sha256") and sha256(p) != r["sha256"]:
                rep.err(f"{name}.csv:{r['_line']}", f"sha256 mismatch for {fp}")
    files_dir = root / "files"
    if files_dir.exists():
        stray = [p for p in files_dir.rglob("*") if p.is_file() and p.resolve() not in referenced
                 and p.name != ".DS_Store"]
        for p in stray[:20]:
            rep.warn("files/", f"{p.relative_to(root)} is not referenced by any row")
        if len(stray) > 20:
            rep.warn("files/", f"... and {len(stray) - 20} more unreferenced files")

    # ---- report
    for w in rep.warnings[: rep.max]:
        print(w)
    for e in rep.errors[: rep.max]:
        print(e)
    hidden = max(0, len(rep.errors) - rep.max) + max(0, len(rep.warnings) - rep.max)
    if hidden:
        print(f"... {hidden} more not shown (use --max-errors)")
    counts = ", ".join(f"{k}={len(v)}" for k, v in tables.items())
    print(f"\n{'INVALID' if rep.errors else 'VALID'}: {len(rep.errors)} errors, {len(rep.warnings)} warnings. Rows: {counts}")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
