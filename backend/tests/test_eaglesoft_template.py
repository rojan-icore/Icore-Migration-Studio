"""The checked Eaglesoft mapping: in sync with its builder, used before AI, and exact."""
import csv
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from pms2icore import cli
from pms2icore.llm import MapperClient
from pms2icore.package import convert, importer_checks
from pms2icore.profile import write_profile
from pms2icore.templates import apply_template, build_eaglesoft, load_template

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "Rojan-Testing-Data/eaglesoft-export/db"


def rows(package: Path, name: str) -> list[dict]:
    with (package / "data" / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def build(tmp_path) -> Path:
    mapping = load_template("eaglesoft")
    mapping.update(practice_name="Rojan Testing Data", cutover_date="2026-12-15",
                   extracted_at="2026-12-15T18:00:00Z", ledger_mode="full_history")
    package = tmp_path / "rojan-template-test"
    report = convert(SOURCE, package, mapping)
    assert report["valid"], report["errors"]
    assert report["review_required"] == []
    assert importer_checks(package) == []
    return package


def test_template_json_matches_builder():
    assert build_eaglesoft.OUT.read_text() == build_eaglesoft.render(), \
        "Run: python -m pms2icore.templates.build_eaglesoft"


def test_template_used_before_ai(tmp_path):
    calls = []

    def create(**request):
        label = request["text"]["format"]["name"]
        calls.append(label)
        if label == "identify":
            result = {"system": "eaglesoft", "confidence": 1.0, "tables": [
                {"table": path.stem, "entities": ["ignore"], "reason": "test"} for path in sorted(SOURCE.glob("*.csv"))]}
        else:
            target = label.removeprefix("map_") + ".csv"
            result = {"target": target, "sources": [], "unmapped_required": [], "notes": "not in this export"}
        return SimpleNamespace(output_text=json.dumps(result), usage=SimpleNamespace(input_tokens=1, output_tokens=1))

    profile = write_profile(SOURCE, tmp_path / "run", "strict")
    client = MapperClient(tmp_path / "run", client=SimpleNamespace(responses=SimpleNamespace(create=create)), model="test")
    mapping = cli.generate_mapping(SOURCE, tmp_path / "run", profile, client, "eaglesoft")
    assert sorted(calls) == ["identify", "map_perio_measurements", "map_perio_tooth_findings", "map_tooth_conditions"]
    assert mapping["files"]["patients.csv"]["notes"].startswith("Checked Eaglesoft mapping")


def test_template_target_falls_back_when_columns_are_missing():
    headers = cli.source_headers(SOURCE)
    headers["appointment"] = [name for name in headers["appointment"] if name != "walkout_time"]
    from spec import ENTITIES
    covered, _maps, left = apply_template("eaglesoft", headers, ENTITIES)
    assert "appointments.csv" in left and "appointments.csv" not in covered
    assert "patients.csv" in covered


def test_template_package_follows_icoreos_eaglesoft_rules(tmp_path):
    package = build(tmp_path)
    reference = ROOT / "Rojan-Testing-Data/icoreos-package/rojan-testing-data-2026-12-15"
    for name in ("locations", "operatories", "payers", "clinical_notes", "medical_alerts"):
        assert len(rows(package, name)) == len(rows(reference, name)), name

    patients = {row["source_id"]: row for row in rows(package, "patients")}
    assert Counter(row["patient_status"] for row in patients.values()) == Counter(
        row["patient_status"] for row in rows(reference, "patients"))
    assert all(row["preferred_provider_source_id"] for row in patients.values() if row["patient_status"] != "non_patient")
    # esGuarantorRelationship: spouse/child only when the guarantor is also the subscriber.
    assert {row["guarantor_relationship"] for row in patients.values()} <= {"self", "spouse", "child", "other"}

    ledger = rows(package, "ledger_transactions")
    expected_ledger = {row["source_id"]: row for row in rows(reference, "ledger_transactions")}
    for row in ledger:
        expected = expected_ledger[row["source_id"]]
        for column in ("patient_source_id", "amount", "posted_date", "procedure_source_id", "appointment_source_id",
                       "provider_source_id", "description"):
            assert row[column] == expected[column], (row["source_id"], column)
    assert len({row["source_id"] for row in ledger}) == len(ledger) == 1859
    methods = Counter(row["payment_method"] for row in ledger if row["kind"] == "patient_payment")
    assert set(methods) == {"cash", "check", "card", "carecredit"}

    notes = rows(package, "clinical_notes")
    reference_notes = {row["source_id"]: row for row in rows(reference, "clinical_notes")}
    for note in notes:
        expected = reference_notes[note["source_id"]]
        for column in ("appointment_source_id", "procedure_source_ids", "service_date", "content", "note_type"):
            assert note[column] == expected[column], column

    procedures = {row["source_id"]: row for row in rows(package, "procedures")}
    for expected in rows(reference, "procedures"):
        got = procedures[expected["source_id"]]
        for column in ("code", "status", "fee", "tooth", "surfaces", "appointment_source_id", "service_date", "insurance_estimate"):
            assert got[column] == expected[column], (expected["source_id"], column)

    claims = {row["source_id"]: row for row in rows(package, "claims")}
    for expected in rows(reference, "claims"):
        got = claims[expected["source_id"]]
        for column in ("patient_source_id", "policy_source_id", "service_date", "total_amount", "paid_amount"):
            assert got[column] == expected[column], (expected["source_id"], column)
    assert {row["network_type"] for row in rows(package, "fee_schedules")} == {"in_network", "ucr"}
    assert rows(package, "patient_guardians") == []


# Columns the export fully determines, per iCoreOS's Eaglesoft import rules. Everything the
# Eaglesoft tables do not carry (colors, plan types, coinsurance, perio, ...) is left out.
EXACT = {
    "locations": ["name", "timezone", "address_line1", "city", "state", "zip", "phone", "npi"],
    "providers": ["first_name", "last_name", "kind", "specialty", "npi", "state_license", "email", "billing_provider_source_id"],
    "operatories": ["name", "sort_order", "active"],
    "patients": ["chart_number", "first_name", "middle_name", "last_name", "preferred_name", "date_of_birth", "gender",
                 "marital_status", "patient_status", "email", "phone_mobile", "phone_home", "address_line1", "city", "zip",
                 "do_not_text", "do_not_email", "preferred_provider_source_id", "preferred_hygienist_source_id",
                 "guarantor_source_id", "guarantor_relationship", "ssn", "notes"],
    "payers": ["name", "edi_payer_id", "payer_type", "phone", "claim_submission_address"],
    "insurance_plans": ["payer_source_id", "name", "group_number", "employer_name", "fee_schedule_name", "annual_max",
                        "deductible", "benefit_renewal_month"],
    "fee_schedules": ["fee", "description"],
    "appointments": ["patient_source_id", "provider_source_id", "hygienist_source_id", "operatory_source_id", "start_at",
                     "end_at", "status", "cancellation_reason", "confirmed", "block_label"],
    "procedures": ["code", "description", "status", "fee", "tooth", "surfaces", "provider_source_id",
                   "appointment_source_id", "service_date", "planned_date", "priority", "insurance_estimate"],
    "claims": ["patient_source_id", "policy_source_id", "status", "service_date", "submitted_at", "total_amount",
               "paid_amount", "rendering_provider_source_id", "billing_provider_source_id", "primary_claim_source_id",
               "pms_claim_number", "place_of_service"],
    "claim_procedures": ["claim_source_id", "procedure_source_id", "line_number", "code", "service_date", "tooth",
                         "surfaces", "provider_source_id", "fee", "insurance_estimate", "insurance_paid"],
    "ledger_transactions": ["patient_source_id", "kind", "amount", "posted_date", "service_date", "procedure_source_id",
                            "claim_source_id", "appointment_source_id", "provider_source_id", "payment_method",
                            "insurance_payment_rank", "writeoff_reason", "tooth", "description", "is_opening_balance"],
    "clinical_notes": ["provider_source_id", "note_date", "service_date", "note_type", "status",
                       "appointment_source_id", "procedure_source_ids", "content"],
    "patient_notes": ["content", "created_at", "author_name"],
    "medical_alerts": ["kind", "value", "active"],
    "recalls": ["type", "interval_months"],
}


def key_of(name: str, row: dict) -> str:
    if name == "fee_schedules":
        return f"{row['schedule_name']}|{row['code']}"
    return row["source_id"]


def test_template_matches_reference_on_every_derivable_column(tmp_path):
    package = build(tmp_path)
    reference = ROOT / "Rojan-Testing-Data/icoreos-package/rojan-testing-data-2026-12-15"
    problems = []
    for name, columns in EXACT.items():
        ours = {key_of(name, row): row for row in rows(package, name)}
        theirs = {key_of(name, row): row for row in rows(reference, name)}
        if set(ours) != set(theirs):
            problems.append(f"{name}: {len(set(ours) ^ set(theirs))} rows differ")
            continue
        for key, expected in theirs.items():
            for column in columns:
                if ours[key][column] != expected[column]:
                    problems.append(f"{name}.{column}")
                    break
    assert not problems, sorted(set(problems))


def test_saved_ai_mapping_is_upgraded_to_template(tmp_path):
    old = json.loads((ROOT / "backend/tests/fixtures/llm/eaglesoft_mapping.json").read_text())
    old.pop("template_version", None)
    saved = tmp_path / "mapping.json"
    saved.write_text(json.dumps(old))
    mapping = cli.load_mapping(saved, SOURCE)
    assert mapping["template_version"] == load_template("eaglesoft")["template_version"]
    assert mapping["files"]["ledger_transactions.csv"]["notes"].startswith("Checked Eaglesoft mapping")
