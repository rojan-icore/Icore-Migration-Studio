#!/usr/bin/env python3
"""Generate ../schemas/*.schema.json and ../FIELDS.md from spec.py.

    python3 tools/build.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from spec import ENTITIES, ENUMS, LIST_REFS, SPEC_VERSION, TYPES, key_of  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "schemas"
BASE = "urn:icoreos:import-package:" + SPEC_VERSION + ":"

TOOTH = r"(?:[1-9]|[12][0-9]|3[0-2]|[A-T])"
PATTERNS = {
    "date": r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$",
    "datetime": r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])T([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?(\.\d+)?(Z|[+-]\d{2}:\d{2})?$",
    "money": r"^\d+(\.\d{1,2})?$",
    "money_signed": r"^-?\d+(\.\d{1,2})?$",
    "int": r"^-?\d+$",
    "percent": r"^(100|[1-9]?\d)$",
    "bool": r"^(true|false)$",
    "phone": r"^\d{10}$",
    "email": r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    "state": r"^[A-Z]{2}$",
    "zip": r"^\d{5}(-\d{4})?$",
    "tooth": "^" + TOOTH + "$",
    "tooth_list": "^" + TOOTH + r"(\|" + TOOTH + ")*$",
    "code": r"^[A-Za-z0-9.\-]{1,20}$",
    "timezone": r"^[A-Za-z]+(/[A-Za-z0-9_+\-]+)+$|^UTC$",
    "path": r"^files/[^\\]+$",
    "sha256": r"^[0-9a-f]{64}$",
}


def pattern_for(f):
    t = f["type"]
    if t == "money":
        return PATTERNS["money_signed" if f["signed"] else "money"]
    if t == "enum_list":
        alt = "|".join(ENUMS[f["enum"]])
        return "^(" + alt + r")(\|(" + alt + "))*$"
    return PATTERNS.get(t)


def column_schema(f):
    s = {"type": "string"}
    desc = f["desc"] or ""
    if f["target"]:
        desc = (desc + " " if desc else "") + "→ " + f["target"]
    if desc:
        s["description"] = desc
    if f["type"] == "enum":
        s["enum"] = ENUMS[f["enum"]]
    elif pattern_for(f):
        s["pattern"] = pattern_for(f)
    if f["max"]:
        s["maxLength"] = f["max"]
    if f["type"] in ("id", "ref"):
        s["minLength"] = 1
        s["maxLength"] = f["max"] or 200
    if f["ref"]:
        s["x-references"] = f["ref"] + ".source_id"
    s["x-type"] = f["type"]
    return s


def entity_schema(e):
    props = {}
    for f in e["fields"]:
        s = column_schema(f)
        if not f["required"]:
            s = {"anyOf": [s, {"const": ""}], **({"description": s["description"]} if "description" in s else {})}
        props[f["name"]] = s
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": BASE + e["file"].replace(".csv", ".schema.json"),
        "title": e["file"],
        "description": e["about"] + " Target table: " + e["table"] + ". One object = one CSV row; every value is the cell text ('' = empty).",
        "type": "object",
        "x-file": "data/" + e["file"],
        "x-required-file": e["required"],
        "x-columns": [f["name"] for f in e["fields"]],
        "x-primary-key": key_of(e),
        "x-foreign-keys": [{"column": f["name"], "references": f["ref"] + ".csv", "referencesColumn": "source_id"} for f in e["fields"] if f["ref"]]
        + [{"column": c, "references": r + ".csv", "referencesColumn": "source_id", "list": True} for c, r in LIST_REFS.items() if c in {f["name"] for f in e["fields"]}],
        "x-unique": [[f["name"]] for f in e["fields"] if f["unique"]],
        "properties": props,
        "required": [f["name"] for f in e["fields"] if f["required"]],
        "additionalProperties": False,
    }


def manifest_schema():
    files = [e["file"] for e in ENTITIES]
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": BASE + "manifest.schema.json",
        "title": "manifest.json",
        "description": "Describes one iCoreOS import package. Lives at the package root.",
        "type": "object",
        "required": ["spec_version", "package_id", "practice", "source", "extracted_at", "files"],
        "additionalProperties": False,
        "properties": {
            "spec_version": {"const": SPEC_VERSION},
            "package_id": {"type": "string", "pattern": r"^[a-z0-9][a-z0-9\-]{2,80}$",
                           "description": "Unique name for this delivery, e.g. `acme-dental-2026-12-15`."},
            "practice": {
                "type": "object", "required": ["name"], "additionalProperties": False,
                "properties": {
                    "name": {"type": "string", "minLength": 1},
                    "icoreos_tenant_id": {"type": "string", "pattern": "^tnt_[0-9a-f]{32}$",
                                          "description": "Filled in by iCore if the tenant already exists."},
                    "contact_email": {"type": "string", "pattern": PATTERNS["email"]},
                },
            },
            "source": {
                "type": "object", "required": ["system"], "additionalProperties": False,
                "properties": {
                    "system": {"type": "string", "description": "e.g. `eaglesoft`, `dentrix`, `opendental`, `curve`, `other`."},
                    "version": {"type": "string"},
                    "imaging_system": {"type": "string"},
                },
            },
            "extracted_at": {"type": "string", "format": "date-time",
                             "description": "When the data was taken from the source (ISO 8601 with offset)."},
            "cutover_date": {"type": "string", "pattern": PATTERNS["date"],
                             "description": "First day the practice works in iCoreOS. Ledger lines after this date are not expected."},
            "ledger_mode": {"enum": ["full_history", "balance_forward"],
                            "description": "`full_history`: every ledger line. `balance_forward`: one opening-balance line per guarantor."},
            "files": {
                "type": "array", "minItems": 1,
                "items": {
                    "type": "object", "required": ["name", "rows", "sha256"], "additionalProperties": False,
                    "properties": {
                        "name": {"enum": files},
                        "rows": {"type": "integer", "minimum": 0, "description": "Data rows, header excluded."},
                        "sha256": {"type": "string", "pattern": PATTERNS["sha256"]},
                    },
                },
            },
            "attachments": {
                "type": "object", "additionalProperties": False,
                "properties": {
                    "file_count": {"type": "integer", "minimum": 0},
                    "total_bytes": {"type": "integer", "minimum": 0},
                },
            },
            "notes": {"type": "string"},
        },
    }


def fields_md():
    out = ["# Field reference", "",
           f"Generated from `tools/spec.py` (spec {SPEC_VERSION}). Do not edit by hand.", "",
           "**Req** ✔ = the column must have a value in every row. Every listed column must appear in the header even when empty.",
           "**Key**: PK = primary key (unique in the file); FK → `x.csv` = must equal a `source_id` in that file; unique = no two rows share it.", ""]
    for e in ENTITIES:
        out += [f"## `data/{e['file']}`" + ("" if e["required"] else " (optional file)"), "",
                e["about"], "", f"Lands in: `{e['table']}`", "",
                f"Primary key: {', '.join('`%s`' % c for c in key_of(e))}", "",
                "| Column | Key | Type | Req | Notes | iCoreOS column |", "|---|---|---|---|---|---|"]
        for f in e["fields"]:
            t = f["type"]
            if f["enum"]:
                t += ": " + ", ".join("`%s`" % v for v in ENUMS[f["enum"]])
            if f["ref"]:
                t += f" → `{f['ref']}.csv`"
            if f["max"] and f["type"] == "string":
                t += f" (≤{f['max']})"
            if f["signed"]:
                t += " (signed)"
            note = f["desc"].replace("|", "\\|")
            key = ", ".join(k for k in ["PK" if f["name"] in key_of(e) else "",
                                        f"FK → `{f['ref']}.csv`" if f["ref"] else "",
                                        f"FK (list) → `{LIST_REFS[f['name']]}.csv`" if f["name"] in LIST_REFS else "",
                                        "unique" if f["unique"] else ""] if k)
            out.append(f"| `{f['name']}` | {key} | {t} | {'✔' if f['required'] else ''} | {note} | `{f['target'] or ''}` |")
        out.append("")
    out += ["## Value types", "", "| Type | How to write it |", "|---|---|"]
    out += [f"| `{k}` | {v} |" for k, v in TYPES.items()]
    return "\n".join(out) + "\n"


TS_SPEC = ROOT.parents[2] / "packages" / "backend" / "src" / "lib" / "standardImport" / "spec.generated.ts"


def ts_spec():
    """The importer's copy of the spec (packages/backend/src/lib/standardImport)."""
    entities = []
    for e in ENTITIES:
        fields = []
        for f in e["fields"]:
            d = {"name": f["name"], "type": f["type"], "required": f["required"]}
            if f["enum"]:
                d["values"] = ENUMS[f["enum"]]
            if pattern_for(f) and f["type"] != "enum":
                d["pattern"] = pattern_for(f)
            limit = f["max"] or (200 if f["type"] in ("id", "ref") else None)
            if limit:
                d["max"] = limit
            if f["ref"]:
                d["ref"] = f["ref"]
            if f["unique"]:
                d["unique"] = True
            fields.append(d)
        entities.append({"name": e["file"][:-4], "file": e["file"], "required": e["required"], "key": key_of(e), "fields": fields})
    def one(v):
        return json.dumps(v, ensure_ascii=False)
    body = "[\n" + "".join(
        f"  {{ name: {one(e['name'])}, file: {one(e['file'])}, required: {one(e['required'])}, key: {one(e['key'])}, fields: [\n"
        + "".join(f"    {one(f)},\n" for f in e["fields"]) + "  ] },\n" for e in entities) + "]"
    return ("// GENERATED by docs/imports/standard-package/tools/build.py from tools/spec.py.\n"
            "// Do not edit by hand: change spec.py and run `python3 tools/build.py`.\n\n"
            f"export const STANDARD_PACKAGE_SPEC_VERSION = '{SPEC_VERSION}';\n\n"
            "export interface StandardField {\n  name: string; type: string; required: boolean;\n"
            "  values?: readonly string[]; pattern?: string; max?: number; ref?: string; unique?: boolean;\n}\n"
            "export interface StandardEntity { name: string; file: string; required: boolean; key: readonly string[]; fields: readonly StandardField[] }\n\n"
            f"export const STANDARD_PACKAGE_ENTITIES: readonly StandardEntity[] = {body};\n")


