"""Build a recorded mock LLM mapping for the synthetic Eaglesoft export.

This fixture contains mapping expressions only; it never reads source rows.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "backend"))
from pms2icore.cli import fingerprint
from pms2icore.package import ENTITIES, source_headers

SOURCE = ROOT / "Rojan-Testing-Data/eaglesoft-export/db"
E = {entity["file"][:-4]: entity for entity in ENTITIES}
F = {entity["file"]: {"target": entity["file"], "sources": [], "unmapped_required": [], "notes": ""} for entity in ENTITIES}


def c(table, name): return {"col": f"{table}.{name}"}
def k(value): return {"const": str(value)}
def op(name, *args, **kw): return {"op": name, "args": list(args), **kw}
def eq(a, b): return {"op": "eq", "args": [a, b]}
def nonblank(a): return {"op": "not_blank", "args": [a]}
def both(*args): return {"op": "and", "args": list(args)}
def case(pairs, otherwise): return {"op": "case", "cases": [{"when": condition, "then": value} for condition, value in pairs], "else": otherwise}
def trim(a): return op("trim", a)
def date(a): return op("parse_date", a, format="%Y-%m-%d %H:%M:%S.%f")
def clock(a): return op("parse_datetime", a, format="%Y-%m-%d %H:%M:%S.%f")
def money(a): return op("money", a, negate=False, abs=False)
def concat(*args): return op("concat", *args, sep="")
def vm(name, a): return op("value_map", a, map=name)


def add(target, table, columns, where=None, joins=None):
    all_fields = {field["name"]: None for field in E[target]["fields"]}
    all_fields.update(columns)
    F[target + ".csv"]["sources"].append({"name": table, "from": table, "joins": joins or [],
        "where": where, "group_by": [], "aggregates": [], "columns": all_fields, "file_paths": [],
        "reviews": [], "confidence": .95, "reason": "Recorded synthetic Eaglesoft mapping."})


add("locations", "practice", {"source_id": trim(c("practice", "practice_id")), "name": c("practice", "name_1"),
    "timezone": k("America/Chicago")})
role = case([(eq(op("regex_extract", c("provider", "provider_id"), pattern="^(DR)", group=1), k("DR")), k("dentist")),
             (eq(op("regex_extract", c("provider", "provider_id"), pattern="^(HY)", group=1), k("HY")), k("hygienist"))], k("assistant"))
add("providers", "provider", {"source_id": trim(c("provider", "provider_id")), "first_name": c("provider", "first_name"),
    "last_name": c("provider", "last_name"), "role": role, "kind": k("clinician"), "location_source_ids": k("1")})
add("operatories", "chairs", {"source_id": trim(c("chairs", "chair_num")), "location_source_id": k("1"), "name": c("chairs", "chair_name")})
patient_status = case([(eq(c("patient", "death_indicator"), k("Y")), k("deceased")),
    (eq(c("patient", "patient_status"), k("N")), k("non_patient")),
    (eq(c("patient", "status"), k("I")), k("inactive"))], k("active"))
add("patients", "patient", {"source_id": trim(c("patient", "patient_id")), "chart_number": c("patient", "chart_id"),
    "first_name": c("patient", "first_name"), "last_name": c("patient", "last_name"),
    "date_of_birth": date(c("patient", "birth_date")), "gender": vm("gender", c("patient", "sex")),
    "patient_status": patient_status, "guarantor_source_id": trim(c("patient", "responsible_party")),
    "phone_mobile": op("phone10", c("patient", "cell_phone")), "email": c("patient", "email_address"),
    "notes": c("patient", "notes")})
add("payers", "insurance_company", {"source_id": trim(c("insurance_company", "insurance_company_id")),
    "name": c("insurance_company", "name")})
add("insurance_plans", "employer", {"source_id": trim(c("employer", "employer_id")),
    "payer_source_id": trim(c("employer", "insurance_company_id")), "name": c("employer", "name")})
for prefix, rank in (("prim", "primary"), ("sec", "secondary")):
    add("insurance_policies", "patient", {"source_id": concat(trim(c("patient", "patient_id")), k("-PRI-" if prefix == "prim" else "-SEC-"), trim(c("patient", f"{prefix}_employer_id"))),
        "patient_source_id": trim(c("patient", "patient_id")), "payer_source_id": trim(c("employer", "insurance_company_id")),
        "plan_source_id": trim(c("patient", f"{prefix}_employer_id")), "rank": k(rank),
        "subscriber_relationship": vm("relationship", c("patient", f"{prefix}_relationship")),
        "subscriber_source_id": trim(c("patient", f"{prefix}_responsible_id"))},
        where=nonblank(c("patient", f"{prefix}_employer_id")),
        joins=[{"table": "employer", "type": "inner", "on": [[f"patient.{prefix}_employer_id", "employer.employer_id"]]}])
F["insurance_policies.csv"]["sources"][0]["columns"]["status"] = case(
    [(eq(c("patient", "status"), k("I")), k("terminated"))], k("active"))
F["insurance_policies.csv"]["sources"][1]["columns"]["status"] = k("active")
add("insurance_policies", "insurance_claim", {
    "source_id": concat(trim(c("insurance_claim", "patient_id")), k("-PRI-"), trim(c("insurance_claim", "prim_employer_id"))),
    "patient_source_id": trim(c("insurance_claim", "patient_id")),
    "payer_source_id": trim(c("insurance_claim", "prim_insurance_company_id")),
    "plan_source_id": trim(c("insurance_claim", "prim_employer_id")), "rank": k("primary"),
    "subscriber_relationship": vm("relationship", c("insurance_claim", "prim_relationship")),
    "subscriber_source_id": trim(c("insurance_claim", "prim_responsible_id")), "status": k("terminated")},
    where=both(nonblank(c("insurance_claim", "prim_employer_id")),
               {"op": "ne", "args": [c("insurance_claim", "prim_employer_id"), c("patient", "prim_employer_id")]}),
    joins=[{"table": "patient", "type": "inner", "on": [["insurance_claim.patient_id", "patient.patient_id"]]}])
F["insurance_policies.csv"]["sources"][-1]["group_by"] = [c("insurance_claim", "patient_id"), c("insurance_claim", "prim_employer_id")]
add("fee_schedules", "fees", {"schedule_name": c("fee_schedule", "name"), "network_type": k("in_network"),
    "code": c("fees", "service_code"), "fee": money(c("fees", "fee"))},
    joins=[{"table": "fee_schedule", "type": "inner", "on": [["fees.fee_id", "fee_schedule.fee_id"]]}])
add("fee_schedules", "services", {"schedule_name": k("Office Fee Schedule"), "network_type": k("ucr"),
    "code": c("services", "service_code"), "fee": money(c("services", "fee"))})
appt_status = case([(eq(c("appointment", "arrival_status"), k("5")), k("cancelled")),
    (nonblank(c("appointment", "walkout_time")), k("completed")),
    (eq(c("appointment", "arrival_status"), k("4")), k("completed")),
    (eq(c("appointment", "confirmation_status"), k("1")), k("confirmed")),
    ({"op": "lt", "args": [c("appointment", "start_time"), k("2026-12-15")]}, k("no_show"))], k("scheduled"))
add("appointments", "appointment", {"source_id": trim(c("appointment", "appointment_id")),
    "location_source_id": k("1"), "patient_source_id": trim(c("appointment", "patient_id")),
    "start_at": clock(c("appointment", "start_time")), "end_at": clock(c("appointment", "end_time")),
    "operatory_source_id": trim(c("appointment", "location_id")), "status": appt_status,
    "block_label": case([(eq(c("appointment", "classification"), k("2")), c("appointment", "description"))], k(""))})
add("procedures", "existing_services", {"source_id": concat(trim(c("existing_services", "patient_id")), k("-"), c("existing_services", "line_number")),
    "patient_source_id": trim(c("existing_services", "patient_id")), "code": c("existing_services", "service_code"),
    "status": k("completed"), "fee": money(c("existing_services", "fee")),
    "service_date": date(c("existing_services", "date_completed")), "provider_source_id": trim(c("existing_services", "provider_id")),
    "tooth": c("existing_services", "tooth"), "surfaces": op("surfaces", c("existing_services", "surface"))})
add("procedures", "planned_services", {"source_id": concat(trim(c("planned_services", "patient_id")), k("-PLAN-"), c("planned_services", "line_number")),
    "patient_source_id": trim(c("planned_services", "patient_id")), "code": c("planned_services", "service_code"),
    "status": vm("plan_status", c("planned_services", "status")), "fee": money(c("planned_services", "fee")),
    "planned_date": date(c("planned_services", "date_planned")), "provider_source_id": trim(c("planned_services", "provider_id")),
    "tooth": c("planned_services", "tooth"), "surfaces": op("surfaces", c("planned_services", "surface"))})
# Eaglesoft: O open, D done/received; a done claim is paid when insurance paid, else closed.
paid = {"op": "gt", "args": [c("insurance_claim", "prim_total_paid"), k("0")]}
primary_status = case([(eq(c("insurance_claim", "prim_status"), k("O")), k("submitted")), (paid, k("paid"))], k("closed"))
add("claims", "insurance_claim", {"source_id": trim(c("insurance_claim", "claim_id")),
    "patient_source_id": trim(c("insurance_claim", "patient_id")),
    "policy_source_id": concat(trim(c("insurance_claim", "patient_id")), k("-PRI-"), trim(c("insurance_claim", "prim_employer_id"))),
    "status": primary_status, "service_date": date(c("insurance_claim", "date_created")),
    "total_amount": money(c("insurance_claim", "prim_submitted_total")),
    "paid_amount": money(c("insurance_claim", "prim_total_paid"))})
add("claims", "insurance_claim", {"source_id": concat(trim(c("insurance_claim", "claim_id")), k("-SEC")),
    "patient_source_id": trim(c("insurance_claim", "patient_id")),
    "policy_source_id": concat(trim(c("insurance_claim", "patient_id")), k("-SEC-"), trim(c("patient", "sec_employer_id"))),
    "status": k("paid"), "service_date": date(c("insurance_claim", "date_created")),
    "total_amount": money(c("insurance_claim", "sec_submitted_total")),
    "paid_amount": money(c("insurance_claim", "sec_total_paid")),
    "primary_claim_source_id": trim(c("insurance_claim", "claim_id"))},
    where=nonblank(c("insurance_claim", "sec_status")),
    joins=[{"table": "patient", "type": "inner", "on": [["insurance_claim.patient_id", "patient.patient_id"]]}])
add("claim_procedures", "transactions_header", {"source_id": trim(c("transactions_header", "tran_num")),
    "claim_source_id": trim(c("transactions_header", "claim_id")),
    "code": c("transactions_header", "service_code"),
    "fee": money(c("transactions_header", "fee")),
    "service_date": date(c("transactions_header", "tran_date"))},
    where=both(eq(c("transactions_header", "type"), k("S")), nonblank(c("transactions_header", "claim_id"))))
add("claim_procedures", "transactions_header", {"source_id": concat(trim(c("transactions_header", "claim_id")), k("-SEC-L1")),
    "claim_source_id": concat(trim(c("transactions_header", "claim_id")), k("-SEC")),
    "code": c("agg", "first_code"), "fee": money(c("insurance_claim", "sec_submitted_total")),
    "service_date": date(c("insurance_claim", "date_created"))},
    where=both(eq(c("transactions_header", "type"), k("S")), nonblank(c("insurance_claim", "sec_status"))),
    joins=[{"table": "insurance_claim", "type": "inner", "on": [["transactions_header.claim_id", "insurance_claim.claim_id"]]}])
F["claim_procedures.csv"]["sources"][-1]["group_by"] = [c("transactions_header", "claim_id")]
F["claim_procedures.csv"]["sources"][-1]["aggregates"] = [{"name": "first_code", "op": "first", "expr": c("transactions_header", "service_code")}]
add("ledger_transactions", "transactions_header", {"source_id": trim(c("transactions_header", "tran_num")),
    "patient_source_id": trim(c("transactions_detail", "patient_id")),
    "kind": vm("transaction_kind", c("transactions_header", "type")), "amount": money(c("transactions_header", "amount")),
    "posted_date": date(c("transactions_header", "date_entered")), "service_date": date(c("transactions_header", "tran_date")),
    "payment_method": k("other")},
    joins=[{"table": "transactions_detail", "type": "inner", "on": [["transactions_header.tran_num", "transactions_detail.tran_num"]]}])
add("clinical_notes", "operatory_notes", {"source_id": trim(c("operatory_notes", "note_id")),
    "patient_source_id": trim(c("operatory_notes", "patient_id")), "provider_source_id": trim(c("operatory_notes", "user_id")),
    "note_date": clock(c("operatory_notes", "date_entered")), "content": c("operatory_notes", "note"), "status": k("locked")},
    where=eq(c("operatory_notes", "note_type"), k("C")))
add("patient_notes", "operatory_notes", {"source_id": trim(c("operatory_notes", "note_id")),
    "patient_source_id": trim(c("operatory_notes", "patient_id")), "content": c("operatory_notes", "note")},
    where=eq(c("operatory_notes", "note_type"), k("A")))
add("medical_alerts", "patient_alerts", {"source_id": concat(trim(c("patient_alerts", "patient_id")), k("-A"), trim(c("patient_alerts", "alert_id"))),
    "patient_source_id": trim(c("patient_alerts", "patient_id")), "kind": k("condition"), "value": c("alert", "description")},
    joins=[{"table": "alert", "type": "inner", "on": [["patient_alerts.alert_id", "alert.alert_id"]]}])
add("recalls", "patient_recalls", {"source_id": concat(trim(c("patient_recalls", "patient_id")), k("-R"), trim(c("patient_recalls", "recall_id"))),
    "patient_source_id": trim(c("patient_recalls", "patient_id")), "type": k("prophy")})

MAPS = {"gender": {"values": {"M": "male", "F": "female"}, "default": "unknown"},
        "relationship": {"values": {"S": "self", "W": "spouse", "C": "child", "O": "other"}, "default": "other"},
        "plan_status": {"values": {"P": "proposed", "A": "accepted", "R": "declined"}, "default": "proposed"},
        "transaction_kind": {"values": {"S": "charge", "P": "patient_payment", "I": "insurance_payment", "W": "writeoff", "R": "refund",
                                        "C": "adjustment_collection", "A": "adjustment_collection", "D": "transfer"}, "default": "adjustment_collection"}}

mapping = {"schema_fingerprint": fingerprint(source_headers(SOURCE)), "source_system": "eaglesoft",
    "source_confidence": 1.0, "practice_name": "Rojan Testing Data", "ledger_mode": "full_history",
    "cutover_date": "2026-12-15", "extracted_at": "2026-12-15T18:00:00Z", "files": F, "value_maps": MAPS,
    "identification": {"system": "eaglesoft", "confidence": 1.0, "tables": []}}

if __name__ == "__main__":
    Path(__file__).with_name("eaglesoft_mapping.json").write_text(json.dumps(mapping, indent=2, ensure_ascii=False) + "\n")
