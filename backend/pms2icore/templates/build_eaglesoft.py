"""Build `eaglesoft.json`: the checked Eaglesoft → iCoreOS mapping.

Run `python -m pms2icore.templates.build_eaglesoft` after editing; tests check that the
JSON in the repo matches this file.

Every rule here follows iCoreOS's own Eaglesoft import
(`packages/backend/src/scripts/ingest-eaglesoft.ts`), named in the comments, so a
package built from it lands the way a direct Eaglesoft import would. The mapping reads
the Eaglesoft table and column names that import reads; a target whose columns are
missing from an export falls back to AI mapping for that target only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "icore_format/icoreos-data-schema/tools"))
from spec import BY_NAME  # noqa: E402

OUT = HERE / "eaglesoft.json"


# ---------------------------------------------------------------- expression helpers

def c(ref: str) -> dict:
    return {"col": ref}


def k(value: str) -> dict:
    return {"const": value}


def op(name: str, *args: dict, **extra) -> dict:
    return {"op": name, "args": list(args), **extra}


def t(ref: str) -> dict:
    return op("trim", c(ref))


def rownum(partition_by: list) -> dict:
    return {"op": "row_number", "partition_by": partition_by}


def up(ref: str) -> dict:
    return op("upper", op("trim", c(ref)))


def date(expr: dict) -> dict:
    return op("parse_date", expr, format="auto")


def stamp(expr: dict) -> dict:
    return op("parse_datetime", expr, format="auto")


def money(expr: dict) -> dict:
    return op("money", expr, negate=False, abs=False)


def cat(sep: str, *args: dict) -> dict:
    return op("concat", *args, sep=sep)


def vmap(name: str, expr: dict) -> dict:
    return {"op": "value_map", "map": name, "args": [expr]}


def case(*branches: tuple[dict, dict], default: dict | None = None) -> dict:
    return {"op": "case", "cases": [{"when": when, "then": then} for when, then in branches],
            "else": default or k("")}


def eq(a: dict, b: dict) -> dict:
    return {"op": "eq", "args": [a, b]}


def ne(a: dict, b: dict) -> dict:
    return {"op": "ne", "args": [a, b]}


def isin(a: dict, *values: str) -> dict:
    return {"op": "in", "args": [a, *[k(v) for v in values]]}


def gt(a: dict, b: dict) -> dict:
    return {"op": "gt", "args": [a, b]}


def lt(a: dict, b: dict) -> dict:
    return {"op": "lt", "args": [a, b]}


def blank(a: dict) -> dict:
    return {"op": "blank", "args": [a]}


def filled(a: dict) -> dict:
    return {"op": "not_blank", "args": [a]}


def both(*conditions: dict) -> dict:
    return {"op": "and", "args": list(conditions)}


def either(*conditions: dict) -> dict:
    return {"op": "or", "args": list(conditions)}


def matches(expr: dict, pattern: str) -> dict:
    """Case-insensitive text test, written as a non-blank regex capture."""
    return filled(op("regex_extract", op("lower", expr), pattern=f"({pattern})", group=1))


def day(expr: dict) -> dict:
    return op("substring", expr, start=0, length=10)


PATIENT_SINCE = op("coalesce", date(c("patient.date_entered")), date(c("patient.first_visit_date")))


def same_day(a: dict, b: dict) -> dict:
    return eq(day(a), day(b))


def join(table: str, *pairs: tuple[str, str], kind: str = "left") -> dict:
    return {"table": table, "type": kind, "on": [list(pair) for pair in pairs]}


def source(name: str, frm: str, target: str, columns: dict, *, joins=(), where=None, group_by=(), aggregates=(),
           reason: str) -> dict:
    fields = [field["name"] for field in BY_NAME[target[:-4]]["fields"]]
    unknown = set(columns) - set(fields)
    if unknown:
        raise SystemExit(f"{target}: unknown columns {sorted(unknown)}")
    return {"name": name, "from": frm, "joins": list(joins), "where": where, "group_by": list(group_by),
            "aggregates": [{"name": n, "op": o, "expr": e} for n, o, e in aggregates],
            "columns": {field: columns.get(field) for field in fields}, "file_paths": [], "reviews": [],
            "confidence": 1.0, "reason": reason}


FILES: dict[str, list[dict]] = {}


def target(name: str, *sources: dict) -> None:
    FILES[name] = list(sources)


# ------------------------------------------------------------------------ value maps

US_TIMEZONES = {
    "America/New_York": "CT DE DC FL GA ME MD MA MI NH NJ NY NC OH PA RI SC VT VA WV IN KY",
    "America/Chicago": "AL AR IL IA KS LA MN MS MO NE ND OK SD TN TX WI",
    "America/Denver": "CO MT NM UT WY ID", "America/Phoenix": "AZ", "America/Los_Angeles": "CA NV OR WA",
    "America/Anchorage": "AK", "Pacific/Honolulu": "HI", "America/Puerto_Rico": "PR",
}
VALUE_MAPS = {
    # esGender
    "es_gender": {"values": {"M": "male", "F": "female", "U": "unknown"}, "default": ""},
    # esMaritalStatus
    "es_marital": {"values": {"M": "married", "S": "single", "D": "divorced", "W": "widowed", "U": "unknown",
                              "X": "other"}, "default": ""},
    # eaglesoftPositionRole without a positions catalogue: 1 dentist, 2 hygienist, 3 assistant,
    # 4-6 office staff (imported as assistant, kind non_clinical_staff).
    "es_position_role": {"values": {"1": "dentist", "2": "hygienist", "3": "assistant", "4": "assistant",
                                    "5": "assistant", "6": "assistant"}, "default": ""},
    "es_position_kind": {"values": {"1": "clinician", "2": "clinician", "3": "clinician", "4": "non_clinical_staff",
                                    "5": "non_clinical_staff", "6": "non_clinical_staff"}, "default": ""},
    "es_specialty": {"values": {"GP": "general", "GEN": "general", "ENDO": "endodontics", "PERIO": "periodontics",
                                "PROS": "prosthodontics", "OS": "oral_surgery", "OMS": "oral_surgery",
                                "ORTHO": "orthodontics", "PEDO": "pediatric", "PED": "pediatric"}, "default": "other"},
    # planned_services.status
    "es_planned_status": {"values": {"P": "proposed", "A": "accepted", "R": "declined", "S": "scheduled",
                                     "D": "deferred", "C": "completed", "X": "voided"}, "default": ""},
    "us_state_timezone": {"values": {state: zone for zone, states in US_TIMEZONES.items() for state in states.split()},
                          "default": ""},
}
for value_map in VALUE_MAPS.values():
    value_map.update(confidence=1.0, reason="Fixed Eaglesoft code, as in iCoreOS's Eaglesoft import")

PRACTICE_SPECIFIC_NOTE = "From iCoreOS's Eaglesoft import rules."


# ------------------------------------------------------------------------ targets

target("locations.csv", source("practice", "practice", "locations.csv", {
    "source_id": t("practice.practice_id"),
    "name": op("coalesce", t("practice.name_1"), t("practice.name_2")),
    "timezone": vmap("us_state_timezone", up("practice.state")),
    "address_line1": t("practice.address_1"), "address_line2": t("practice.address_2"),
    "city": t("practice.city"), "state": up("practice.state"), "zip": t("practice.zipcode"),
    "phone": op("phone10", c("practice.phone_1")), "npi": t("practice.national_provider_id"),
}, reason="practice row = office"))

target("providers.csv", source("provider", "provider", "providers.csv", {
    "source_id": t("provider.provider_id"),
    "first_name": t("provider.first_name"), "last_name": t("provider.last_name"),
    "role": vmap("es_position_role", t("provider.position_id")),
    "kind": vmap("es_position_kind", t("provider.position_id")),
    "specialty": case((filled(c("provider.specialty")), vmap("es_specialty", up("provider.specialty")))),
    "npi": t("provider.national_prov_id"), "state_license": t("provider.license"),
    "license_state": op("regex_extract", up("provider.license"), pattern=r"^([A-Z]{2})[- ]", group=1),
    "email": t("provider.email"),
    # provider_on_insurance names the provider whose credentials go on claims.
    "billing_provider_source_id": case((both(filled(c("provider.provider_on_insurance")),
                                             ne(t("provider.provider_on_insurance"), t("provider.provider_id"))),
                                        t("provider.provider_on_insurance"))),
    "archived": case((eq(up("provider.status"), k("I")), k("true"))),
}, reason="provider table; role from position_id"))

target("operatories.csv", source("chairs", "chairs", "operatories.csv", {
    "source_id": t("chairs.chair_num"), "name": t("chairs.chair_name"),
    "sort_order": t("chairs.chair_num"), "active": k("true"),
}, reason="chairs table = operatories"))

# Eaglesoft has no guardian table and iCoreOS's Eaglesoft import creates no guardian
# links (the responsible party is the guarantor, above), so none are guessed here.
target("patient_guardians.csv")

PATIENT = "patient"
target("patients.csv", source("patient", "patient", "patients.csv", {
    "source_id": t("patient.patient_id"), "chart_number": t("patient.chart_id"),
    "first_name": t("patient.first_name"), "middle_name": t("patient.middle_initial"),
    "last_name": t("patient.last_name"), "preferred_name": t("patient.preferred_name"),
    "date_of_birth": date(c("patient.birth_date")),
    "gender": case((filled(c("patient.sex")), vmap("es_gender", up("patient.sex")))),
    "marital_status": case((filled(c("patient.marital_status")), vmap("es_marital", up("patient.marital_status")))),
    # esPatientStatus
    "patient_status": case((eq(up("patient.patient_status"), k("N")), k("non_patient")),
                           (eq(up("patient.death_indicator"), k("Y")), k("deceased")),
                           (eq(up("patient.status"), k("I")), k("inactive")), default=k("active")),
    "email": t("patient.email_address"),
    "phone_mobile": op("phone10", c("patient.cell_phone")), "phone_home": op("phone10", c("patient.home_phone")),
    "phone_work": op("phone10", c("patient.work_phone")),
    "address_line1": t("patient.address_1"), "address_line2": t("patient.address_2"),
    "city": t("patient.city"), "state": up("patient.state"), "zip": t("patient.zipcode"),
    # An opt-out only means something when there is a number or address to opt out of.
    "do_not_text": case((both(eq(up("patient.receives_sms"), k("N")), filled(c("patient.cell_phone"))), k("true"))),
    "do_not_email": case((both(eq(up("patient.receive_email"), k("N")), filled(c("patient.email_address"))), k("true"))),
    "preferred_provider_source_id": t("patient.preferred_dentist"),
    "preferred_hygienist_source_id": t("patient.preferred_hygienist"),
    "guarantor_source_id": op("coalesce", t("patient.responsible_party"), t("patient.patient_id")),
    # esGuarantorRelationship
    "guarantor_relationship": case(
        (either(blank(c("patient.responsible_party")), eq(t("patient.responsible_party"), t("patient.patient_id"))), k("self")),
        (both(eq(t("patient.prim_responsible_id"), t("patient.responsible_party")), eq(up("patient.prim_relationship"), k("W"))), k("spouse")),
        (both(eq(t("patient.prim_responsible_id"), t("patient.responsible_party")), eq(up("patient.prim_relationship"), k("C"))), k("child")),
        default=k("other")),
    "ssn": op("regex_extract", op("concat", c("patient.social_security"), sep=""), pattern=r"^\s*(\d{3}-?\d{2}-?\d{4})\s*$", group=1),
    # createdAt in iCoreOS's Eaglesoft import: date_entered, then first_visit_date. A date after
    # the import day (a new patient booked ahead) is not a "patient since" date.
    "first_visit_date": case((op("not", gt(day(PATIENT_SINCE), day(op("as_of")))), PATIENT_SINCE)),
    "notes": t("patient.notes"),
}, reason="patient table, rules from iCoreOS's Eaglesoft import"))

target("payers.csv", source("insurance_company", "insurance_company", "payers.csv", {
    "source_id": t("insurance_company.insurance_company_id"), "name": t("insurance_company.name"),
    "edi_payer_id": op("coalesce", t("insurance_company.electronic_claims_id"), t("insurance_company.neic_payer_id")),
    "payer_type": k("dental"), "phone": op("phone10", c("insurance_company.phone1")),
    "claim_submission_address": op("join_list", t("insurance_company.address_1"), t("insurance_company.city"),
                                   op("trim", cat(" ", up("insurance_company.state"), t("insurance_company.zipcode"))), sep=", "),
}, reason="insurance_company table = payers"))

target("insurance_plans.csv", source("employer", "employer", "insurance_plans.csv", {
    "source_id": t("employer.employer_id"), "payer_source_id": t("employer.insurance_company_id"),
    "name": op("join_list", t("employer.name"), t("insurance_company.name"), sep=" - "),
    "group_number": t("employer.group_number"), "employer_name": t("employer.name"),
    "fee_schedule_name": t("fee_schedule.name"),
    "annual_max": case((gt(c("employer.maximum_coverage"), k("0")), money(c("employer.maximum_coverage")))),
    "deductible": case((gt(c("employer.yearly_deductible"), k("0")), money(c("employer.yearly_deductible")))),
    "benefit_renewal_month": case((isin(t("employer.beginning_month"), *[str(m) for m in range(1, 13)]), t("employer.beginning_month"))),
}, joins=[join("insurance_company", ("employer.insurance_company_id", "insurance_company.insurance_company_id")),
          join("fee_schedule", ("employer.fee_schedule", "fee_schedule.fee_id"))],
   reason="Eaglesoft employer = the plan"))


def policy(rank: str, slot: str) -> dict:
    prefix = "prim" if slot == "PRI" else "sec"
    relationship = up(f"patient.{prefix}_relationship")
    # esPolicySubscriberRelationship
    rel = case((eq(relationship, k("S")), k("self")), (eq(relationship, k("W")), k("spouse")),
               (eq(relationship, k("C")), k("child")), (eq(relationship, k("O")), k("other")),
               (both(filled(c(f"patient.{prefix}_responsible_id")),
                     ne(t(f"patient.{prefix}_responsible_id"), t("patient.patient_id"))), k("other")),
               default=k("self"))
    return source(f"{rank} policy", "patient", "insurance_policies.csv", {
        "source_id": cat("-", t("patient.patient_id"), k(slot), t(f"patient.{prefix}_employer_id")),
        "patient_source_id": t("patient.patient_id"), "payer_source_id": t("employer.insurance_company_id"),
        "plan_source_id": t(f"patient.{prefix}_employer_id"), "rank": k(rank),
        "member_id": t(f"patient.{prefix}_member_id"), "group_number": t("employer.group_number"),
        "group_name": op("coalesce", t("employer.name"), t("employer.group_name")), "status": k("active"),
        "subscriber_relationship": rel,
        "subscriber_source_id": case((eq(rel, k("self")), k("")), default=t(f"patient.{prefix}_responsible_id")),
        "fee_schedule_name": t("fee_schedule.name"),
    }, joins=[join("employer", (f"patient.{prefix}_employer_id", "employer.employer_id")),
              join("fee_schedule", ("employer.fee_schedule", "fee_schedule.fee_id"))],
       where=filled(c(f"patient.{prefix}_employer_id")), reason=f"patient {prefix}_* columns")


# A plan that only appears on older claims is a past policy: keep it, terminated, so those
# claims still point at the policy they were billed to.
OLD_PLAN = both(filled(c("insurance_claim.prim_employer_id")),
                ne(t("insurance_claim.prim_employer_id"), t("patient.prim_employer_id")),
                ne(t("insurance_claim.prim_employer_id"), t("patient.sec_employer_id")))
OLD_REL = up("insurance_claim.prim_relationship")
OLD_REL_NAME = case((eq(OLD_REL, k("S")), k("self")), (eq(OLD_REL, k("W")), k("spouse")), (eq(OLD_REL, k("C")), k("child")),
                    (eq(OLD_REL, k("O")), k("other")),
                    (both(filled(c("insurance_claim.prim_responsible_id")),
                          ne(t("insurance_claim.prim_responsible_id"), t("insurance_claim.patient_id"))), k("other")),
                    default=k("self"))
target("insurance_policies.csv", policy("primary", "PRI"), policy("secondary", "SEC"),
       source("past policy", "insurance_claim", "insurance_policies.csv", {
           "source_id": cat("-", t("insurance_claim.patient_id"), k("PRI"), t("insurance_claim.prim_employer_id")),
           "patient_source_id": t("insurance_claim.patient_id"), "payer_source_id": t("employer.insurance_company_id"),
           "plan_source_id": t("insurance_claim.prim_employer_id"), "rank": k("primary"),
           "group_number": t("employer.group_number"),
           "group_name": op("coalesce", t("employer.name"), t("employer.group_name")), "status": k("terminated"),
           "subscriber_relationship": OLD_REL_NAME,
           "subscriber_source_id": case((eq(OLD_REL_NAME, k("self")), k("")), default=t("insurance_claim.prim_responsible_id")),
           "fee_schedule_name": t("fee_schedule.name"),
       }, joins=[join("patient", ("insurance_claim.patient_id", "patient.patient_id")),
                 join("employer", ("insurance_claim.prim_employer_id", "employer.employer_id")),
                 join("fee_schedule", ("employer.fee_schedule", "fee_schedule.fee_id"))],
          where=OLD_PLAN, group_by=[t("insurance_claim.patient_id"), t("insurance_claim.prim_employer_id")],
          reason="plans only billed on older claims"))

# cdtFor: a practice code bills as its ADA code when services names one.
def cdt(code_ref: str) -> dict:
    return op("coalesce", up("services.ada_code"), up(code_ref))


SERVICES = "services"
target("fee_schedules.csv",
    # Every Eaglesoft fee schedule is a payer/contract allowance (in_network) ...
    source("fees", "fees", "fee_schedules.csv", {
        "schedule_name": t("fee_schedule.name"), "network_type": k("in_network"), "code": cdt("fees.service_code"),
        "fee": money(c("fees.fee")), "description": t("services.description"),
    }, joins=[join("fee_schedule", ("fees.fee_id", "fee_schedule.fee_id"), kind="inner"),
              join("services", ("fees.service_code", "services.service_code"))],
       where=gt(c("fees.fee"), k("0")), reason="fees by fee_schedule, in network as in iCoreOS's Eaglesoft import"),
    # ... and the office's own prices (services.fee) are the "Office Fee Schedule" (ucr).
    source("office fees", "services", "fee_schedules.csv", {
        "schedule_name": k("Office Fee Schedule"), "network_type": k("ucr"), "code": cdt("services.service_code"),
        "fee": money(c("services.fee")), "description": t("services.description"),
    }, where=gt(c("services.fee"), k("0")), reason="services standard fee = office UCR"))

# esAppointmentStatus: walkout or arrival 4/3 completed, 5 cancelled, 2 checked in (completed when
# before the import day), past with no signal no_show, confirmation 1 confirmed, else scheduled.
APPT_START = stamp(c("appointment.start_time"))
APPT_STATUS = case(
    (filled(c("appointment.walkout_time")), k("completed")),
    (isin(t("appointment.arrival_status"), "4", "3"), k("completed")),
    (eq(t("appointment.arrival_status"), k("5")), k("cancelled")),
    (eq(t("appointment.arrival_status"), k("2")), case((lt(day(APPT_START), day(op("as_of"))), k("completed")), default=k("checked_in"))),
    (lt(APPT_START, op("as_of")), k("no_show")),
    (eq(t("appointment.confirmation_status"), k("1")), k("confirmed")),
    default=k("scheduled"))
BLOCK = eq(t("appointment.classification"), k("2"))
target("appointments.csv", source("appointment", "appointment", "appointments.csv", {
    "source_id": t("appointment.appointment_id"),
    "patient_source_id": case((BLOCK, k("")), default=t("appointment.patient_id")),
    # esApptProviders: primary = the earliest provider block (the hygienist on a recall);
    # resolveApptProviderId falls back to the patient's preferred dentist, then hygienist.
    "provider_source_id": case((BLOCK, op("regex_extract", c("agg.first_block"), pattern=r"\|(.+)$", group=1)),
                               default=op("coalesce", op("regex_extract", c("agg.first_block"), pattern=r"\|(.+)$", group=1),
                                          t("patient.preferred_dentist"), t("patient.preferred_hygienist"))),
    "hygienist_source_id": c("agg.hygienist"),
    "operatory_source_id": t("appointment.location_id"),
    "start_at": APPT_START, "end_at": stamp(c("appointment.end_time")),
    "status": case((BLOCK, k("scheduled")), default=APPT_STATUS),
    "cancellation_reason": case((eq(t("appointment.arrival_status"), k("5")), t("appointment.appointment_notes"))),
    "confirmed": case((eq(t("appointment.confirmation_status"), k("1")), k("true"))),
    "notes": case((either(BLOCK, eq(t("appointment.arrival_status"), k("5"))), k("")), default=t("appointment.appointment_notes")),
    "block_label": case((BLOCK, op("coalesce", t("appointment.description"), t("appointment.appointment_name"), k("Blocked")))),
    "primary_policy_source_id": case((both(op("not", BLOCK), filled(c("patient.prim_employer_id"))),
                                      cat("-", t("patient.patient_id"), k("PRI"), t("patient.prim_employer_id")))),
}, joins=[join("appointment_provider", ("appointment.appointment_id", "appointment_provider.appointment_id")),
          join("provider", ("appointment_provider.provider_id", "provider.provider_id")),
          join("patient", ("appointment.patient_id", "patient.patient_id"))],
   group_by=[t("appointment.appointment_id")],
   aggregates=[("hygienist", "max", case((eq(t("provider.position_id"), k("2")), t("provider.provider_id")))),
               ("first_block", "min", case((filled(c("provider.provider_id")),
                                            cat("|", stamp(c("appointment_provider.start_time")), t("provider.provider_id")))))],
   reason="appointment + appointment_provider; status per iCoreOS's Eaglesoft import"))

COMPLETED_APPT = either(filled(c("appointment.walkout_time")), isin(t("appointment.arrival_status"), "4", "3"))
PROC_ID = cat("-", t("existing_services.patient_id"), t("existing_services.line_number"))
target("procedures.csv",
    source("completed", "existing_services", "procedures.csv", {
        "source_id": PROC_ID, "patient_source_id": t("existing_services.patient_id"),
        "code": cdt("existing_services.service_code"), "description": t("existing_services.description"),
        "status": k("completed"), "provenance": k("performed_here"), "fee": money(c("existing_services.fee")),
        "tooth": op("tooth_universal", t("existing_services.tooth"), notation="universal"),
        "surfaces": op("surfaces", c("existing_services.surface")),
        "provider_source_id": t("existing_services.provider_id"),
        "appointment_source_id": c("agg.appointment"), "service_date": date(c("existing_services.date_completed")),
        "insurance_estimate": c("agg.estimate"),
    }, joins=[join("appointment", ("existing_services.patient_id", "appointment.patient_id")),
              join("transactions_header", ("existing_services.service_code", "transactions_header.service_code"),
                   ("existing_services.date_completed", "transactions_header.tran_date"),
                   ("existing_services.tooth", "transactions_header.tooth"),
                   ("existing_services.surface", "transactions_header.surface")),
              join("transactions_detail", ("transactions_header.tran_num", "transactions_detail.tran_num")),
              join("services", ("existing_services.service_code", "services.service_code"))],
       group_by=[t("existing_services.patient_id"), t("existing_services.line_number")],
       aggregates=[("appointment", "max", case((both(COMPLETED_APPT, same_day(c("appointment.start_time"), c("existing_services.date_completed"))),
                                                t("appointment.appointment_id")))),
                   ("estimate", "max", case((both(eq(t("transactions_detail.patient_id"), t("existing_services.patient_id")),
                                                  eq(up("transactions_header.type"), k("S")),
                                                  filled(c("transactions_header.est_primary"))),
                                             money(c("transactions_header.est_primary")))))],
       reason="existing_services; visit = same-day completed appointment; estimate from its charge"),
    source("planned", "planned_services", "procedures.csv", {
        "source_id": cat("-", t("planned_services.patient_id"), t("planned_services.line_number")),
        "patient_source_id": t("planned_services.patient_id"), "code": cdt("planned_services.service_code"),
        "description": t("planned_services.description"),
        "status": vmap("es_planned_status", up("planned_services.status")), "provenance": k("performed_here"),
        "fee": money(c("planned_services.fee")),
        "tooth": op("tooth_universal", t("planned_services.tooth"), notation="universal"),
        "surfaces": op("surfaces", c("planned_services.surface")),
        "provider_source_id": t("planned_services.provider_id"), "appointment_source_id": t("planned_services.appt_id"),
        "planned_date": date(c("planned_services.date_planned")),
        "priority": case((filled(c("planned_services.sequence")), t("planned_services.sequence"))),
        "note": t("planned_services.unusual_remarks"),
    }, joins=[join("services", ("planned_services.service_code", "services.service_code"))],
       reason="planned_services = treatment plan"))

# esClaimStatus with the claim's ledger: O/P open, D/C/R/E resolved (paid when insurance paid).
CLAIM_SERVICE_DAY = case((eq(c("agg.first_service"), k("9999-12-31")), date(c("insurance_claim.date_created"))),
                         default=date(c("agg.first_service")))


def claim_status(status_col: str, paid_col: str, sent_col: str) -> dict:
    code = up(status_col)
    paid = either(gt(c(paid_col), k("0.005")), gt(c("agg.insurance_paid"), k("0.005")))
    return case((isin(code, "O", "P"), k("submitted")),
                (isin(code, "D", "C", "R", "E"), case((paid, k("paid")), default=k("closed"))),
                (blank(c(sent_col)), case((paid, k("paid")), default=k("draft"))),
                (paid, k("paid")), default=k("submitted"))


CLAIM_JOINS = [join("transactions_header", ("insurance_claim.claim_id", "transactions_header.claim_id")),
               join("patient", ("insurance_claim.patient_id", "patient.patient_id")),
               join("provider", ("insurance_claim.provider_id", "provider.provider_id"))]
CLAIM_AGGREGATES = [
    ("first_service", "min", case((eq(up("transactions_header.type"), k("S")), date(c("transactions_header.tran_date"))), default=k("9999-12-31"))),
    ("insurance_paid", "sum", case((filled(c("transactions_header.paid_primary")), money(c("transactions_header.paid_primary"))), default=k("0"))),
]
target("claims.csv",
    source("primary claim", "insurance_claim", "claims.csv", {
        "source_id": t("insurance_claim.claim_id"), "patient_source_id": t("insurance_claim.patient_id"),
        "policy_source_id": case((filled(c("insurance_claim.prim_employer_id")),
                                  cat("-", t("insurance_claim.patient_id"), k("PRI"), t("insurance_claim.prim_employer_id"))),
                                 default=case((filled(c("patient.prim_employer_id")),
                                               cat("-", t("insurance_claim.patient_id"), k("PRI"), t("patient.prim_employer_id"))))),
        "status": claim_status("insurance_claim.prim_status", "insurance_claim.prim_total_paid", "insurance_claim.prim_date_sent"),
        "service_date": CLAIM_SERVICE_DAY,
        "submitted_at": stamp(c("insurance_claim.prim_date_sent")),
        "total_amount": money(op("coalesce", t("insurance_claim.submitted_total"), t("insurance_claim.prim_submitted_total"), k("0"))),
        "paid_amount": case((filled(c("insurance_claim.prim_total_paid")), money(c("insurance_claim.prim_total_paid")))),
        "rendering_provider_source_id": t("insurance_claim.provider_id"),
        "billing_provider_source_id": op("coalesce", t("provider.provider_on_insurance"), t("insurance_claim.provider_id")),
        "pms_claim_number": t("insurance_claim.claim_id"), "place_of_service": k("11"),
    }, joins=CLAIM_JOINS, group_by=[t("insurance_claim.claim_id")], aggregates=CLAIM_AGGREGATES,
       reason="insurance_claim primary side; service date from its charges"),
    source("secondary claim", "insurance_claim", "claims.csv", {
        "source_id": cat("-", t("insurance_claim.claim_id"), k("SEC")), "patient_source_id": t("insurance_claim.patient_id"),
        "policy_source_id": case((filled(c("patient.sec_employer_id")),
                                  cat("-", t("insurance_claim.patient_id"), k("SEC"), t("patient.sec_employer_id")))),
        "status": claim_status("insurance_claim.sec_status", "insurance_claim.sec_total_paid", "insurance_claim.sec_date_sent"),
        "service_date": CLAIM_SERVICE_DAY,
        "submitted_at": stamp(c("insurance_claim.sec_date_sent")),
        "total_amount": money(op("coalesce", t("insurance_claim.sec_submitted_total"), t("insurance_claim.submitted_total"), k("0"))),
        "paid_amount": case((filled(c("insurance_claim.sec_total_paid")), money(c("insurance_claim.sec_total_paid")))),
        "rendering_provider_source_id": t("insurance_claim.provider_id"),
        "billing_provider_source_id": op("coalesce", t("provider.provider_on_insurance"), t("insurance_claim.provider_id")),
        "primary_claim_source_id": t("insurance_claim.claim_id"), "place_of_service": k("11"),
    }, joins=CLAIM_JOINS, where=either(filled(c("insurance_claim.sec_status")), filled(c("insurance_claim.sec_date_sent"))),
       group_by=[t("insurance_claim.claim_id")],
       aggregates=[CLAIM_AGGREGATES[0], ("insurance_paid", "sum", case((filled(c("transactions_header.paid_secondary")),
                                                                         money(c("transactions_header.paid_secondary"))), default=k("0")))],
       reason="insurance_claim secondary side, as its own claim"))

LINE_JOINS = [join("insurance_claim", ("transactions_header.claim_id", "insurance_claim.claim_id"), kind="inner"),
              join("transactions_detail", ("transactions_header.tran_num", "transactions_detail.tran_num")),
              join("existing_services", ("transactions_detail.patient_id", "existing_services.patient_id"),
                   ("transactions_header.service_code", "existing_services.service_code"),
                   ("transactions_header.tran_date", "existing_services.date_completed"),
                   ("transactions_header.tooth", "existing_services.tooth"),
                   ("transactions_header.surface", "existing_services.surface")),
              join("services", ("transactions_header.service_code", "services.service_code"))]


def claim_line(rank: str) -> dict:
    claim_id = t("insurance_claim.claim_id") if rank == "primary" else cat("-", t("insurance_claim.claim_id"), k("SEC"))
    prefix = "primary" if rank == "primary" else "secondary"
    number = rownum([claim_id])
    where = both(eq(up("transactions_header.type"), k("S")),
                 *([] if rank == "primary" else [either(filled(c("insurance_claim.sec_status")), filled(c("insurance_claim.sec_date_sent")))]))
    return source(f"{rank} claim lines", "transactions_header", "claim_procedures.csv", {
        "source_id": cat("-", claim_id, number), "claim_source_id": claim_id,
        "procedure_source_id": case((filled(c("existing_services.line_number")),
                                     cat("-", t("existing_services.patient_id"), t("existing_services.line_number")))),
        "line_number": number, "code": cdt("transactions_header.service_code"),
        "description": op("coalesce", t("existing_services.description"), t("transactions_header.description")),
        "service_date": date(c("transactions_header.tran_date")),
        "tooth": op("tooth_universal", t("transactions_header.tooth"), notation="universal"),
        "surfaces": op("surfaces", c("transactions_header.surface")),
        "provider_source_id": t("transactions_detail.provider_id"),
        "fee": money(op("coalesce", t("transactions_header.fee"), t("transactions_header.amount"))),
        "insurance_estimate": case((filled(c(f"transactions_header.est_{prefix}")), money(c(f"transactions_header.est_{prefix}")))),
        "insurance_paid": case((filled(c(f"transactions_header.paid_{prefix}")), money(c(f"transactions_header.paid_{prefix}")))),
    }, joins=LINE_JOINS, where=where, reason="charges on the claim = its lines")


target("claim_procedures.csv", claim_line("primary"), claim_line("secondary"))

# esTransactionKind + esPaymentMethod (paytype description).
TYPE = up("transactions_header.type")
IMPACT = up("transactions_header.impacts")
PAYTYPE = c("paytype.description")
INSURANCE_PAYTYPE = matches(PAYTYPE, r"insur|\bins\b|\beob\b")
ADJ_KIND = case((eq(IMPACT, k("P")), k("adjustment_production")), (eq(IMPACT, k("C")), k("adjustment_collection")),
                (isin(IMPACT, "A", "D"), k("transfer")),
                default=case((eq(TYPE, k("C")), k("adjustment_collection")), default=k("adjustment_production")))
KIND = case(
    (isin(TYPE, "S", "F", "B"), k("charge")),
    (eq(TYPE, k("P")), case((INSURANCE_PAYTYPE, k("insurance_payment")), default=k("patient_payment"))),
    (eq(TYPE, k("I")), k("insurance_payment")),
    (eq(TYPE, k("W")), k("writeoff")),
    (eq(TYPE, k("R")), k("refund")),
    (both(isin(TYPE, "A", "D"), eq(IMPACT, k("C")), filled(c("transactions_header.paytype_id")),
          blank(c("transactions_header.adjustment_type"))),
     case((INSURANCE_PAYTYPE, k("insurance_payment")), default=k("patient_payment"))),
    (isin(TYPE, "C", "A", "D"), ADJ_KIND),
    (filled(c("transactions_header.paytype_id")), k("patient_payment")),
    (filled(c("transactions_header.adjustment_type")), case((eq(IMPACT, k("C")), k("adjustment_collection")), default=k("adjustment_production"))),
    default=k("charge"))
METHOD = case(
    (blank(PAYTYPE), k("")), (matches(PAYTYPE, "care ?credit"), k("carecredit")), (matches(PAYTYPE, "klarna"), k("klarna")),
    (matches(PAYTYPE, "affirm"), k("affirm")), (INSURANCE_PAYTYPE, k("insurance")),
    (matches(PAYTYPE, r"\beft\b|electronic|\bach\b|direct deposit|bill ?pay"), k("ach")), (matches(PAYTYPE, "cash"), k("cash")),
    (matches(PAYTYPE, "che(ck|que)|money ?order"), k("check")),
    (matches(PAYTYPE, r"visa|master|\bmc\b|discover|amex|american ?express|credit ?card|\bcc\b|debit"), k("card")),
    (matches(PAYTYPE, "sunbit"), k("sunbit")), (matches(PAYTYPE, "cherry"), k("cherry")), default=k("other"))
ADJ_LABEL = c("adjustment_type.description")
WRITEOFF_REASON = case(
    (matches(ADJ_LABEL, "ppo|contract|allow|write.?off|medicaid"), k("ppo_contractual")),
    (matches(ADJ_LABEL, "courtesy|discount|professional"), k("courtesy")), (matches(ADJ_LABEL, "bad debt|collection"), k("bad_debt")),
    (matches(ADJ_LABEL, "denial|denied"), k("denial")), (matches(ADJ_LABEL, "max"), k("benefit_max_met")),
    (matches(ADJ_LABEL, "late|timely"), k("late_filing")))
FOUND_PROC = filled(c("existing_services.line_number"))
# esInsurancePaymentRanks: paid toward the secondary and not the primary.
SECONDARY_PAYMENT = both(gt(op("abs", c("transactions_header.paid_secondary")), k("0")),
                         op("not", gt(op("abs", c("transactions_header.paid_primary")), k("0"))))
target("ledger_transactions.csv", source("transactions", "transactions_header", "ledger_transactions.csv", {
    # One row per transaction; a transaction split across patients or providers gets -2, -3, ...
    "source_id": op("join_list", t("transactions_header.tran_num"),
                    op("regex_extract", rownum([t("transactions_header.tran_num")]),
                       pattern=r"^([2-9]|\d\d+)$", group=1), sep="-"),
    "patient_source_id": t("transactions_detail.patient_id"), "kind": KIND,
    "amount": money(op("coalesce", t("transactions_detail.amount"), t("transactions_header.amount"))),
    "posted_date": date(c("transactions_header.tran_date")),
    "service_date": case((both(isin(TYPE, "S", "F", "B"), FOUND_PROC), date(c("existing_services.date_completed")))),
    "procedure_source_id": case((both(isin(TYPE, "S", "F", "B"), FOUND_PROC),
                                 cat("-", t("existing_services.patient_id"), t("existing_services.line_number")))),
    # A secondary insurance payment belongs to the secondary claim (built as <claim>-SEC).
    "claim_source_id": case((both(op("not", isin(TYPE, "S", "F", "B")), filled(c("insurance_claim.claim_id"))),
                             case((both(eq(KIND, k("insurance_payment")), SECONDARY_PAYMENT,
                                        either(filled(c("insurance_claim.sec_status")), filled(c("insurance_claim.sec_date_sent")))),
                                   cat("-", t("insurance_claim.claim_id"), k("SEC"))),
                                  default=t("insurance_claim.claim_id")))),
    "appointment_source_id": c("agg.appointment"),
    "provider_source_id": t("transactions_detail.provider_id"),
    "payment_method": METHOD,
    "insurance_payment_rank": case((eq(KIND, k("insurance_payment")),
                                    case((SECONDARY_PAYMENT, k("secondary")), default=k("primary")))),
    "writeoff_reason": case((eq(KIND, k("writeoff")), WRITEOFF_REASON)),
    "tooth": op("tooth_universal", t("transactions_header.tooth"), notation="universal"),
    "description": t("transactions_header.description"),
    "is_opening_balance": case((matches(op("concat", ADJ_LABEL, c("transactions_header.description"), sep=" "),
                                        "balance forward|beginning balance|previous system|conversion balance"), k("true"))),
}, joins=[join("transactions_detail", ("transactions_header.tran_num", "transactions_detail.tran_num"), kind="inner"),
          join("paytype", ("transactions_header.paytype_id", "paytype.paytype_id")),
          join("adjustment_type", ("transactions_header.adjustment_type", "adjustment_type.adjustment_type_id")),
          join("insurance_claim", ("transactions_header.claim_id", "insurance_claim.claim_id")),
          join("existing_services", ("transactions_detail.patient_id", "existing_services.patient_id"),
               ("transactions_header.service_code", "existing_services.service_code"),
               ("transactions_header.tran_date", "existing_services.date_completed"),
               ("transactions_header.tooth", "existing_services.tooth"),
               ("transactions_header.surface", "existing_services.surface")),
          join("appointment", ("transactions_detail.patient_id", "appointment.patient_id"))],
   group_by=[t("transactions_header.tran_num"), t("transactions_detail.patient_id"), t("transactions_detail.provider_id")],
   aggregates=[("appointment", "max", case((both(isin(TYPE, "S", "F", "B"), FOUND_PROC,
                                                 either(filled(c("appointment.walkout_time")), isin(t("appointment.arrival_status"), "4", "3")),
                                                 same_day(c("appointment.start_time"), c("transactions_header.tran_date"))),
                                            t("appointment.appointment_id"))))],
   reason="transactions_header + transactions_detail; kind and method per iCoreOS's Eaglesoft import"))

target("clinical_notes.csv", source("clinical notes", "operatory_notes", "clinical_notes.csv", {
    "source_id": t("operatory_notes.note_id"), "patient_source_id": t("operatory_notes.patient_id"),
    "provider_source_id": t("operatory_notes.user_id"),
    "note_date": stamp(c("operatory_notes.date_entered")), "service_date": date(c("operatory_notes.date_entered")),
    "note_type": k("progress"),
    "status": case((eq(up("operatory_notes.locked_eod"), k("Y")), k("locked")), default=k("signed")),
    "appointment_source_id": c("agg.appointment"), "procedure_source_ids": c("agg.procedures"),
    "tooth": op("tooth_universal", t("operatory_notes.tooth"), notation="universal"),
    "code": up("operatory_notes.service_code"), "content": t("operatory_notes.note"),
}, joins=[join("appointment", ("operatory_notes.patient_id", "appointment.patient_id")),
          join("existing_services", ("operatory_notes.patient_id", "existing_services.patient_id"))],
   where=eq(up("operatory_notes.note_type"), k("C")),
   group_by=[t("operatory_notes.note_id")],
   aggregates=[("appointment", "max", case((both(either(filled(c("appointment.walkout_time")), isin(t("appointment.arrival_status"), "4", "3")),
                                                 same_day(c("appointment.start_time"), c("operatory_notes.date_entered"))),
                                            t("appointment.appointment_id")))),
               ("procedures", "list", case((same_day(c("existing_services.date_completed"), c("operatory_notes.date_entered")),
                                            cat("-", t("existing_services.patient_id"), t("existing_services.line_number")))))],
   reason="operatory_notes type C = clinical notes; visit and procedures from the same day"))

target("patient_notes.csv", source("account notes", "operatory_notes", "patient_notes.csv", {
    "source_id": t("operatory_notes.note_id"), "patient_source_id": t("operatory_notes.patient_id"),
    "category": case((eq(up("operatory_notes.note_type"), k("A")), k("billing")), default=k("general")),
    "content": t("operatory_notes.note"), "created_at": stamp(c("operatory_notes.date_entered")),
    "author_name": op("trim", cat(" ", t("provider.first_name"), t("provider.last_name"))),
}, joins=[join("provider", ("operatory_notes.user_id", "provider.provider_id"))],
   where=both(filled(c("operatory_notes.note")), ne(up("operatory_notes.note_type"), k("C"))),
   reason="operatory_notes other than clinical = account notes"))

ALERT = c("alert.description")
target("medical_alerts.csv", source("patient alerts", "patient_alerts", "medical_alerts.csv", {
    "source_id": cat("-", t("patient_alerts.patient_id"), cat("", k("A"), t("patient_alerts.alert_id"))),
    "patient_source_id": t("patient_alerts.patient_id"),
    "kind": case((matches(ALERT, "allerg"), k("allergy")), (matches(ALERT, "premed|antibiotic prophylaxis"), k("premedication")),
                 (matches(ALERT, "medicat|thinner|warfarin|coumadin|eliquis|xarelto|plavix|bisphosphonate|insulin"), k("medication")),
                 (matches(ALERT, "precaution|latex|pregnan"), k("precaution")), default=k("condition")),
    "value": op("coalesce", op("regex_extract", ALERT, pattern=r"^[^-]+ - (.+)$", group=1), op("trim", ALERT)),
    "active": k("true"),
}, joins=[join("alert", ("patient_alerts.alert_id", "alert.alert_id"), kind="inner")],
   reason="patient_alerts + alert catalog"))

RECALL = c("recalls.description")
target("recalls.csv", source("patient recalls", "patient_recalls", "recalls.csv", {
    "source_id": cat("-", t("patient_recalls.patient_id"), cat("", k("R"), t("patient_recalls.recall_id"))),
    "patient_source_id": t("patient_recalls.patient_id"),
    "type": case((matches(RECALL, "perio"), k("perio_maint")), (matches(RECALL, "prophy|clean|recare|hyg"), k("prophy")),
                 (matches(RECALL, r"bite|\bbw"), k("bitewings")), (matches(RECALL, "pano|pan\\b"), k("pano")),
                 (matches(RECALL, r"fmx|full mouth"), k("fmx")), default=k("exam")),
    "interval_months": case((eq(up("patient_recalls.interval_type"), k("M")), t("patient_recalls.interval")),
                            (eq(up("patient_recalls.interval_type"), k("Y")), case((eq(t("patient_recalls.interval"), k("1")), k("12")),
                                                                                   (eq(t("patient_recalls.interval"), k("2")), k("24")),
                                                                                   (eq(t("patient_recalls.interval"), k("3")), k("36"))))),
    "interval_days": case((eq(up("patient_recalls.interval_type"), k("D")), t("patient_recalls.interval"))),
    "due_date": case((eq(up("patient_recalls.default_recall_yn"), k("Y")), date(c("patient.next_recall_date")))),
    "disabled": case((both(eq(up("patient.receive_recalls"), k("N")), eq(up("patient.status"), k("A"))), k("true"))),
}, joins=[join("recalls", ("patient_recalls.recall_id", "recalls.recall_id"), kind="inner"),
          join("patient", ("patient_recalls.patient_id", "patient.patient_id"))],
   where=op("not", eq(up("patient.death_indicator"), k("Y"))),
   reason="patient_recalls + recalls catalog"))


def build() -> dict:
    return {"source_system": "eaglesoft", "template": "eaglesoft", "template_version": 1,
            "files": {name: {"target": name, "sources": sources, "unmapped_required": [],
                             "notes": "Checked Eaglesoft mapping (pms2icore/templates/build_eaglesoft.py)"}
                      for name, sources in FILES.items()},
            "value_maps": VALUE_MAPS}


def render() -> str:
    return json.dumps(build(), indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    OUT.write_text(render())
    print(f"Wrote {OUT}")