def format_md():
    """One page: the exact shape of a package. FIELDS.md has each column's meaning."""
    readme = (ROOT / "README.md").read_text()
    layout = readme.split("## Package layout\n", 1)[1].split("\n## ", 1)[0].strip()
    rules = readme.split("## Format rules (apply to every CSV)\n", 1)[1].split("\n## ", 1)[0].strip()
    out = [
        "# iCoreOS Import Package: exact format",
        "",
        f"Spec {SPEC_VERSION}. Generated by `tools/build.py`; do not edit by hand.",
        "This page is the whole contract. Column meanings and allowed values: `FIELDS.md`.",
        "Machine-readable: `schemas/*.schema.json`. Blank files to fill: `template/`. A complete sample: `example/`.",
        "",
        "## 1. Folder structure",
        "",
        layout,
        "",
        "## 2. CSV rules",
        "",
        rules,
        "",
        "## 3. Value formats",
        "",
        "| Type | Format |",
        "|---|---|",
    ]
    out += [f"| `{k}` | {v} |" for k, v in TYPES.items()]
    out += [
        "",
        "## 4. Files, in load order, with their exact header line",
        "",
        "Copy each header line as the first row of the file. The table under it gives the",
        "file's keys. **Primary key**: no two rows may share it (`source_id`, or the listed",
        "columns together for the four files with no ID of their own). **Foreign key**: the",
        "value must equal a `source_id` in the named file; an empty optional foreign key means",
        "\"none\". **Required values** must be filled in every row; all other columns may be empty.",
        "",
    ]
    for i, e in enumerate(ENTITIES, 1):
        req = [f["name"] for f in e["fields"] if f["required"]]
        out.append(f"### 4.{i} `data/{e['file']}`: {'**required file**' if e['required'] else 'optional file'}")
        out.append("")
        out.append(e["about"])
        out.append("")
        out.append("```csv")
        out.append(",".join(f["name"] for f in e["fields"]))
        out.append("```")
        out.append("")
        out.append("| Primary key | Foreign keys (column → file.source_id) | Unique | Required values |")
        out.append("|---|---|---|---|")
        fks = [f"`{f['name']}` → `{f['ref']}`" for f in e["fields"] if f["ref"]]
        fks += [f"`{c}` (list) → `{r}`" for c, r in LIST_REFS.items() if c in {f["name"] for f in e["fields"]}]
        uq = [f"`{f['name']}`" for f in e["fields"] if f["unique"]]
        out.append(f"| {' + '.join('`%s`' % c for c in key_of(e))} | {'<br>'.join(fks) or 'none'} | {', '.join(uq) or 'none'} | {', '.join('`%s`' % n for n in req)} |")
        out.append("")
    example = json.loads((ROOT / "example" / "manifest.json").read_text())
    example["files"] = example["files"][:2] + [{"name": "...", "rows": 0, "sha256": "..."}]
    out += [
        "## 5. `manifest.json`",
        "",
        "Lists every CSV in `data/` with its row count (data rows, not the header) and",
        "sha256. `python3 tools/make_manifest.py <package dir>` fills `files` and",
        "`attachments` in for you. Required keys: `spec_version`, `package_id`",
        "(lower case, digits and `-`), `practice.name`, `source.system`, `extracted_at`, `files`.",
        "",
        "```json",
        json.dumps(example, indent=2),
        "```",
        "",
        "## 6. Check before sending",
        "",
        "```bash",
        "python3 tools/make_manifest.py <package dir>",
        "python3 tools/validate.py <package dir>     # must end with VALID: 0 errors",
        "```",
        "",
        "Then zip the folder as `<package_id>.zip`. iCoreOS runs the same checks again",
        "before it imports anything, and refuses the whole package on any error.",
        "",
    ]
    return "\n".join(out)


