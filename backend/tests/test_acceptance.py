"""Meaning-based acceptance checks against the synthetic reference package."""
import csv
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from pms2icore.package import convert

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "Rojan-Testing-Data"
SOURCE = FIXTURE / "eaglesoft-export/db"
EXPECTED = FIXTURE / "icoreos-package/rojan-testing-data-2026-12-15/data"
MAPPING = ROOT / "backend/tests/fixtures/llm/eaglesoft_mapping.json"


def rows(root: Path, name: str) -> list[dict[str, str]]:
    with (root / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def by_patient(items: list[dict]) -> Counter:
    return Counter(row["patient_source_id"] for row in items)


def ledger(items: list[dict]) -> dict[str, Decimal]:
    result = defaultdict(lambda: Decimal("0"))
    for row in items:
        result[row["patient_source_id"]] += Decimal(row["amount"])
    return dict(result)


def test_eaglesoft_fixture_semantics(tmp_path):
    mapping = json.loads(MAPPING.read_text())
    output = tmp_path / "rojan-testing-data-2026-12-15"
    report = convert(SOURCE, output, mapping)
    assert report["valid"], report["errors"]
    assert report["warnings"] == 1
    actual = output / "data"
    expected_patients = {row["source_id"]: row for row in rows(EXPECTED, "patients")}
    actual_patients = {row["source_id"]: row for row in rows(actual, "patients")}
    assert len(actual_patients) == 101
    assert expected_patients.keys() == actual_patients.keys()
    for patient_id, expected in expected_patients.items():
        actual_row = actual_patients[patient_id]
        for field in ("first_name", "last_name", "date_of_birth", "gender", "patient_status", "guarantor_source_id", "notes"):
            assert actual_row[field] == expected[field], (patient_id, field)
    assert ledger(rows(actual, "ledger_transactions")) == ledger(rows(EXPECTED, "ledger_transactions"))
    assert sum(ledger(rows(actual, "ledger_transactions")).values()) == Decimal("5464.12")
    assert Counter(row["status"] for row in rows(actual, "appointments")) == Counter(row["status"] for row in rows(EXPECTED, "appointments"))
    assert sum(not row["patient_source_id"] for row in rows(actual, "appointments")) == 10
    procedures = rows(actual, "procedures")
    assert Counter(row["status"] == "completed" for row in procedures) == Counter({True: 1128, False: 16})
    assert Counter((row["patient_source_id"], row["status"]) for row in procedures if row["status"] != "completed") == Counter(
        (row["patient_source_id"], row["status"]) for row in rows(EXPECTED, "procedures") if row["status"] != "completed")
    claims = rows(actual, "claims")
    assert len(claims) == 288
    assert Counter(row["status"] for row in claims) == Counter(row["status"] for row in rows(EXPECTED, "claims"))
    assert sum(bool(row["primary_claim_source_id"]) for row in claims) == 2
    assert Counter((row["patient_source_id"], row["rank"], row["payer_source_id"], row["subscriber_relationship"])
                   for row in rows(actual, "insurance_policies")) == Counter(
                   (row["patient_source_id"], row["rank"], row["payer_source_id"], row["subscriber_relationship"])
                   for row in rows(EXPECTED, "insurance_policies"))
    for name in ("medical_alerts", "recalls", "patient_notes"):
        assert by_patient(rows(actual, name)) == by_patient(rows(EXPECTED, name))
    assert len(rows(actual, "claim_procedures")) == 699
