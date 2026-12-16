"""Eaglesoft X-rays, photos, SmartDocs and signatures → iCoreOS package files.

Deterministic, no AI. The rules mirror iCoreOS's own Eaglesoft ingest
(`packages/backend/src/scripts/ingest-eaglesoft.ts`, "Stage: Documents + images"),
so a package built here lands the same way a direct Eaglesoft import would:

- Files live on the Eaglesoft share, never in the database. Live paths are derived
  from row ids: `images/<pid>/<pid>~<image_id>.<ext>` for images and
  `images/<pid>/<pid>~<doc_id>` or `Documents/<ref_table>/<ref_id>/<ref_id>~<doc_id>`
  for SmartDocs. Archived files use `archive_path` + `archive_name`.
- Extensions lie (`.eop`, `.etp`, `.esd`, `.sig`), so files are matched by their
  extension-less stem and typed by their bytes.
- `images.image_type` (X, I, O/P, S, V) plus the description decides the kind;
  `images.tooth_number` is a 52-character Y/N bitmap (teeth 1-32, then A-T).
- `document` rows hidden from the Document Manager and deleted images are skipped;
  captured signatures are GUID-named files with no database row.

The pms-export dumper ships the share raw under `files/` and, for practices with
encryption on, the readable copies under `files-decrypted/`. The decrypted tree is
searched first. Encrypted bytes are never guessed at: they are counted and reported.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import re
import shutil
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

csv.field_size_limit(50 * 1024 * 1024)

OUTPUTS = ("documents.csv", "imaging_exams.csv", "imaging_images.csv")
TREES = ("images", "documents", "metafile")
NOT_SHARE = {"db", "debug", "keys", "logs", "source", "sources", "run", "data"}


def order_root_has(root: Path, top: str) -> bool:
    """`files/` and `files-decrypted/` under a base are indexed as roots of their own."""
    return (root / top).is_dir() and any((root / top / tree).is_dir() or (root / top / tree.capitalize()).is_dir()
                                         for tree in TREES)
GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
ANALYSIS = {"eai", "json"}
# Several files can share one stem (`.eop` film, `.etp` render, `.eai` analysis);
# the full-resolution original wins, as in the ingest's resolver.
EXT_RANK = {"eop": 0, "jpg": 1, "jpeg": 1, "png": 1, "tif": 1, "tiff": 1, "dcm": 1, "pdf": 1,
            "esd": 2, "esp": 2, "esv": 2, "sig": 2, "psg": 2, "etp": 3}
DOC_KINDS = [
    (r"insurance", "insurance_card"), (r"identif|photo id|driver", "id_card"), (r"statement", "statement"),
    (r"consent|hipaa|privacy|authorization", "consent"), (r"referral", "referral"),
    (r"\blab\b|laboratory", "lab_slip"), (r"\beob\b|explanation of benefit", "eob"),
    (r"history|medical|intake|health", "intake_form"), (r"letter|correspond|record", "patient_record"),
    (r"photo|smile|arch", "photo"),
]


# --------------------------------------------------------------- source tables

def is_eaglesoft_files_source(source: Path) -> bool:
    return (source / "images.csv").is_file() or (source / "document.csv").is_file()


def read_table(source: Path, name: str) -> list[dict[str, str]]:
    path = source / f"{name}.csv"
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [{key: (value or "").strip() for key, value in row.items() if key} for row in csv.DictReader(handle)]


def clean_id(value: str) -> str:
    return (value or "").strip()


def es_datetime(value: str) -> str:
    """SQL Anywhere `2026-03-09 09:00:00.000` → office wall clock `2026-03-09T09:00:00`."""
    value = (value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(value, fmt).isoformat(timespec="seconds")
        except ValueError:
            continue
    return ""


def tooth_list(bitmap: str) -> str:
    bitmap = (bitmap or "").strip().upper()
    if not re.fullmatch(r"[NY]{52}", bitmap):
        return ""
    return "|".join(str(i + 1) if i < 32 else chr(ord("A") + i - 32) for i, flag in enumerate(bitmap) if flag == "Y")


def image_kind(group: str, image_type: str, description: str) -> str:
    """`esImageKind`: Eaglesoft image row → iCoreOS document kind."""
    code = (image_type or "").strip().upper()
    if code == "V":
        return "video"
    text = f"{group} {description}".lower()
    if re.search(r"\bpan(o|orex|oramic)?\b", text):
        return "pano"
    if "ceph" in text:
        return "ceph"
    if re.search(r"bitewing|periapical", text):
        return "xray"
    if re.search(r"intraoral|arch|smile|occlus", text):
        return "intraoral"
    if re.search(r"photo|portrait|face|profile", text):
        return "photo"
    return {"I": "intraoral", "O": "photo", "P": "photo", "X": "xray", "S": "other"}.get(code, "xray")


def image_modality(kind: str, image_type: str, group: str, description: str) -> str | None:
    """Package modality for an imaging row, or None when it belongs in documents.csv."""
    text = f"{group} {description}".lower()
    if kind == "xray":
        return "bitewing" if "bitewing" in text else "periapical" if "periapical" in text else "intraoral_xray"
    if kind in {"pano", "ceph"}:
        return kind
    if kind == "intraoral":
        return "intraoral_photo"
    if kind == "photo":
        return "extraoral_photo"
    if kind == "other" and (image_type or "").strip().upper() == "S":
        return "other"  # scanned image: still shown under Imaging, as the ingest does
    return None


def document_kind(group: str, name: str) -> str:
    """`esDocKind`: SmartDoc group name, then file type."""
    text = (group or "").lower()
    for pattern, kind in DOC_KINDS:
        if re.search(pattern, text):
            return kind
    ext = Path(name).suffix.lower().lstrip(".")
    if ext in {"jpg", "jpeg", "png", "gif", "bmp", "tif", "tiff"}:
        return "photo"
    return "patient_record" if ext == "pdf" else "other"


# ------------------------------------------------------------------- file index

def file_roots(source: Path, files_root: Path | None) -> list[Path]:
    """Share trees to search, decrypted copies first. A root holds `images/` or `Documents/`."""
    bases = [base for base in (files_root, source.parent, source, source.parent.parent) if base]
    roots: list[Path] = []
    for sub in ("files-decrypted", "files", ""):
        for base in bases:
            root = base / sub if sub else base
            if root.is_dir() and any((root / tree).is_dir() or (root / tree.capitalize()).is_dir() for tree in TREES):
                if root.resolve() not in {r.resolve() for r in roots}:
                    roots.append(root)
    return roots


class FileIndex:
    """Extension-less, case-insensitive stems → candidate files, best first."""

    def __init__(self, roots: list[Path]):
        self.by_stem: dict[str, list[tuple[int, int, Path]]] = defaultdict(list)
        self.by_rel: dict[str, Path] = {}
        self.all_files: dict[Path, str] = {}
        for order, root in enumerate(roots):
            resolved_root = root.resolve()
            for path in root.rglob("*"):
                if not path.is_file() or path.name.startswith(".") or path.is_symlink():
                    continue
                if not path.resolve().is_relative_to(resolved_root):
                    continue
                rel = path.relative_to(root).as_posix()
                top = rel.split("/", 1)[0].lower()
                if "/" not in rel or top in NOT_SHARE or (top in {"files", "files-decrypted"} and order_root_has(root, top)):
                    continue  # loose files, the export's own folders, or a tree indexed as its own root
                self.by_rel.setdefault(rel.lower(), path)
                stem = rel.rsplit(".", 1)[0].lower() if "." in path.name else rel.lower()
                ext = path.suffix.lower().lstrip(".")
                self.by_stem[stem].append((order, EXT_RANK.get(ext, 5), path))
                self.all_files.setdefault(path, rel)
        for candidates in self.by_stem.values():
            candidates.sort(key=lambda item: (item[0], item[1], item[2].name))

    def find(self, stems: list[str], *, analysis: bool = False) -> Path | None:
        for stem in stems:
            for _order, _rank, path in self.by_stem.get(stem.lower(), []):
                if (path.suffix.lower().lstrip(".") in ANALYSIS) == analysis:
                    return path
        return None

    def archived(self, archive_path: str, archive_name: str) -> Path | None:
        if not archive_name:
            return None
        rel = re.sub(r"^/+", "", re.sub(r"/+", "/", re.sub(r"^[A-Za-z]:", "", f"{archive_path}/{archive_name}".replace("\\", "/"))))
        hit = self.by_rel.get(rel.lower()) or self.by_rel.get(archive_name.lower())
        return hit or self.find([rel.rsplit(".", 1)[0]])


def sniff(head: bytes) -> tuple[str, str] | None:
    if head.startswith(b"\xff\xd8\xff"): return ".jpg", "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"): return ".png", "image/png"
    if head.startswith(b"%PDF-"): return ".pdf", "application/pdf"
    if head.startswith((b"II*\x00", b"MM\x00*")): return ".tif", "image/tiff"
    if head.startswith((b"GIF87a", b"GIF89a")): return ".gif", "image/gif"
    if head.startswith(b"BM") and len(head) > 14: return ".bmp", "image/bmp"
    if len(head) >= 132 and head[128:132] == b"DICM": return ".dcm", "application/dicom"
    if head.startswith(b"\x30\x26\xb2\x75\x8e\x66\xcf\x11"): return ".wmv", "video/x-ms-wmv"
    return None


# Eaglesoft wraps SmartDocs (`.esd`) and some legacy captures in a ZIP; SmartDocs
# use ZipCrypto with Patterson's fixed password (pms-export Decrypt.cs, "HIMOM").
ZIP_PASSWORDS = (None, b"HIMOM")
MAX_UNWRAPPED = 256 * 1024 * 1024


def readable_bytes(path: Path) -> tuple[bytes | None, str, str, str]:
    """(bytes or None to copy the file as is, extension, mime, problem)."""
    with path.open("rb") as handle:
        head = handle.read(132)
    found = sniff(head)
    if found:
        return None, found[0], found[1], ""
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as archive:
                members = [info for info in archive.infolist() if not info.is_dir() and info.file_size <= MAX_UNWRAPPED]
                if len(members) == 1:
                    for password in ZIP_PASSWORDS:
                        try:
                            data = archive.read(members[0], pwd=password)
                        except (RuntimeError, zipfile.BadZipFile):
                            continue
                        inner = sniff(data[:132])
                        if inner:
                            return data, inner[0], inner[1], ""
                        if members[0].filename.lower().endswith((".docx", ".doc", ".rtf", ".txt")):
                            ext = Path(members[0].filename).suffix.lower()
                            mime = {".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                    ".doc": "application/msword", ".rtf": "application/rtf", ".txt": "text/plain"}[ext]
                            return data, ext, mime, ""
        except (zipfile.BadZipFile, OSError):
            pass
        return None, "", "", "wrapped file could not be opened"
    if path.suffix.lower() in {".eop", ".etp", ".esd", ".sig", ".psg", ".esp"}:
        return None, "", "", "encrypted Eaglesoft file; run the pms-export decrypt step and include files-decrypted/"
    return None, "", "", "file type not recognized"


def safe(value: str) -> str:
    segment = re.sub(r"[^A-Za-z0-9._-]", "_", value)[:120]
    return segment if segment not in {"", ".", ".."} else "unknown"


# ------------------------------------------------------------------------ build

def build(source: Path, output: Path, files_root: Path | None, patient_ids: set[str],
          location_by_patient: dict[str, str], default_location: str) -> dict:
    """Write documents.csv, imaging_exams.csv and imaging_images.csv into `output/data`.

    Returns counts only (no names, paths or ids), for the run report.
    """
    stats: Counter[str] = Counter()
    problems: Counter[str] = Counter()
    index = FileIndex(file_roots(source, files_root))
    groups = {clean_id(row.get("group_id", "")): row.get("description", "") for row in read_table(source, "document_group")}
    claimed: set[Path] = set()
    documents: list[dict] = []
    exams: dict[str, dict] = {}
    images: list[dict] = []

    def copy(found: Path, relative_dir: Path, name: str) -> tuple[str, str, str] | None:
        data, ext, mime, problem = readable_bytes(found)
        if problem:
            problems[problem] += 1
            return None
        relative = relative_dir / f"{safe(name)}{ext}"
        destination = output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if data is None:
            shutil.copyfile(found, destination)
        else:
            destination.write_bytes(data)
        digest = hashlib.sha256()
        with destination.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return relative.as_posix(), mime, digest.hexdigest()

    # SmartDocs first: their files can sit in the patient's images/ folder and win the stem.
    for row in read_table(source, "document"):
        stats["document_rows"] += 1
        if row.get("display_in_docmgr", "").upper() == "N":
            stats["documents_hidden_in_eaglesoft"] += 1
            continue
        references = [(clean_id(row.get(f"{side}ref_table", "")), clean_id(row.get(f"{side}ref_id", "")))
                      for side in ("", "sec_")]
        references = [(table, ref) for table, ref in references if table and ref]
        patient = next((ref for table, ref in references if table.lower() == "patient"), None)
        practice = not patient and references and references[0][0].lower() == "practice"
        if patient and patient not in patient_ids:
            stats["documents_patient_not_migrated"] += 1
            continue
        if not patient and not practice:
            stats["documents_for_provider_or_lab_skipped"] += 1
            continue
        doc_id = clean_id(row.get("document_id", ""))
        stems = []
        for table, ref in references:
            if table.lower() == "patient":
                stems.append(f"images/{ref}/{ref}~{doc_id}")
            stems += [f"documents/{table}/{ref}/{ref}~{doc_id}", f"documents/{table}/{ref}/{doc_id}"]
        found = index.archived(row.get("archive_path", ""), row.get("archive_name", "")) or index.find(stems)
        if not found:
            stats["documents_file_missing"] += 1
            continue
        claimed.add(found)
        owner = patient or "practice"
        copied = copy(found, Path("files/documents") / safe(owner), f"doc-{doc_id}")
        if not copied:
            stats["documents_file_unreadable"] += 1
            continue
        path, mime, digest = copied
        group = groups.get(clean_id(row.get("document_group_id", "")), "")
        display = row.get("document_name", "").strip() or found.name
        documents.append({"source_id": f"doc-{doc_id}", "patient_source_id": patient or "",
                          "file_path": path, "filename": display[:255], "kind": document_kind(group, display if "." in display else found.name),
                          "document_date": es_datetime(row.get("document_creation_date", "")), "mime_type": mime,
                          "sha256": digest, "location_source_id": location_by_patient.get(patient or "", default_location) if not patient else "",
                          "claim_source_id": "", "appointment_source_id": "", "note": ""})
        stats["documents_migrated"] += 1

    for row in read_table(source, "images"):
        stats["image_rows"] += 1
        if row.get("image_status", "").upper() == "D":
            stats["images_deleted_in_eaglesoft"] += 1
            continue
        patient = clean_id(row.get("patient_id", ""))
        if patient not in patient_ids:
            stats["images_patient_not_migrated"] += 1
            continue
        image_id = clean_id(row.get("image_id", ""))
        archive_path = row.get("archive_path", "")
        stems = [f"images/{patient}/{patient}~{image_id}"]
        if archive_path.strip():
            base = re.sub(r"^/+", "", re.sub(r"^[A-Za-z]:", "", archive_path.replace("\\", "/")))
            stems.append(f"{base}/images/{patient}/{patient}~{image_id}")
        found = index.archived(archive_path, row.get("archive_name", "")) or index.find(stems)
        if not found:
            stats["images_file_missing"] += 1
            continue
        if found in claimed:
            stats["images_already_a_document"] += 1
            continue
        claimed.add(found)
        group = groups.get(clean_id(row.get("document_group", "")), "")
        description = row.get("image_description", "")
        kind = image_kind(group, row.get("image_type", ""), description)
        modality = image_modality(kind, row.get("image_type", ""), group, description)
        taken = es_datetime(row.get("images_date_time", ""))
        # Pearl AI analysis that shares the film's stem stays with the source export only.
        if index.find(stems, analysis=True):
            stats["ai_analysis_files_not_imported"] += 1
        if modality is None:
            copied = copy(found, Path("files/documents") / safe(patient), f"img-{image_id}")
            if not copied:
                stats["images_file_unreadable"] += 1
                continue
            path, mime, digest = copied
            documents.append({"source_id": f"img-{image_id}", "patient_source_id": patient, "file_path": path,
                              "filename": (description or found.name)[:255], "kind": kind, "document_date": taken,
                              "mime_type": mime, "sha256": digest, "location_source_id": "", "claim_source_id": "",
                              "appointment_source_id": "", "note": ""})
            stats["images_migrated_as_documents"] += 1
            continue
        day = taken[:10] or "undated"
        exam_key = clean_id(row.get("exam_id", ""))
        exam_id = f"{patient}-ex{safe(exam_key)}-{day}" if exam_key else f"{patient}-{day}"
        copied = copy(found, Path("files/imaging") / safe(patient) / safe(exam_id), f"img-{image_id}")
        if not copied:
            stats["images_file_unreadable"] += 1
            continue
        path, mime, digest = copied
        exam = exams.setdefault(exam_id, {"source_id": exam_id, "patient_source_id": patient,
                                          "location_source_id": location_by_patient.get(patient, default_location),
                                          "exam_date": taken or "", "imaging_system": "eaglesoft",
                                          "template": "", "description": group})
        if taken and (not exam["exam_date"] or taken < exam["exam_date"]):
            exam["exam_date"] = taken
        images.append({"source_id": f"img-{image_id}", "exam_source_id": exam_id, "patient_source_id": patient,
                       "file_path": path, "modality": modality, "teeth": tooth_list(row.get("tooth_number", "")),
                       "mount_position": "", "acquired_at": taken, "mime_type": mime, "sha256": digest})
        stats["images_migrated"] += 1

    # Captured signatures: GUID-named files in images/<pid>/ with no database row.
    for path, rel in sorted(index.all_files.items(), key=lambda item: item[1]):
        if path in claimed:
            continue
        match = re.match(r"(?i)^images/([^/]+)/([^/]+)$", rel)
        guid = match and Path(match.group(2)).stem
        if not match or not GUID.match(guid or ""):
            continue
        claimed.add(path)
        patient = match.group(1)
        if patient not in patient_ids:
            stats["signatures_patient_not_migrated"] += 1
            continue
        copied = copy(path, Path("files/documents") / safe(patient), f"sig-{guid.lower()}")
        if not copied:
            stats["signatures_file_unreadable"] += 1
            continue
        file_path, mime, digest = copied
        documents.append({"source_id": f"sig-{guid.lower()}", "patient_source_id": patient, "file_path": file_path,
                          "filename": "Captured signature", "kind": "consent", "document_date": "",
                          "mime_type": mime, "sha256": digest, "location_source_id": "", "claim_source_id": "",
                          "appointment_source_id": "", "note": ""})
        stats["signatures_migrated"] += 1

    # Exams without a capture time cannot be imported (exam_date is required).
    undated = {exam_id for exam_id, exam in exams.items() if not exam["exam_date"]}
    if undated:
        stats["images_without_capture_date"] += sum(image["exam_source_id"] in undated for image in images)
        for image in [image for image in images if image["exam_source_id"] in undated]:
            (output / image["file_path"]).unlink(missing_ok=True)
        images = [image for image in images if image["exam_source_id"] not in undated]
        exams = {key: value for key, value in exams.items() if key not in undated}
    unreferenced = [rel for path, rel in index.all_files.items()
                    if path not in claimed and path.suffix.lower().lstrip(".") not in ANALYSIS]
    stats["share_files_found"] = len(index.all_files)
    stats["share_files_not_linked_to_any_row"] = len(unreferenced)

    from spec import BY_NAME
    for name, rows in (("documents", documents), ("imaging_exams", list(exams.values())), ("imaging_images", images)):
        fields = [field["name"] for field in BY_NAME[name]["fields"]]
        with (output / "data" / f"{name}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\r\n")
            writer.writeheader()
            for row in rows:
                writer.writerow({field: row.get(field, "") for field in fields})
    stats["imaging_exams"] = len(exams)
    return {"counts": dict(sorted(stats.items())), "unreadable": dict(problems),
            "rows": {"documents.csv": len(documents), "imaging_exams.csv": len(exams), "imaging_images.csv": len(images)}}


def patient_context(output: Path) -> tuple[set[str], dict[str, str], str]:
    """Migrated patient ids, each patient's office, and the first office."""
    def rows(name: str) -> list[dict[str, str]]:
        path = output / "data" / name
        if not path.is_file():
            return []
        with path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    locations = [row["source_id"] for row in rows("locations.csv") if row.get("source_id")]
    default = locations[0] if locations else ""
    patients = rows("patients.csv")
    return ({row["source_id"] for row in patients},
            {row["source_id"]: row.get("primary_location_source_id") or default for row in patients}, default)