def main():
    if TS_SPEC.parent.parent.exists():
        TS_SPEC.parent.mkdir(exist_ok=True)
        TS_SPEC.write_text(ts_spec())
    SCHEMAS.mkdir(exist_ok=True)
    for e in ENTITIES:
        p = SCHEMAS / e["file"].replace(".csv", ".schema.json")
        p.write_text(json.dumps(entity_schema(e), indent=2, ensure_ascii=False) + "\n")
    (SCHEMAS / "manifest.schema.json").write_text(json.dumps(manifest_schema(), indent=2) + "\n")
    (ROOT / "FIELDS.md").write_text(fields_md())
    (ROOT / "FORMAT.md").write_text(format_md())
    tpl = ROOT / "template" / "data"
    tpl.mkdir(parents=True, exist_ok=True)
    for e in ENTITIES:  # header-only CSVs to fill in
        (tpl / e["file"]).write_text(",".join(f["name"] for f in e["fields"]) + "\r\n", encoding="utf-8")
    (ROOT / "template" / "files" / "documents").mkdir(parents=True, exist_ok=True)
    (ROOT / "template" / "files" / "imaging").mkdir(parents=True, exist_ok=True)
    print(f"wrote {len(ENTITIES) + 1} schemas, FIELDS.md and template/")


if __name__ == "__main__":
    main()
