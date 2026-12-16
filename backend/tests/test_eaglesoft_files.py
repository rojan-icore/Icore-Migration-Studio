"""Eaglesoft X-rays, photos, SmartDocs and signatures, end to end.

Builds an Eaglesoft export laid out like the pms-export dumper's (`db/*.csv`,
`files/`, `files-decrypted/`) with every case iCoreOS's own Eaglesoft ingest
handles, converts it, and checks the package with validate.py and the importer
checks. No network calls.
"""
import csv
import hashlib
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from pms2icore.eaglesoft_files import image_kind, tooth_list
from pms2icore.package import convert, importer_checks

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "Rojan-Testing-Data/eaglesoft-export/db"
MAPPING = ROOT / "backend/tests/fixtures/llm/eaglesoft_mapping.json"

JPEG = b"\xff\xd8\xff\xe0" + b"JFIF-test-xray" * 20
PNG = b"\x89PNG\r\n\x1a\n" + b"pano" * 20
PDF = b"%PDF-1.4\n% insurance card\n"
WMV = b"\x30\x26\xb2\x75\x8e\x66\xcf\x11" + b"\x00" * 40
ENCRYPTED = b"\x13\x37STB-apteryx-encrypted" * 10
SIG_GUID = "0f8fad5b-d9cb-469f-a165-70867728950e"
BITEWING_TEETH = "NNYYNNNNNNNNNNNNNNNNNNNNNNNNNNYYNNNNNNNNNNNNNNNNNNNN"  # 3, 4, 31, 32


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def table(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


@pytest.fixture()
def export(tmp_path) -> Path:
    root = tmp_path / "eaglesoft-dump"
    shutil.copytree(SOURCE, root / "db")
    db = root / "db"
    table(db / "document_group.csv", ["group_id", "description"],
          [["5", "Insurance Card"], ["6", "Consent Forms"], ["7", "Office Policies"], ["8", "X-Rays"]])
    when = "2026-03-09 09:15:00.000"
    table(db / "images.csv", ["patient_id", "image_id", "image_type", "image_description", "images_date_time",
                              "tooth_number", "document_group", "image_status", "archive_name", "archive_path", "exam_id"], [
        ["1001 ", "1", "X", "Right Bitewing", when, BITEWING_TEETH, "8", "A", "", "", "77"],
        ["1001", "2", "X", "Left Bitewing", "2026-03-09 09:16:30.000", "", "8", "A", "", "", "77"],
        ["1001", "3", "S", "Pan 08/09/2011", "2026-03-09 09:20:00.000", "", "", "A", "", "", ""],
        ["1002", "4", "I", "Upper arch", "2025-11-02 14:00:00.000", "", "", "A", "", "", ""],
        ["1002", "5", "X", "PA #8", "2025-11-02 14:05:00.000", "", "", "D", "", "", ""],      # deleted
        ["1002", "6", "X", "PA #9", "2025-11-02 14:06:00.000", "", "", "A", "", "", ""],      # file missing
        ["1003", "7", "X", "FMX 2019", "2019-04-01 10:00:00.000", "", "", "A", "Vol 3", "E:\\Archive2019", ""],
        ["1003", "8", "V", "Intraoral video", "2026-01-05 11:00:00.000", "", "", "A", "", "", ""],
        ["1003", "9", "S", "New Image", "2026-01-05 11:05:00.000", "", "", "A", "", "", ""],
        ["1004", "10", "X", "Right Bitewing", "2026-02-02 08:00:00.000", "", "", "A", "", "", ""],  # encrypted
        ["9999", "11", "X", "Right Bitewing", when, "", "", "A", "", "", ""],                 # no such patient
    ])
    table(db / "document.csv", ["document_id", "document_name", "document_type", "document_creation_date",
                                "document_group_id", "ref_id", "ref_table", "sec_ref_id", "sec_ref_table", "user_id",
                                "archive_name", "archive_path", "display_in_docmgr"], [
        ["100", "Insurance card front.pdf", "1", "2024-02-10 11:05:00.000", "5", "1001", "Patient", "", "", "DR1", "", "", "Y"],
        ["101", "HIPAA consent", "1", "2024-02-10 11:06:00.000", "6", "1002", "Patient", "", "", "DR1", "", "", "Y"],
        ["102", "Hidden", "1", "2024-02-10 11:07:00.000", "6", "1002", "Patient", "", "", "", "", "", "N"],
        ["103", "Office policy", "1", "2023-01-01 09:00:00.000", "7", "1", "Practice", "", "", "", "", "", "Y"],
        ["104", "Provider license", "1", "2023-01-01 09:00:00.000", "", "DR1", "Provider", "", "", "", "", "", "Y"],
        ["105", "Lost referral", "1", "2023-01-01 09:00:00.000", "", "1003", "Patient", "", "", "", "", "", "Y"],
    ])
    raw, plain = root / "files", root / "files-decrypted"
    # Encryption-on practice: raw share has encrypted bytes, files-decrypted has the readable copy.
    write(raw / "images/1001/1001~1.eop", ENCRYPTED)
    write(plain / "images/1001/1001~1.eop", JPEG + b"1")
    write(plain / "images/1001/1001~1.eai", b'{"pearl": "analysis"}')
    write(plain / "images/1001/1001~2.etp", JPEG + b"render")                # lower-ranked render...
    write(plain / "images/1001/1001~2.eop", JPEG + b"2")                     # ...loses to the film
    write(plain / "images/1001/1001~3.eop", PNG)
    write(plain / "images/1002/1002~4.jpg", JPEG + b"4")
    write(plain / "images/1002/1002~5.eop", JPEG + b"5")
    write(plain / "Archive2019/images/1003/1003~7.eop", JPEG + b"7")
    write(plain / "images/1003/1003~8.esv", WMV)
    write(plain / "images/1003/1003~9.eop", JPEG + b"9")
    write(raw / "images/1004/1004~10.eop", ENCRYPTED)                       # never decrypted
    write(plain / f"images/1003/{SIG_GUID}.sig", JPEG + b"signature")
    write(plain / "images/1002/1002~101.jpg", JPEG + b"consent")             # SmartDoc in images/
    write(plain / "Documents/Practice/1/1~103.pdf", PDF + b"policy")
    write(plain / "images/1004/scanner-leftover.tmp", b"junk")
    # SmartDoc still wrapped as Eaglesoft ships it: a ZipCrypto ZIP holding the PDF.
    inner = root / "work/insurance-card.pdf"
    write(inner, PDF)
    wrapped = plain / "Documents/Patient/1001/1001~100.esd"
    wrapped.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("zip"):
        subprocess.run(["zip", "-j", "-q", "-P", "HIMOM", str(wrapped.with_suffix(".zip")), str(inner)], check=True)
        wrapped.with_suffix(".zip").rename(wrapped)
    else:
        with zipfile.ZipFile(wrapped, "w") as archive:
            archive.write(inner, "insurance-card.pdf")
    shutil.rmtree(root / "work")
    return root


def rows(package: Path, name: str) -> list[dict[str, str]]:
    with (package / "data" / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_eaglesoft_images_and_documents_migrate(export, tmp_path):
    mapping = json.loads(MAPPING.read_text())
    package = tmp_path / "out/eaglesoft-files-test"
    report = convert(export / "db", package, mapping)
    assert report["valid"], report["errors"]
    assert importer_checks(package) == []
    stage = report["file_stage"]["counts"]

    images = {row["source_id"]: row for row in rows(package, "imaging_images")}
    assert set(images) == {"img-1", "img-2", "img-3", "img-4", "img-7", "img-9"}
    assert images["img-1"]["modality"] == "bitewing" and images["img-1"]["teeth"] == "3|4|31|32"
    assert images["img-1"]["acquired_at"] == "2026-03-09T09:15:00"
    assert images["img-1"]["exam_source_id"] == images["img-2"]["exam_source_id"]  # same Eaglesoft exam 77
    assert images["img-3"]["modality"] == "pano" and images["img-3"]["mime_type"] == "image/png"
    assert images["img-4"]["modality"] == "intraoral_photo"
    assert images["img-9"]["modality"] == "other"  # scanned "New Image", as the ingest files it
    # files-decrypted wins over the encrypted raw copy; the film wins over its .etp render
    assert (package / images["img-1"]["file_path"]).read_bytes() == JPEG + b"1"
    assert (package / images["img-2"]["file_path"]).read_bytes() == JPEG + b"2"
    assert hashlib.sha256((package / images["img-7"]["file_path"]).read_bytes()).hexdigest() == images["img-7"]["sha256"]

    exams = {row["source_id"]: row for row in rows(package, "imaging_exams")}
    assert all(exam["imaging_system"] == "eaglesoft" and exam["location_source_id"] == "1" for exam in exams.values())
    assert exams[images["img-1"]["exam_source_id"]]["exam_date"] == "2026-03-09T09:15:00"

    documents = {row["source_id"]: row for row in rows(package, "documents")}
    assert documents["doc-100"]["kind"] == "insurance_card" and documents["doc-100"]["mime_type"] == "application/pdf"
    assert (package / documents["doc-100"]["file_path"]).read_bytes() == PDF  # unwrapped from the .esd ZIP
    assert documents["doc-100"]["document_date"] == "2024-02-10T11:05:00"
    assert documents["doc-101"]["kind"] == "consent" and documents["doc-101"]["patient_source_id"] == "1002"
    assert documents["doc-103"]["patient_source_id"] == "" and documents["doc-103"]["location_source_id"] == "1"
    assert documents["img-8"]["kind"] == "video" and documents["img-8"]["mime_type"] == "video/x-ms-wmv"
    assert documents[f"sig-{SIG_GUID}"]["kind"] == "consent"
    assert documents[f"sig-{SIG_GUID}"]["filename"] == "Captured signature"
    assert not {"doc-102", "doc-104", "doc-105", "img-5", "img-6", "img-10", "img-11"} & set(documents)

    assert stage["documents_hidden_in_eaglesoft"] == 1
    assert stage["documents_for_provider_or_lab_skipped"] == 1
    assert stage["documents_file_missing"] == 1
    assert stage["images_deleted_in_eaglesoft"] == 1
    assert stage["images_file_missing"] == 1
    assert stage["images_file_unreadable"] == 1
    assert stage["images_patient_not_migrated"] == 1
    assert stage["ai_analysis_files_not_imported"] == 1
    assert stage["share_files_not_linked_to_any_row"] >= 1
    assert any("encrypted" in problem for problem in report["file_stage"]["unreadable"])
    manifest = json.loads((package / "manifest.json").read_text())
    assert manifest["attachments"]["file_count"] == len(images) + len(documents)


def test_file_stage_reports_no_patient_values(export, tmp_path):
    report = convert(export / "db", tmp_path / "out/eaglesoft-privacy", json.loads(MAPPING.read_text()))
    text = json.dumps(report["file_stage"])
    for value in ("Bitewing", "1001", "Insurance", SIG_GUID, "Archive2019"):
        assert value not in text


@pytest.mark.parametrize("group,code,description,kind", [
    ("", "V", "intraoral pan", "video"), ("", "S", "pan tooth tied", "pano"), ("", "X", "Expansion", "xray"),
    ("", "S", "New Image", "other"), ("", "O", "", "photo"), ("", "I", "", "intraoral"),
    ("", "X", "Lat ceph", "ceph"), ("Photos", "X", "", "photo"), ("", "", "", "xray"),
])
def test_image_kind_matches_icoreos_ingest(group, code, description, kind):
    assert image_kind(group, code, description) == kind


def test_tooth_bitmap():
    assert tooth_list("Y" + "N" * 31 + "Y" + "N" * 19) == "1|A"
    assert tooth_list("YYN") == ""


def test_uploaded_zip_carries_images_and_documents(export, tmp_path):
    """The desktop upload path: one ZIP of the whole dump, staged, then converted."""
    import sys
    sys.path.insert(0, str(ROOT))
    from desktop import bridge

    upload = tmp_path / "eaglesoft-upload.zip"
    with zipfile.ZipFile(upload, "w") as archive:
        for path in sorted(export.rglob("*")):
            if path.is_file():
                archive.write(path, Path("practice-dump") / path.relative_to(export))
    staged, files = bridge.stage_export(upload, tmp_path / "workspace")
    report = convert(staged, tmp_path / "out/eaglesoft-zip-test", json.loads(MAPPING.read_text()), files)
    assert report["valid"], report["errors"]
    assert report["counts"]["imaging_images.csv"] == 6
    assert report["counts"]["documents.csv"] == 5  # 3 SmartDocs, 1 video, 1 signature
