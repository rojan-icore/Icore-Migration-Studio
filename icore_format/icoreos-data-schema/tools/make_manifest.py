#!/usr/bin/env python3
"""Fill in (or refresh) the `files` and `attachments` sections of a package's
manifest.json from what is actually in data/ and files/.

    python3 tools/make_manifest.py path/to/package

Other manifest keys (practice, source, cutover_date…) are kept as they are; a
new manifest gets placeholders you must edit.
"""
import csv
import datetime
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from spec import ENTITIES, SPEC_VERSION  # noqa: E402

csv.field_size_limit(50 * 1024 * 1024)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    root = pathlib.Path(sys.argv[1]).resolve()
    mpath = root / "manifest.json"
    m = json.loads(mpath.read_text()) if mpath.exists() else {
        "spec_version": SPEC_VERSION,
        "package_id": "CHANGE-ME-practice-" + datetime.date.today().isoformat(),
        "practice": {"name": "CHANGE ME"},
        "source": {"system": "CHANGE ME"},
        "extracted_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "ledger_mode": "full_history",
    }
    m["spec_version"] = SPEC_VERSION
    files = []
    for e in ENTITIES:
        p = root / "data" / e["file"]
        if not p.exists():
            continue
        with open(p, encoding="utf-8-sig", newline="") as fh:
            rows = sum(1 for r in csv.reader(fh) if any(c.strip() for c in r)) - 1
        files.append({"name": e["file"], "rows": max(rows, 0), "sha256": sha256(p)})
    m["files"] = files
    att = [p for p in (root / "files").rglob("*") if p.is_file() and p.name != ".DS_Store"] \
        if (root / "files").exists() else []
    m["attachments"] = {"file_count": len(att), "total_bytes": sum(p.stat().st_size for p in att)}
    mpath.write_text(json.dumps(m, indent=2) + "\n")
    print(f"manifest.json: {len(files)} data files, {len(att)} attachments")


if __name__ == "__main__":
    main()
