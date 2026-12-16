"""Resolve legacy file templates and copy bytes by detected content type."""
from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path


def sniff(path: Path) -> tuple[str, str] | None:
    with path.open("rb") as handle:
        head = handle.read(132)
    if head.startswith(b"\xff\xd8\xff"): return ".jpg", "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"): return ".png", "image/png"
    if head.startswith(b"%PDF-"): return ".pdf", "application/pdf"
    if head.startswith((b"II*\x00", b"MM\x00*")): return ".tif", "image/tiff"
    if len(head) >= 132 and head[128:132] == b"DICM": return ".dcm", "application/dicom"
    return None


def safe_segment(value: str) -> str:
    segment = re.sub(r"[^A-Za-z0-9._-]", "_", value)[:200]
    return segment if segment not in {"", ".", ".."} else "unknown"


def resolve(root: Path, template: str) -> Path | None:
    if not template or ".." in Path(template).parts or Path(template).is_absolute():
        return None
    candidate = root / template
    if candidate.is_file() and candidate.resolve().is_relative_to(root.resolve()):
        return candidate
    # Eaglesoft legacy extensions may lie; match by basename without extension.
    stem = candidate.stem
    parent = candidate.parent
    if not parent.is_dir():
        return None
    matches = [item for item in parent.iterdir() if item.is_file() and item.stem == stem
               and item.resolve().is_relative_to(root.resolve())]
    return matches[0] if len(matches) == 1 else None


def attach(row: dict, target: str, roots: list[Path], output: Path, missing: list[str], row_number: int) -> dict | None:
    candidates = row.pop("__file_candidates", [])
    if not candidates and row.get("file_path"):
        candidates = [("imaging" if target == "imaging_images.csv" else "documents", row["file_path"])]
    if not candidates:
        return row
    found = None
    for kind, template in candidates:
        for root in roots:
            found = resolve(root, template)
            if found:
                break
        if found:
            break
    if not found:
        missing.append(f"{target}: attachment missing at generated row {row_number}")
        return None
    detected = sniff(found)
    if not detected:
        missing.append(f"{target}: unsupported attachment at generated row {row_number}")
        return None
    extension, mime = detected
    patient = safe_segment(row.get("patient_source_id", ""))
    identity = safe_segment(row.get("source_id", found.stem))
    if target == "imaging_images.csv":
        exam = safe_segment(row.get("exam_source_id", ""))
        relative = Path("files/imaging") / patient / exam / f"{identity}{extension}"
    else:
        relative = Path("files/documents") / patient / f"{identity}{extension}"
    destination = output / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(found, destination)
    digest = hashlib.sha256()
    with destination.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    row["file_path"] = relative.as_posix()
    if "filename" in row and not row["filename"]:
        row["filename"] = destination.name
    if "mime_type" in row: row["mime_type"] = mime
    if "sha256" in row: row["sha256"] = digest.hexdigest()
    return row
