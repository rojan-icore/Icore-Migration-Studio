"""Rojan Testing Data: a synthetic 100-patient dental practice, written two ways.

  1. eaglesoft-export/db/*.csv  Eaglesoft (Patterson, PPM schema) table dump,
                                with the table and column names iCoreOS's own
                                Eaglesoft importer reads.
  2. icoreos-package/<id>/      the same practice in the iCoreOS Import Package
                                format: what a correct converter should produce.

Everything is invented: people, addresses, phones (555-01xx), emails
(example.com), SSNs (9xx area, never issued), insurers and IDs.

Usage: python3 make_rojan_testing_data.py <out dir> <icoreos-data-schema dir> <provider.csv fixture>
"""
import csv
import hashlib
import json
import random
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

OUT = Path(sys.argv[1])
SPEC = Path(sys.argv[2])
PROVIDER_FIXTURE = Path(sys.argv[3])
sys.path.insert(0, str(SPEC / "tools"))
from spec import ENTITIES  # noqa: E402

R = random.Random(20261215)
TODAY = date(2026, 12, 15)
HISTORY_START = date(2025, 1, 6)
PKG_ID = "rojan-testing-data-2026-12-15"
LOC = "1"
TZ = "America/Chicago"

# ───────────────────────────── reference data ─────────────────────────────
# code: (description, UCR fee, category) — category drives coverage %.
CODES = {
    "D0120": ("Periodic oral evaluation", 65, "prev"),
    "D0140": ("Limited oral evaluation - problem focused", 85, "prev"),
    "D0150": ("Comprehensive oral evaluation", 110, "prev"),
    "D0180": ("Comprehensive periodontal evaluation", 120, "prev"),
    "D0210": ("Intraoral - complete series of radiographic images", 165, "prev"),
    "D0220": ("Intraoral - periapical first image", 35, "prev"),
    "D0274": ("Bitewings - four images", 75, "prev"),
    "D0330": ("Panoramic radiographic image", 120, "prev"),
    "D1110": ("Prophylaxis - adult", 120, "prev"),
    "D1120": ("Prophylaxis - child", 85, "prev"),
    "D1206": ("Topical application of fluoride varnish", 45, "prev"),
    "D1351": ("Sealant - per tooth", 55, "prev"),
    "D2150": ("Amalgam - two surfaces, primary or permanent", 180, "basic"),
    "D2330": ("Resin-based composite - one surface, anterior", 165, "basic"),
    "D2391": ("Resin-based composite - one surface, posterior", 175, "basic"),
    "D2392": ("Resin-based composite - two surfaces, posterior", 210, "basic"),
    "D2393": ("Resin-based composite - three surfaces, posterior", 255, "basic"),
    "D2740": ("Crown - porcelain/ceramic", 1250, "major"),
    "D2950": ("Core buildup, including any pins when required", 285, "major"),
    "D3330": ("Endodontic therapy, molar tooth", 1150, "major"),
    "D4341": ("Periodontal scaling and root planing - four or more teeth per quadrant", 255, "basic"),
    "D4910": ("Periodontal maintenance", 145, "basic"),
    "D6010": ("Surgical placement of implant body: endosteal implant", 2200, "major"),
    "D6065": ("Implant supported porcelain/ceramic crown", 1550, "major"),
    "D6240": ("Pontic - porcelain fused to high noble metal", 1150, "major"),
    "D6750": ("Retainer crown - porcelain fused to high noble metal", 1150, "major"),
    "D7140": ("Extraction, erupted tooth or exposed root", 195, "basic"),
    "D7210": ("Extraction, erupted tooth requiring removal of bone", 325, "basic"),
    "D9110": ("Palliative treatment of dental pain - per visit", 95, "basic"),
    # Practice-specific (non-CDT) codes: must appear in the fee schedule.
    "WHITEN": ("In-office whitening (practice code)", 450, "none"),
    "NOSHOW": ("Missed appointment fee (practice code)", 50, "none"),
}
COVERAGE = {"prev": 100, "basic": 80, "major": 50, "none": 0}

PROVIDERS = [
    dict(id="DR1", first="Avery", last="Lindqvist", role="dentist_owner", pos=1, npi="1234567893", color="#2563eb", license="TX-41022"),
    dict(id="DR2", first="Mateo", last="Reyes", role="dentist", pos=1, npi="1588667638", color="#7c3aed", license="TX-52817"),
    dict(id="HY1", first="Priya", last="Natarajan", role="hygienist", pos=2, npi="1306849450", color="#16a34a", license="TX-RDH-9031"),
    dict(id="HY2", first="Jordan", last="Blake", role="hygienist", pos=2, npi="1497758544", color="#0891b2", license="TX-RDH-9177"),
    dict(id="AS1", first="Casey", last="Morgan", role="assistant", pos=3, npi="", color="#d97706", license=""),
]
PROVIDER_POS = {x["id"]: x["pos"] for x in PROVIDERS}
CHAIRS = [("1", "OP 1 - Dr", "DR1"), ("2", "OP 2 - Dr", "DR2"), ("3", "HYG 1", "HY1"), ("4", "HYG 2", "HY2")]
CHAIR_OF = {"DR1": "1", "DR2": "2", "HY1": "3", "HY2": "4"}

PAYERS = {  # Eaglesoft insurance_company
    1: dict(name="Bluebonnet Dental PPO", edi="BBD01", phone="5125550190", addr="PO Box 1001", city="Austin", zip="78701"),
    2: dict(name="Lone Star Dental Mutual", edi="LSD02", phone="5125550191", addr="PO Box 2002", city="Dallas", zip="75201"),
    3: dict(name="Pecan Valley Indemnity", edi="PVI03", phone="5125550192", addr="PO Box 3003", city="San Antonio", zip="78205"),
    4: dict(name="Texas Kids Dental Medicaid (Synthetic)", edi="TKM04", phone="5125550193", addr="PO Box 4004", city="Austin", zip="78701"),
}
# Eaglesoft employer = the plan. key: (payer, group no, group name, plan type, network, fee schedule, max, deductible)
PLANS = {
    1: dict(payer=1, employer="Acme Logistics", group="G1001", plan_type="ppo", network="in_network", fee_id=2, max=1500, ded=50),
    2: dict(payer=1, employer="Hill Country Schools", group="G2002", plan_type="ppo", network="in_network", fee_id=2, max=2000, ded=50),
    3: dict(payer=2, employer="Riverbend Hospital", group="G3003", plan_type="ppo", network="out_of_network", fee_id=1, max=1500, ded=75),
    4: dict(payer=3, employer="Self-employed (individual)", group="IND-44", plan_type="indemnity", network="out_of_network", fee_id=1, max=1000, ded=100),
    5: dict(payer=4, employer="Texas Kids Medicaid", group="MCD", plan_type="medicaid", network="in_network", fee_id=3, max=0, ded=0),
}
FEE_SCHEDULES = {1: ("UCR", "ucr", 1.0), 2: ("Bluebonnet PPO", "in_network", 0.72), 3: ("Medicaid", "in_network", 0.6)}
UCR_ID = 1  # the office's own prices: services.fee in Eaglesoft, not a fee_schedule row
OFFICE_FEE_SCHEDULE = "Office Fee Schedule"  # iCoreOS's name for the imported office UCR

PAYTYPES = {1: "Cash", 2: "Check", 3: "Visa/MC", 4: "CareCredit", 5: "Insurance Check", 6: "Refund Check"}
METHOD = {1: "cash", 2: "check", 3: "card", 4: "carecredit"}
ADJ_TYPES = {1: "PPO Write-off", 2: "Medicaid Write-off", 3: "Courtesy Discount", 4: "Balance Forward", 5: "Patient Refund"}
ALERTS = {  # alert_id: (description, package kind, severity)
    1: ("Allergy - Penicillin", "allergy", "high"),
    2: ("Allergy - Latex", "allergy", "high"),
    3: ("Premedicate - artificial heart valve", "premedication", "severe"),
    4: ("Diabetes Type 2", "condition", "moderate"),
    5: ("Blood thinner - Warfarin", "medication", "high"),
    6: ("High blood pressure", "condition", "moderate"),
    7: ("Allergy - Codeine", "allergy", "moderate"),
}
RECALLS = {1: ("Prophy", "prophy", 6), 2: ("Perio Maint", "perio_maint", 3), 3: ("Bitewings", "bitewings", 12), 4: ("Pano", "pano", 36)}

TOWNS = [("Round Rock", "78664"), ("Pflugerville", "78660"), ("Austin", "78704"), ("Georgetown", "78626"), ("Cedar Park", "78613"), ("Hutto", "78634")]
STREETS = ["Maple Ave", "Oak Hollow Dr", "Cypress Bend", "Bluebonnet Ln", "Pecan St", "Mesquite Trl", "Limestone Ct", "Riverstone Way", "Sunfield Pkwy", "Granite Rd"]
FIRST_M = ["James", "Michael", "David", "Daniel", "Ethan", "Lucas", "Noah", "Liam", "Owen", "Caleb", "Henry", "Samuel", "Isaac", "Wyatt", "Leo", "Elijah"]
FIRST_F = ["Emma", "Olivia", "Ava", "Sophia", "Mia", "Harper", "Ella", "Grace", "Chloe", "Nora", "Lily", "Zoe", "Hannah", "Aria", "Layla", "Ruby"]
LAST = ["Carter", "Bennett", "Hughes", "Foster", "Patel", "Kim", "Ramirez", "Whitaker", "Sullivan", "Okafor", "Lindgren", "Tran", "Delgado", "Brooks", "Hayes", "Nakamura", "Morales", "Fischer", "Shah", "Coleman"]

# ───────────────────────────── the model ─────────────────────────────
people = []           # every patient row (patients + non-patient guarantors)
by_id = {}
next_pid = [1001]
next_np = [2001]
cases = {}            # patient id -> list of case labels


def phone():
    return "512555" + f"{R.randint(100, 199):04d}"


def entered_on(p):
    """Eaglesoft's date_entered; iCoreOS's import uses it (then first_visit_date) as the patient-since date."""
    return p["first_visit"] or date(2020, 1, 1)


def person(first, last, dob, sex, *, guarantor=None, rel="self", non_patient=False, **kw):
    pid = str(next_np[0] if non_patient else next_pid[0])
    if non_patient:
        next_np[0] += 1
    else:
        next_pid[0] += 1
    town, zipc = kw.pop("town", None) or R.choice(TOWNS)
    p = dict(id=pid, first=first, last=last, middle=kw.pop("middle", ""), preferred=kw.pop("preferred", ""),
             dob=dob, sex=sex, marital=kw.pop("marital", ""), status=kw.pop("status", "A"),
             deceased=kw.pop("deceased", False), non_patient=non_patient,
             email=kw.pop("email", f"{first}.{last}".lower().replace(" ", "").replace("'", "") + "@example.com"),
             cell=kw.pop("cell", phone()), home=kw.pop("home", ""), work=kw.pop("work", ""),
             addr=kw.pop("addr", f"{R.randint(100, 9899)} {R.choice(STREETS)}"), addr2=kw.pop("addr2", ""),
             city=town, zip=zipc, lang=kw.pop("lang", ""), channel=kw.pop("channel", ""),
             dnt=kw.pop("dnt", False), dnc=kw.pop("dnc", False), dne=kw.pop("dne", False),
             guarantor=guarantor or pid, grel=rel, pref_dentist=kw.pop("dentist", R.choice(["DR1", "DR1", "DR2"])),
             pref_hyg=kw.pop("hyg", R.choice(["HY1", "HY2"])), ssn=kw.pop("ssn", ""),
             first_visit=kw.pop("first_visit", None), notes=kw.pop("notes", ""), chart=kw.pop("chart", None),
             ins=[], alerts=kw.pop("alerts", []), recalls=kw.pop("recalls", None), visits=[], planned=[],
             conditions=kw.pop("conditions", []), pay=kw.pop("pay", "at_visit"), claim_override=kw.pop("claim", None),
             no_history=kw.pop("no_history", False), perio=kw.pop("perio", False), future=kw.pop("future", True),
             emergency=kw.pop("emergency", None), referral=kw.pop("referral", ""))
    assert not kw, kw
    if p["chart"] is None:
        p["chart"] = pid
    if p["first_visit"] is None and not non_patient:
        p["first_visit"] = date(R.randint(2012, 2024), R.randint(1, 12), R.randint(1, 28))
    people.append(p)
    by_id[pid] = p
    cases[pid] = []
    return p


def tag(p, *labels):
    cases[p["id"]].extend(labels)


def insure(p, plan, rank="primary", subscriber=None, rel="self", member=None, effective=date(2022, 1, 1), terminated=None):
    sub = subscriber or p
    p["ins"].append(dict(plan=plan, rank=rank, subscriber=sub["id"], rel=rel,
                         member=member or f"{PAYERS[PLANS[plan]['payer']]['edi'][:3]}{R.randint(10000000, 99999999)}",
                         effective=effective, terminated=terminated))


def age(p, on=TODAY):
    d = p["dob"]
    return on.year - d.year - ((on.month, on.day) < (d.month, d.day)) if d else 40


def dob(years, month=None, day=None):
    return date(TODAY.year - years, month or R.randint(1, 12), day or R.randint(1, 28))


# ── Scripted households: each one is a named test case ──
# 1. Dual coverage family: dad PPO, mom own PPO + dad's as secondary, kids on both.
dad = person("Marcus", "Whitfield", dob(44, 3, 9), "M", marital="M", town=("Round Rock", "78664"), addr="2100 Maple Ave",
             ssn="900481234", dentist="DR1", hyg="HY1")
mom = person("Elena", "Whitfield", dob(42, 7, 21), "F", marital="M", guarantor=dad["id"], rel="spouse",
             town=("Round Rock", "78664"), addr="2100 Maple Ave", ssn="900481235", hyg="HY1", alerts=[1])
kid1 = person("Noah", "Whitfield", dob(12, 5, 2), "M", guarantor=dad["id"], rel="child", town=("Round Rock", "78664"),
              addr="2100 Maple Ave", email="", cell="", hyg="HY1")
kid2 = person("Lily", "Whitfield", dob(6, 11, 14), "F", guarantor=dad["id"], rel="child", town=("Round Rock", "78664"),
              addr="2100 Maple Ave", email="", cell="", hyg="HY1")
insure(dad, 1); insure(dad, 3, "secondary", mom, "spouse")
insure(mom, 3); insure(mom, 1, "secondary", dad, "spouse")
for k in (kid1, kid2):
    insure(k, 1, "primary", dad, "child"); insure(k, 3, "secondary", mom, "child")
tag(dad, "Guarantor of a family of 4", "Primary PPO + secondary through spouse (dual coverage)", "Secondary claims")
tag(mom, "Own PPO primary + spouse's PPO secondary", "Penicillin allergy")
tag(kid1, "Child on both parents' plans", "No own email/phone (contact via guarantor)", "Sealants")
tag(kid2, "Young child: primary teeth (letters A–T)", "Fluoride varnish", "Guardian links to both parents")

# 2. Self-pay family that pays with CareCredit; one has a credit balance.
sp1 = person("Grace", "Okafor", dob(38), "F", marital="D", pay="carecredit", dentist="DR2")
sp2 = person("Isaac", "Okafor", dob(15), "M", guarantor=sp1["id"], rel="child", email="", pay="carecredit")
tag(sp1, "Self-pay (no insurance)", "Pays with CareCredit", "Divorced single parent guarantor")
tag(sp2, "Self-pay child; guarantor is parent")

# 3. Credit balance: overpaid and never refunded.
cr = person("Hannah", "Lindgren", dob(29), "F", marital="S", pay="overpay")
tag(cr, "Credit balance (overpaid, money on account)")

# 4. Overpaid then refunded.
rf = person("Owen", "Delgado", dob(51), "M", marital="M", pay="overpay_refund")
insure(rf, 2)
tag(rf, "Overpayment refunded by check (refund ledger line)")

# 5. Old unpaid balance (collections-style).
bal = person("Wyatt", "Coleman", dob(33), "M", marital="S", pay="never", status="A", cell=phone())
insure(bal, 4)
tag(bal, "Unpaid balance over 120 days", "Indemnity plan, out of network (no write-off)")

# 6. Medicaid child whose guardian is a non-patient (not a patient herself).
np_mom = person("Rosa", "Morales", dob(31), "F", non_patient=True, marital="S", lang="spanish", channel="phone")
mcd = person("Mateo", "Morales", dob(8, 2, 17), "M", guarantor=np_mom["id"], rel="child", email="", cell="",
             lang="spanish", channel="phone")
insure(mcd, 5, "primary", np_mom, "child")
tag(np_mom, "NON-PATIENT guarantor / guardian (patient_status non_patient)", "Spanish speaker, prefers phone")
tag(mcd, "Medicaid child", "Guarantor and subscriber is a non-patient", "Medicaid write-offs")

# 7. Deceased patient.
dec = person("Harold", "Fischer", dob(91, 1, 30), "M", marital="W", deceased=True, status="I", future=False,
             alerts=[5, 6], email="", work="")
insure(dec, 3, terminated=date(2026, 6, 30))
tag(dec, "DECEASED patient (no future appointments)", "Widowed, age 90+", "Terminated insurance", "Blood thinner + high BP alerts")

# 8. Inactive patient, last seen years ago.
ina = person("Chloe", "Brooks", dob(27), "F", status="I", no_history=True, future=False, first_visit=date(2019, 4, 2))
tag(ina, "INACTIVE patient (no visits since 2019)", "Opening balance carried from old system")

# 9. Terminated insurance, then new insurance.
sw = person("Daniel", "Hayes", dob(47), "M", marital="M")
insure(sw, 3, terminated=date(2025, 12, 31), effective=date(2020, 1, 1))
insure(sw, 2, effective=date(2026, 1, 1))
tag(sw, "Changed insurance: old plan terminated 2025-12-31, new plan from 2026-01-01", "Claims on both plans")

# 10. Missing date of birth.
nodob = person("Zoe", "Nakamura", None, "F", future=True)
tag(nodob, "MISSING date of birth (warning case)")

# 11. Name edge cases.
ob = person("Seán", "O'Brien", dob(36), "M", middle="P", email="sean.obrien@example.com")
gl = person("María José", "García-López", dob(41), "F", lang="spanish", preferred="Majo", email="mj.garcialopez@example.com")
ng = person("Thảo", "Nguyễn", dob(26), "F", lang="vietnamese", email="thao.nguyen@example.com")
lo = person("Alexandria Penelope", "Vanderbilt-Montgomery-Ashworth", dob(58), "F", email="apvma@example.com")
bob = person("Robert", "Kim", dob(63), "M", preferred="Bob", marital="M")
tag(ob, "Apostrophe in last name + accented first name", "Middle initial")
tag(gl, "Accents + hyphenated surname", "Preferred name 'Majo'", "Spanish speaker")
tag(ng, "Vietnamese diacritics (UTF-8)", "Vietnamese speaker")
tag(lo, "Very long first and last name")
tag(bob, "Preferred name differs from legal name (Robert → Bob)")

# 12. Contact preferences.
dnt = person("Ella", "Sullivan", dob(45), "F", dnt=True, channel="email")
noc = person("Samuel", "Tran", dob(52), "M", email="", cell="", home="", work="", addr="", dnc=True)
tag(dnt, "Do-not-text; prefers email")
tag(noc, "No contact info at all (no phone, email or address)", "Do-not-call")

# 13. Look-alike patients (same name, different DOB).
mj1 = person("Michael", "Johnson", date(1980, 4, 12), "M")
mj2 = person("Michael", "Johnson", date(1992, 9, 3), "M")
tag(mj1, "Same name as another patient (Michael Johnson, born 1980)")
tag(mj2, "Same name as another patient (Michael Johnson, born 1992)")

# 14. Very old and very young.
old = person("Dorothy", "Hughes", date(1930, 2, 14), "F", marital="W", alerts=[3, 4], email="")
tod = person("Aria", "Patel", dob(2, 8, 8), "F", guarantor=None, email="")
tod_mom = person("Nina", "Patel", dob(34), "F", marital="M")
tod["guarantor"], tod["grel"] = tod_mom["id"], "child"
tag(old, "Age 96 (born 1930)", "Premedication required (heart valve)", "Diabetes")
tag(tod, "Toddler, age 2: first visit, primary teeth")
tag(tod_mom, "Parent/guarantor of toddler")

# 15. Perio patients: SRP then perio maintenance every 3 months, with perio charting.
pe1 = person("Victor", "Shah", dob(57), "M", perio=True, alerts=[4], hyg="HY2")
pe2 = person("Linda", "Carter", dob(64), "F", perio=True, hyg="HY2")
insure(pe1, 2); insure(pe2, 1)
tag(pe1, "Periodontal patient: SRP 4 quadrants, then perio maintenance", "3-month perio recall", "Perio charting", "Diabetic")
tag(pe2, "Periodontal patient on perio maintenance", "Perio charting")

# 16. Big restorative cases.
cr1 = person("Ethan", "Foster", dob(49), "M", dentist="DR1")
insure(cr1, 1)
tag(cr1, "Root canal + build-up + crown on tooth 19 (major, 50%)", "Planned 3-unit bridge 3–5 (teeth 3|4|5)")
imp = person("Ruby", "Ramirez", dob(61), "F", dentist="DR2", conditions=[("30", "missing")])
insure(imp, 3)
tag(imp, "Implant case: tooth 30 extracted, implant + implant crown", "Out-of-network PPO")

# 17. Claim outcomes.
den = person("Leo", "Bennett", dob(39), "M", claim="denied")
insure(den, 1)
tag(den, "DENIED claim (frequency limit); patient billed in full")
par = person("Nora", "Whitaker", dob(44), "F", claim="partial")
insure(par, 2)
tag(par, "PARTIALLY paid claim (payer paid less than estimate)")
pend = person("Henry", "Sullivan", dob(35), "M", claim="pending")
insure(pend, 1)
tag(pend, "Claims still pending (sent, no payment yet)")

# 18. Cosmetic + practice-specific codes.
cos = person("Sophia", "Kim", dob(28), "F")
insure(cos, 1)
tag(cos, "Practice code WHITEN (not insurance-billable, not CDT)")
ns = person("Caleb", "Hayes", dob(24), "M", pay="never")
tag(ns, "NO-SHOW appointments + practice code NOSHOW fee", "Cancelled appointment with reason")

# 19. Allergies & medical alerts.
al = person("Mia", "Foster", dob(31), "F", alerts=[2, 7])
insure(al, 2)
tag(al, "Latex + codeine allergies")

# 20. Multi-line, comma and quote-filled notes (CSV quoting test).
nt = person("Liam", "Bennett", dob(40), "M",
            notes='Prefers early morning appts.\nAnxious patient — offer nitrous, "headphones" help.\nWife, Sarah, schedules for him.')
insure(nt, 2)
tag(nt, "Patient memo with line breaks, commas and double quotes (CSV quoting)")

# 21. Blank chart number (iCoreOS assigns one).
bc = person("Aria", "Coleman", dob(22), "F", chart="")
tag(bc, "BLANK chart number (iCoreOS assigns the next one)")

# 22. Brand-new patient: only a future appointment, no history.
newp = person("Isabella", "Reyes", dob(30), "F", no_history=True, first_visit=TODAY + timedelta(days=9))
tag(newp, "NEW patient: future first visit only, no history")

# 23. Declined + accepted + proposed treatment.
tx = person("Owen", "Tran", dob(46), "M")
insure(tx, 1)
tag(tx, "Treatment plan with proposed, accepted and declined items")

# 24. Referral source & emergency contact.
rfp = person("Harper", "Delgado", dob(37), "F", referral="Google search", emergency=("Mark Delgado", "Husband"))
tag(rfp, "Referral source + emergency contact")

# 25. Emergency (limited exam + palliative) visit only.
emg = person("David", "Okafor", dob(42), "M", pay="card_late")
tag(emg, "Emergency visit: limited exam, PA x-ray, palliative", "Paid by card 45 days later")

# ── Generic households to reach 100 patients ──
while next_pid[0] < 1101:
    kind = R.choices(["couple_kids", "single", "parent_kid", "retired"], [3, 4, 2, 2])[0]
    last = R.choice(LAST)
    town = R.choice(TOWNS)
    addr = f"{R.randint(100, 9899)} {R.choice(STREETS)}"
    plan = R.choices([None, 1, 2, 3, 4], [3, 4, 3, 2, 1])[0]
    if kind in ("couple_kids", "retired"):
        a = person(R.choice(FIRST_M), last, dob(R.randint(66, 82) if kind == "retired" else R.randint(30, 55)), "M",
                   marital="M", town=town, addr=addr)
        if next_pid[0] >= 1101:
            if plan: insure(a, plan)
            tag(a, "Generic adult" + (" (insured)" if plan else " (self-pay)"))
            break
        b = person(R.choice(FIRST_F), last, dob(age(a) - R.randint(-3, 4)), "F", marital="M", guarantor=a["id"],
                   rel="spouse", town=town, addr=addr)
        if plan:
            insure(a, plan); insure(b, plan, "primary", a, "spouse")
        tag(a, "Generic household head" + (f" on plan {plan}" if plan else " (self-pay)"))
        tag(b, "Generic spouse on household head's plan" if plan else "Generic spouse (self-pay)")
        if kind == "couple_kids":
            for _ in range(R.randint(1, 3)):
                if next_pid[0] >= 1101:
                    break
                sex = R.choice("MF")
                c = person(R.choice(FIRST_M if sex == "M" else FIRST_F), last, dob(R.randint(3, 17)), sex,
                           guarantor=a["id"], rel="child", town=town, addr=addr, email="", cell="")
                if plan:
                    insure(c, plan, "primary", a, "child")
                tag(c, "Generic child of household")
    elif kind == "parent_kid":
        sex = R.choice("MF")
        a = person(R.choice(FIRST_M if sex == "M" else FIRST_F), last, dob(R.randint(28, 50)), sex,
                   marital=R.choice(["S", "D"]), town=town, addr=addr)
        if plan: insure(a, plan)
        tag(a, "Generic single parent")
        if next_pid[0] < 1101:
            c = person(R.choice(FIRST_F), last, dob(R.randint(4, 16)), "F", guarantor=a["id"], rel="child",
                       town=town, addr=addr, email="", cell="")
            if plan: insure(c, plan, "primary", a, "child")
            tag(c, "Generic child of single parent")
    else:
        sex = R.choice("MF")
        a = person(R.choice(FIRST_M if sex == "M" else FIRST_F), last, dob(R.randint(19, 70)), sex,
                   marital=R.choice(["S", "M", "D", ""]), town=town, addr=addr)
        if plan: insure(a, plan)
        tag(a, "Generic adult" + (" (insured)" if plan else " (self-pay)"))

patients = [p for p in people if not p["non_patient"]]
assert len(patients) == 100, len(patients)

# Recalls, a few alerts and SSNs on generic patients.
for p in patients:
    if p["recalls"] is None:
        p["recalls"] = [2] if p["perio"] else [1, 3]
    if not p["alerts"] and R.random() < 0.12:
        p["alerts"] = [R.choice([1, 4, 6, 7])]
    if not p["ssn"] and age(p) >= 18 and R.random() < 0.15:
        p["ssn"] = f"9{R.randint(10, 99)}{R.randint(100000, 999999)}"

# ───────────────────────────── schedule & clinical history ─────────────────────────────
used_slots = set()   # (date, chair, hour, minute)


def weekday(d):
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def slot(d, chair, minutes):
    d = weekday(d)
    for _ in range(200):
        h = R.choice([8, 9, 10, 11, 13, 14, 15, 16])
        m = R.choice([0, 30])
        need = [(h * 60 + m + k) for k in range(0, minutes, 30)]
        keys = [(d, chair, t // 60, t % 60) for t in need]
        if all(k not in used_slots for k in keys) and (h * 60 + m + minutes) <= 17 * 60 and not (h < 12 < h + (m + minutes) / 60):
            used_slots.update(keys)
            return datetime(d.year, d.month, d.day, h, m)
        d = weekday(d + timedelta(days=1))
    raise RuntimeError("no slot")


POSTERIOR = ["2", "3", "4", "5", "12", "13", "14", "15", "18", "19", "20", "21", "28", "29", "30", "31"]
SURF = {"D2150": 2, "D2391": 1, "D2392": 2, "D2393": 3}
SURF_CHOICES = ["mesial", "occlusal", "distal", "buccal", "lingual"]

appts = []      # dict(id, patient, start, minutes, chair, dentist, hyg, status, procs, cancel_reason, confirmed, kind)
procs = []      # dict(id, patient, code, tooth, teeth, surfaces, status, provider, date, appt, fee, line, planned_date, provenance)
appt_seq = [50001]
line_no = {}


def add_proc(p, code, *, status="completed", provider, on=None, appt=None, tooth="", surfaces=(), teeth=(), planned=None, priority=None):
    n = line_no.get(p["id"], 0) + 1
    line_no[p["id"]] = n
    pr = dict(id=f"{p['id']}-{n}", patient=p["id"], line=n, code=code, tooth=tooth, teeth=list(teeth),
              surfaces=list(surfaces), status=status, provider=provider, date=on, appt=appt,
              fee=CODES[code][1], planned=planned, priority=priority)
    procs.append(pr)
    return pr


def add_appt(p, start, minutes, chair, provider, status, codes_spec, hyg=None, reason="", note=""):
    a = dict(id=str(appt_seq[0]), patient=p["id"], start=start, minutes=minutes, chair=chair, provider=provider,
             hyg=hyg, status=status, reason=reason, note=note, procs=[])
    appt_seq[0] += 1
    appts.append(a)
    if status == "completed":
        for spec in codes_spec:
            code, tooth, surfaces, teeth = (spec + ("", (), ()))[:4] if isinstance(spec, tuple) else (spec, "", (), ())
            prov = hyg if (hyg and code in ("D1110", "D1120", "D1206", "D4910", "D4341", "D0274", "D0210", "D1351")) else provider
            a["procs"].append(add_proc(p, code, provider=prov, on=start.date(), appt=a["id"], tooth=tooth,
                                       surfaces=surfaces, teeth=teeth))
    return a


def hygiene_codes(p, visit_no, on):
    a = age(p, on)
    if p["perio"]:
        return ["D4910", "D0120"] + (["D0274"] if visit_no % 4 == 0 else [])
    if a < 14:
        codes = ["D0120", "D1120", "D1206"]
        if a >= 6 and visit_no == 0:
            codes.append(("D1351", R.choice(["3", "14", "19", "30"])))
        return codes
    codes = ["D0120", "D1110"]
    if visit_no % 2 == 0:
        codes.append("D0274")
    return codes


for p in patients:
    if p["no_history"]:
        continue
    hyg = p["pref_hyg"]
    dentist = p["pref_dentist"]
    interval = 3 if p["perio"] else 6
    first = max(HISTORY_START, p["first_visit"]) + timedelta(days=R.randint(0, 40))
    on = first
    visit = 0
    if p["perio"]:   # SRP in 4 quadrants at the start
        for q, teeth in enumerate([("2", "3", "4", "5"), ("12", "13", "14", "15"), ("18", "19", "20", "21"), ("28", "29", "30", "31")]):
            st = slot(on + timedelta(days=q * 7), CHAIR_OF[hyg], 60)
            add_appt(p, st, 60, CHAIR_OF[hyg], dentist, "completed",
                     ([("D0180",)] if q == 0 else []) + [("D4341", "", (), teeth)], hyg=hyg)
        on += timedelta(days=90)
    while on < TODAY - timedelta(days=10):
        if p["deceased"] and on > date(2026, 5, 1):
            break
        st = slot(on, CHAIR_OF[hyg], 60)
        if st.date() >= TODAY:
            break
        add_appt(p, st, 60, CHAIR_OF[hyg], dentist, "completed", hygiene_codes(p, visit, st.date()), hyg=hyg)
        visit += 1
        if R.random() < 0.18 and age(p) >= 12:   # occasional filling with the dentist
            code = R.choice(["D2391", "D2392", "D2393", "D2150"])
            surfs = R.sample(SURF_CHOICES, SURF[code])
            st2 = slot(st.date() + timedelta(days=R.randint(7, 25)), CHAIR_OF[dentist], 60)
            if st2.date() < TODAY:
                add_appt(p, st2, 60, CHAIR_OF[dentist], dentist, "completed", [(code, R.choice(POSTERIOR), surfs)])
        on = st.date() + timedelta(days=interval * 30 + R.randint(-10, 20))
    # The next recall, in the future.
    if p["future"] and p["status"] == "A" and not p["deceased"] and R.random() < 0.7:
        st = slot(max(TODAY + timedelta(days=1), on), CHAIR_OF[hyg], 60)
        add_appt(p, st, 60, CHAIR_OF[hyg], dentist, R.choice(["scheduled", "confirmed"]), [], hyg=hyg)

# Scripted clinical cases on top of the generic history.
def visit_on(p, d, chair, provider, codes, minutes=60, hyg=None):
    return add_appt(p, slot(d, chair, minutes), minutes, chair, provider, "completed", codes, hyg=hyg)


visit_on(cr1, date(2026, 3, 9), "1", "DR1", [("D0220", "19"), ("D3330", "19")], 90)
visit_on(cr1, date(2026, 3, 30), "1", "DR1", [("D2950", "19"), ("D2740", "19")], 90)
add_proc(cr1, "D6750", status="proposed", provider="DR1", tooth="3", planned=date(2026, 11, 2), priority=1)
add_proc(cr1, "D6240", status="proposed", provider="DR1", tooth="4", planned=date(2026, 11, 2), priority=1)
add_proc(cr1, "D6750", status="proposed", provider="DR1", tooth="5", planned=date(2026, 11, 2), priority=1)
by_id[cr1["id"]]["bridge"] = True

visit_on(imp, date(2025, 9, 15), "2", "DR2", [("D7210", "30")], 60)
visit_on(imp, date(2026, 1, 12), "2", "DR2", [("D6010", "30")], 90)
visit_on(imp, date(2026, 5, 18), "2", "DR2", [("D6065", "30")], 60)

visit_on(cos, date(2026, 6, 22), "1", "DR1", ["WHITEN"], 90)

for d in (date(2026, 4, 6), date(2026, 8, 3)):          # no-shows, each followed by a NOSHOW fee
    a = add_appt(ns, slot(d, "3", 60), 60, "3", "DR1", "no_show", [], hyg="HY1")
    a["procs"].append(add_proc(ns, "NOSHOW", provider="DR1", on=a["start"].date(), appt=None))
add_appt(ns, slot(date(2026, 10, 5), "3", 60), 60, "3", "DR1", "cancelled", [], hyg="HY1",
         reason="Car trouble - will call back to reschedule")

visit_on(emg, date(2026, 9, 2), "2", "DR2", ["D0140", ("D0220", "14"), "D9110"], 30)

add_proc(tx, "D2740", status="accepted", provider="DR1", tooth="14", planned=date(2026, 10, 20), priority=1)
add_proc(tx, "D2393", status="proposed", provider="DR1", tooth="30", surfaces=("mesial", "occlusal", "distal"), planned=date(2026, 10, 20), priority=2)
add_proc(tx, "WHITEN", status="declined", provider="DR1", planned=date(2026, 10, 20), priority=3)

for d in (date(2026, 2, 3), date(2026, 8, 11)):          # toddler's visits
    add_appt(tod, slot(d, "3", 30), 30, "3", "DR1", "completed", ["D0150" if d.month == 2 else "D0120", "D1206"], hyg="HY1")

# New patient's first visit (future) and some cancelled/no-show variety on generic patients.
add_appt(newp, slot(TODAY + timedelta(days=9), "1", 60), 60, "1", "DR1", "confirmed", [])
for p in R.sample([q for q in patients if not q["no_history"] and not q["deceased"]], 6):
    add_appt(p, slot(date(2026, R.randint(2, 11), R.randint(1, 28)), CHAIR_OF[p["pref_hyg"]], 60), 60,
             CHAIR_OF[p["pref_hyg"]], p["pref_dentist"], R.choice(["cancelled", "no_show"]), [], hyg=p["pref_hyg"],
             reason=R.choice(["Sick", "Work conflict", "Weather", "Out of town"]))
    tag(p, "Has a cancelled or no-show appointment")

# Today's appointments.
for p in R.sample([q for q in patients if not q["no_history"] and q["status"] == "A" and not q["deceased"]], 4):
    add_appt(p, slot(TODAY, CHAIR_OF[p["pref_hyg"]], 60), 60, CHAIR_OF[p["pref_hyg"]], p["pref_dentist"], "confirmed", [], hyg=p["pref_hyg"])
    tag(p, "Has an appointment today (2026-12-15)")

# Planned treatment on some generic patients.
for p in R.sample([q for q in patients if age(q) >= 18 and not q["deceased"]], 10):
    code = R.choice(["D2392", "D2740", "D2393", "D7140"])
    add_proc(p, code, status=R.choice(["proposed", "accepted"]), provider=p["pref_dentist"],
             tooth=R.choice(POSTERIOR), surfaces=R.sample(SURF_CHOICES, SURF.get(code, 0)),
             planned=TODAY - timedelta(days=R.randint(5, 120)), priority=1)
    tag(p, "Has unscheduled planned treatment")

# ───────────────────────────── money: claims & ledger ─────────────────────────────
claims = []   # dict(id, patient, policy(index), rank, procs, status, sent, paid_on, lines[...], total, paid, primary_claim)
ledger = []   # dict(tran, patient, guarantor, kind, amount, date, proc, claim, provider, method, rank, reason, desc, appt, opening, applied_to)
tran_seq = [700001]
claim_seq = [9001]


def tran(p, kind, amount, on, **kw):
    t = dict(tran=str(tran_seq[0]), patient=p["id"], guarantor=p["guarantor"], kind=kind, amount=round(amount, 2), date=on,
             proc=kw.get("proc"), claim=kw.get("claim"), provider=kw.get("provider", p["pref_dentist"]),
             method=kw.get("method"), rank=kw.get("rank"), reason=kw.get("reason"), desc=kw.get("desc", ""),
             appt=kw.get("appt"), opening=kw.get("opening", False), applied_to=kw.get("applied_to"), paytype=kw.get("paytype"),
             adj=kw.get("adj"))
    tran_seq[0] += 1
    ledger.append(t)
    return t


def policy_on(p, rank, on):
    for i, pol in enumerate(p["ins"]):
        if pol["rank"] == rank and pol["effective"] <= on and (pol["terminated"] is None or on <= pol["terminated"]):
            return i, pol
    return None, None


def allowed_fee(code, plan):
    sched = FEE_SCHEDULES[PLANS[plan]["fee_id"]]
    return round(CODES[code][1] * sched[2], 2)


charge_by_proc = {}
for p in patients:
    for pr in [x for x in procs if x["patient"] == p["id"] and x["status"] == "completed"]:
        charge_by_proc[pr["id"]] = tran(p, "charge", pr["fee"], pr["date"], proc=pr["id"], provider=pr["provider"],
                                        desc=CODES[pr["code"]][0], appt=pr["appt"])

# Group completed procedures by (patient, date) into one claim per visit.
visits = {}
for pr in procs:
    if pr["status"] == "completed":
        visits.setdefault((pr["patient"], pr["date"]), []).append(pr)

for (pid, on), vprocs in sorted(visits.items(), key=lambda kv: (kv[0][1], kv[0][0])):
    p = by_id[pid]
    billable = [x for x in vprocs if CODES[x["code"]][2] != "none"]
    i1, pol1 = policy_on(p, "primary", on)
    patient_owes = sum(x["fee"] for x in vprocs)
    if pol1 and billable:
        plan = pol1["plan"]
        ptype = PLANS[plan]["plan_type"]
        cid = str(claim_seq[0]); claim_seq[0] += 1
        lines, ins_total, wo_total = [], 0.0, 0.0
        for x in billable:
            allowed = allowed_fee(x["code"], plan) if PLANS[plan]["network"] == "in_network" else x["fee"]
            pct = 100 if ptype == "medicaid" else COVERAGE[CODES[x["code"]][2]]
            ins = round(allowed * pct / 100, 2)
            lines.append(dict(proc=x, fee=x["fee"], allowed=allowed, est=ins, paid=ins, writeoff=round(x["fee"] - allowed, 2),
                              patient=round(allowed - ins, 2)))
        behaviour = p["claim_override"] if (p["claim_override"] and on >= date(2026, 1, 1)) else "paid"
        sent = on + timedelta(days=1)
        paid_on = on + timedelta(days=R.randint(14, 30))
        if paid_on >= TODAY or behaviour == "pending":
            behaviour = "pending"
        if behaviour == "denied":
            for ln in lines:
                ln.update(paid=0.0, writeoff=0.0, patient=ln["fee"])
        if behaviour == "partial":
            for ln in lines:
                ln["paid"] = round(ln["est"] * 0.6, 2)
                ln["patient"] = round(ln["allowed"] - ln["paid"], 2)
        if behaviour == "pending":
            for ln in lines:
                ln["paid"] = 0.0
        status = {"paid": "paid", "partial": "partially_paid", "denied": "denied", "pending": "submitted"}[behaviour]
        claim = dict(id=cid, patient=pid, pol=i1, rank="primary", lines=lines, status=status, sent=sent,
                     paid_on=None if behaviour == "pending" else paid_on, plan=plan,
                     total=round(sum(ln["fee"] for ln in lines), 2), paid=round(sum(ln["paid"] for ln in lines), 2),
                     provider=vprocs[0]["provider"], primary_claim=None,
                     denial="Frequency limitation: service within 6 months of prior" if behaviour == "denied" else "")
        claims.append(claim)
        if behaviour != "pending":
            if claim["paid"] > 0:
                tran(p, "insurance_payment", -claim["paid"], paid_on, claim=cid, rank="primary", method="insurance",
                     desc=f"{PAYERS[PLANS[plan]['payer']]['name']} payment", paytype=5,
                     applied_to=charge_by_proc[lines[0]["proc"]["id"]]["tran"])
            wo = round(sum(ln["writeoff"] for ln in lines), 2)
            if wo > 0:
                adj = 2 if ptype == "medicaid" else 1
                tran(p, "writeoff", -wo, paid_on, claim=cid, reason="ppo_contractual", adj=adj,
                     desc=f"{PAYERS[PLANS[plan]['payer']]['name']} ins allowable")
            # Secondary claim for the remaining patient portion.
            i2, pol2 = policy_on(p, "secondary", on)
            remaining = round(sum(ln["patient"] for ln in lines), 2)
            if pol2 and remaining > 0 and behaviour == "paid":
                sid = str(claim_seq[0]); claim_seq[0] += 1
                sec_lines = []
                for ln in lines:
                    sec_lines.append(dict(proc=ln["proc"], fee=ln["fee"], allowed=ln["allowed"], est=ln["patient"],
                                          paid=ln["patient"], writeoff=0.0, patient=0.0))
                sec_paid_on = paid_on + timedelta(days=R.randint(10, 20))
                sec_status = "paid" if sec_paid_on < TODAY else "submitted"
                sc = dict(id=sid, patient=pid, pol=i2, rank="secondary", lines=sec_lines, status=sec_status,
                          sent=paid_on + timedelta(days=1), paid_on=sec_paid_on if sec_status == "paid" else None,
                          plan=pol2["plan"], total=claim["total"], paid=remaining if sec_status == "paid" else 0.0,
                          provider=claim["provider"], primary_claim=cid, denial="")
                if sec_status != "paid":
                    for ln in sec_lines:
                        ln["paid"] = 0.0
                claims.append(sc)
                claim["secondary"] = sc
                if sec_status == "paid":
                    tran(p, "insurance_payment", -remaining, sec_paid_on, claim=sid, rank="secondary", method="insurance",
                         desc=f"{PAYERS[PLANS[pol2['plan']]['payer']]['name']} secondary payment", paytype=5)
                    remaining = 0.0
            patient_owes = remaining + sum(x["fee"] for x in vprocs if x not in billable)
        else:
            patient_owes = round(sum(ln["allowed"] - ln["est"] for ln in lines), 2) + sum(x["fee"] for x in vprocs if x not in billable)
    patient_owes = round(patient_owes, 2)
    if patient_owes <= 0:
        continue
    pay = p["pay"]
    if pay == "never" or (pay == "at_visit" and R.random() < 0.04):
        continue
    method_id = {"carecredit": 4}.get(pay, R.choice([1, 2, 3, 3, 3]))
    when = on + timedelta(days=45) if pay == "card_late" else on
    if pay == "card_late":
        method_id = 3
    amount = patient_owes + (40 if pay in ("overpay", "overpay_refund") else 0)
    if when < TODAY:
        tran(p, "patient_payment", -amount, when, method=METHOD[method_id], paytype=method_id,
             desc=f"Payment - {PAYTYPES[method_id]}", reference=None)

# Refund for the overpay_refund patient.
over = sum(t["amount"] for t in ledger if t["patient"] == rf["id"])
if over < 0:
    tran(rf, "refund", -over, date(2026, 11, 20), method="check", paytype=6, adj=5, desc="Refund of credit balance")

# Opening balance carried from an older system (inactive patient).
tran(ina, "charge", 185.00, date(2024, 12, 31), opening=True, adj=4, desc="Balance forward from previous system")

# Courtesy discount on one patient.
tran(bob, "adjustment_production", -25.00, date(2026, 7, 14), adj=3, desc="Courtesy discount - senior", reason=None)

# ───────────────────────────── notes, alerts, recalls ─────────────────────────────
clinical_notes = []
note_seq = [880001]
for a in appts:
    if a["status"] == "completed" and a["procs"] and R.random() < 0.35:
        codes = ", ".join(x["code"] for x in a["procs"])
        text = R.choice([
            f"Pt presents for {codes}. Reviewed med hx, no changes. Pt tolerated well.",
            f"Completed {codes}. Light calculus, generalized gingivitis. OHI given: floss daily.",
            f"{codes} done. BP 128/82. Discussed findings; pt to return in 6 months.",
        ])
        clinical_notes.append(dict(id=str(note_seq[0]), patient=a["patient"], date=a["start"], provider=a["procs"][0]["provider"],
                                   appt=a["id"], text=text, codes=[x["id"] for x in a["procs"]]))
        note_seq[0] += 1

account_notes = [
    dict(id=str(note_seq[0] + i), patient=pid, date=d, text=t, category=c)
    for i, (pid, d, t, c) in enumerate([
        (den["id"], datetime(2026, 5, 20, 10, 15), "Called Bluebonnet re: denied claim. Prophy frequency 2/yr already used. Pt notified, balance due.", "billing"),
        (bal["id"], datetime(2026, 9, 1, 14, 0), "Statement #3 sent. No response to calls. Consider payment plan.", "billing"),
        (mcd["id"], datetime(2026, 3, 3, 9, 0), "Mother speaks Spanish only - use interpreter line. Bring Medicaid card each visit.", "popup"),
        (old["id"], datetime(2025, 2, 10, 11, 30), "PREMED REQUIRED before any treatment - amoxicillin 2g 1 hr prior.", "popup"),
        (cr["id"], datetime(2026, 8, 15, 16, 45), "Pt has credit on account; apply to next visit unless refund requested.", "billing"),
    ])
]

# ───────────────────────────── writers ─────────────────────────────
ES_DT = "%Y-%m-%d %H:%M:%S.000"


def es_date(d):
    if d is None:
        return ""
    if isinstance(d, datetime):
        return d.strftime(ES_DT)
    return datetime(d.year, d.month, d.day).strftime(ES_DT)


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(header)
        for r in rows:
            w.writerow(["" if r.get(h) is None else r.get(h) for h in header])


if OUT.exists():
    shutil.rmtree(OUT)
ES = OUT / "eaglesoft-export" / "db"
PKG = OUT / "icoreos-package" / PKG_ID

# ── Eaglesoft tables ──
write_csv(ES / "practice.csv", ["practice_id", "name_1", "name_2", "address_1", "address_2", "city", "state", "zipcode", "phone_1", "national_provider_id"],
          [dict(practice_id=LOC, name_1="Rojan Testing Data", name_2="Family & Cosmetic Dentistry", address_1="500 Test Lane", address_2="Suite 100",
                city="Round Rock", state="TX", zipcode="78664", phone_1="5125550100", national_provider_id="1972644391")])

prov_header = PROVIDER_FIXTURE.read_text().splitlines()[0].split(",")
write_csv(ES / "provider.csv", prov_header, [dict(
    provider_id=x["id"], first_name=x["first"], last_name=x["last"], address_1="500 Test Lane", city="Round Rock", state="TX",
    zipcode="78664", phone="5125550100", status="A", collections_go_to=x["id"], provider_on_insurance=x["id"] if x["pos"] == 1 else "DR1",
    license=x["license"], position_id=x["pos"], specialty="GP" if x["pos"] == 1 else "", email=f"{x['first'].lower()}@rojantesting.example.com",
    national_prov_id=x["npi"]) for x in PROVIDERS])

write_csv(ES / "chairs.csv", ["chair_num", "chair_name"], [dict(chair_num=c, chair_name=n) for c, n, _ in CHAIRS])
write_csv(ES / "paytype.csv", ["paytype_id", "description"], [dict(paytype_id=k, description=v) for k, v in PAYTYPES.items()])
write_csv(ES / "adjustment_type.csv", ["adjustment_type_id", "description"], [dict(adjustment_type_id=k, description=v) for k, v in ADJ_TYPES.items()])
write_csv(ES / "alert.csv", ["alert_id", "description", "alert_type", "warn_user"],
          [dict(alert_id=k, description=v[0], alert_type=2, warn_user="Y") for k, v in ALERTS.items()])
write_csv(ES / "recalls.csv", ["recall_id", "description"], [dict(recall_id=k, description=v[0]) for k, v in RECALLS.items()])
write_csv(ES / "insurance_company.csv", ["insurance_company_id", "name", "phone1", "address_1", "city", "state", "zipcode", "electronic_claims_id", "neic_payer_id", "status"],
          [dict(insurance_company_id=k, name=v["name"], phone1=v["phone"], address_1=v["addr"], city=v["city"], state="TX", zipcode=v["zip"],
                electronic_claims_id=v["edi"], neic_payer_id=v["edi"], status="A") for k, v in PAYERS.items()])
write_csv(ES / "employer.csv", ["employer_id", "name", "group_number", "group_name", "insurance_company_id", "lifetime_maximum_yn", "lifetime_deductible_yn",
                                "maximum_coverage", "yearly_deductible", "beginning_month", "status", "fee_schedule", "book_id"],
          [dict(employer_id=k, name=v["employer"], group_number=v["group"], group_name=v["employer"], insurance_company_id=v["payer"],
                lifetime_maximum_yn="N", lifetime_deductible_yn="N", maximum_coverage=f"{v['max']:.2f}", yearly_deductible=f"{v['ded']:.2f}",
                beginning_month=1, status="A", fee_schedule="" if v["fee_id"] == UCR_ID else v["fee_id"], book_id="")
           for k, v in PLANS.items()])
# Eaglesoft's fee_schedule/fees tables hold payer (contracted) schedules only; the office's own
# UCR prices are services.fee, which iCoreOS imports as the "Office Fee Schedule".
write_csv(ES / "fee_schedule.csv", ["fee_id", "name"], [dict(fee_id=k, name=v[0]) for k, v in FEE_SCHEDULES.items() if k != UCR_ID])
write_csv(ES / "services.csv", ["service_code", "ada_code", "description", "time_units", "status", "position_id", "fee", "submit_on_insurance"],
          [dict(service_code=c, ada_code=c if c.startswith("D") else "", description=v[0], time_units=2, status="A",
                position_id=2 if c in ("D1110", "D1120", "D1206", "D4910", "D4341") else 1, fee=f"{v[1]:.2f}",
                submit_on_insurance="N" if v[2] == "none" else "Y") for c, v in CODES.items()])
write_csv(ES / "fees.csv", ["fee_id", "service_code", "fee"],
          [dict(fee_id=k, service_code=c, fee=f"{v[1] * s[2]:.2f}") for k, s in FEE_SCHEDULES.items() for c, v in CODES.items()
           if k != UCR_ID and v[2] != "none"])
write_csv(ES / "appt_types.csv", ["type_id", "description", "appt_minutes", "type_color"],
          [dict(type_id=1, description="Hygiene", appt_minutes=60, type_color=32768), dict(type_id=2, description="Restorative", appt_minutes=60, type_color=255),
           dict(type_id=3, description="New Patient", appt_minutes=60, type_color=16711680), dict(type_id=4, description="Emergency", appt_minutes=30, type_color=65535)])

REL_CODE = {"self": "S", "spouse": "W", "child": "C", "other": "O"}
pat_rows = []
for p in people:
    pri = next((x for x in p["ins"] if x["rank"] == "primary" and x["terminated"] is None), None) or next((x for x in p["ins"] if x["rank"] == "primary"), None)
    sec = next((x for x in p["ins"] if x["rank"] == "secondary"), None)
    last_visit = max([a["start"].date() for a in appts if a["patient"] == p["id"] and a["status"] == "completed"], default=None)
    pat_rows.append(dict(
        patient_id=p["id"], first_name=p["first"], last_name=p["last"], middle_initial=p["middle"][:1], preferred_name=p["preferred"],
        salutation="", address_1=p["addr"], address_2=p["addr2"], city=p["city"] if p["addr"] else "", state="TX" if p["addr"] else "",
        zipcode=p["zip"] if p["addr"] else "", home_phone=p["home"], work_phone=p["work"], cell_phone=p["cell"], email_address=p["email"],
        birth_date=es_date(p["dob"]), sex=p["sex"], marital_status=p["marital"], status=p["status"], patient_status="N" if p["non_patient"] else "Y",
        death_indicator="Y" if p["deceased"] else "N", social_security=p["ssn"], responsible_party=p["guarantor"],
        prim_relationship=REL_CODE[pri["rel"]] if pri else "", prim_responsible_id=pri["subscriber"] if pri else "",
        prim_employer_id=pri["plan"] if pri else "", prim_member_id=pri["member"] if pri else "",
        sec_relationship=REL_CODE[sec["rel"]] if sec else "", sec_responsible_id=sec["subscriber"] if sec else "",
        sec_employer_id=sec["plan"] if sec else "", sec_member_id=sec["member"] if sec else "",
        recall_frequency=(3 if p["perio"] else 6) if not p["non_patient"] else "",
        next_recall_date=es_date(last_visit + timedelta(days=(90 if p["perio"] else 182))) if last_visit and not p["deceased"] else "",
        first_visit_date=es_date(p["first_visit"]), date_entered=es_date(entered_on(p)),
        receive_email="N" if p["dne"] or not p["email"] else "Y", receives_sms="N" if p["dnt"] or not p["cell"] else "Y",
        receive_recalls="N" if p["deceased"] else "Y", preferred_dentist="" if p["non_patient"] else p["pref_dentist"],
        preferred_hygienist="" if p["non_patient"] else p["pref_hyg"], notes=p["notes"], chart_id=p["chart"], fee_level_id=""))
write_csv(ES / "patient.csv", list(pat_rows[0].keys()), pat_rows)

write_csv(ES / "patient_alerts.csv", ["patient_id", "alert_id"], [dict(patient_id=p["id"], alert_id=a) for p in people for a in p["alerts"]])
write_csv(ES / "patient_recalls.csv", ["patient_id", "recall_id", "interval", "interval_type", "default_recall_yn"],
          [dict(patient_id=p["id"], recall_id=r, interval=RECALLS[r][2], interval_type="M", default_recall_yn="Y" if i == 0 else "N")
           for p in patients if not p["deceased"] for i, r in enumerate(p["recalls"])])

ARRIVAL = {"completed": 4, "cancelled": 5}
appt_rows, appt_prov_rows = [], []
for a in appts:
    end = a["start"] + timedelta(minutes=a["minutes"])
    appt_rows.append(dict(
        appointment_id=a["id"], patient_id=a["patient"], start_time=es_date(a["start"]), end_time=es_date(end),
        appointment_notes=a["reason"] or a["note"], arrival_status=ARRIVAL.get(a["status"], 0),
        walkout_time=es_date(end) if a["status"] == "completed" else "",
        appointment_name=", ".join(x["code"] for x in a["procs"]) or ("Recall" if a["hyg"] else "Consult"),
        appointment_type_id=1 if a["hyg"] else 2, confirmation_status=1 if a["status"] == "confirmed" else 0,
        deletion_note="", classification=1, location_id=a["chair"], description=""))
    appt_prov_rows.append(dict(appointment_id=a["id"], provider_id=a["hyg"] or a["provider"], start_time=es_date(a["start"]), end_time=es_date(end)))
    if a["hyg"] and a["status"] == "completed" and any(x["provider"] == a["provider"] for x in a["procs"]):
        exam_at = a["start"] + timedelta(minutes=a["minutes"] - 15)
        appt_prov_rows.append(dict(appointment_id=a["id"], provider_id=a["provider"], start_time=es_date(exam_at), end_time=es_date(end)))
blocks = []
for d in [TODAY + timedelta(days=k) for k in range(0, 10)]:
    if d.weekday() < 5:
        blocks.append(dict(start=datetime(d.year, d.month, d.day, 12, 0), minutes=60, chair="1", label="Lunch"))
blocks.append(dict(start=datetime(2026, 12, 17, 7, 30), minutes=30, chair="3", label="Staff meeting"))
blocks.append(dict(start=datetime(2026, 12, 24, 8, 0), minutes=540, chair="2", label="Christmas Eve - office closed"))
for b in blocks:
    b["id"] = str(appt_seq[0]); appt_seq[0] += 1
    end = b["start"] + timedelta(minutes=b["minutes"])
    appt_rows.append(dict(appointment_id=b["id"], patient_id="", start_time=es_date(b["start"]), end_time=es_date(end), appointment_notes="",
                          arrival_status=0, walkout_time="", appointment_name="", appointment_type_id="", confirmation_status=0, deletion_note="",
                          classification=2, location_id=b["chair"], description=b["label"]))
write_csv(ES / "appointment.csv", list(appt_rows[0].keys()), appt_rows)
write_csv(ES / "appointment_provider.csv", ["appointment_id", "provider_id", "start_time", "end_time"], appt_prov_rows)

LETTER = {"mesial": "M", "occlusal": "O", "distal": "D", "buccal": "B", "facial": "F", "lingual": "L", "incisal": "I"}
SURF_ES = lambda pr: "".join(LETTER[s] for s in pr["surfaces"])  # noqa: E731
done = [x for x in procs if x["status"] == "completed"]
write_csv(ES / "existing_services.csv", ["patient_id", "line_number", "service_code", "description", "tooth", "surface", "date_completed", "fee", "provider_id"],
          [dict(patient_id=x["patient"], line_number=x["line"], service_code=x["code"], description=CODES[x["code"]][0],
                tooth=x["tooth"] or "|".join(x["teeth"]) if False else (x["tooth"] or ""), surface=SURF_ES(x), date_completed=es_date(x["date"]),
                fee=f"{x['fee']:.2f}", provider_id=x["provider"]) for x in done])
PLAN_STATUS = {"proposed": "P", "accepted": "A", "declined": "R"}
planned = [x for x in procs if x["status"] in PLAN_STATUS]
write_csv(ES / "planned_services.csv", ["patient_id", "line_number", "service_code", "sequence", "tooth", "surface", "provider_id", "date_planned", "fee",
                                        "status", "description", "appt_id", "appt_group", "status_date", "completion_date", "unusual_remarks"],
          [dict(patient_id=x["patient"], line_number=x["line"], service_code=x["code"], sequence=x["priority"], tooth=x["tooth"], surface=SURF_ES(x),
                provider_id=x["provider"], date_planned=es_date(x["planned"]), fee=f"{x['fee']:.2f}", status=PLAN_STATUS[x["status"]],
                description=CODES[x["code"]][0], appt_id="", appt_group="", status_date=es_date(x["planned"]), completion_date="", unusual_remarks="")
           for x in planned])

# Ledger: transactions_header (one per money event) + transactions_detail (who it belongs to).
ES_TYPE = {"charge": "S", "patient_payment": "P", "insurance_payment": "I", "writeoff": "W", "refund": "R", "adjustment_production": "A"}
ES_IMPACT = {"charge": "P", "patient_payment": "C", "insurance_payment": "C", "writeoff": "P", "refund": "C", "adjustment_production": "P"}
proc_by_id = {x["id"]: x for x in procs}
claim_line_of = {}
for c in claims:
    if c["rank"] == "primary":
        for ln in c["lines"]:
            claim_line_of[ln["proc"]["id"]] = (c, ln)
sec_line_of = {ln["proc"]["id"]: ln for c in claims if c["rank"] == "secondary" for ln in c["lines"]}
primary_of_secondary = {c["id"]: c["primary_claim"] for c in claims if c["rank"] == "secondary"}
th_rows, td_rows = [], []
for t in ledger:
    pr = proc_by_id.get(t["proc"]) if t["proc"] else None
    cl = claim_line_of.get(t["proc"]) if t["proc"] else None
    es_type = "D" if t["opening"] else ES_TYPE[t["kind"]]
    sl = sec_line_of.get(t["proc"]) if t["proc"] else None
    secondary_payment = t["kind"] == "insurance_payment" and t["claim"] in primary_of_secondary
    th_rows.append(dict(
        tran_num=t["tran"], resp_party_id=t["guarantor"], type=es_type, impacts="A" if t["opening"] else ES_IMPACT[t["kind"]],
        paytype_id=t["paytype"] or "", adjustment_type=t["adj"] or "",
        claim_id=primary_of_secondary.get(t["claim"], t["claim"]) or (cl[0]["id"] if cl else ""),
        service_code=pr["code"] if pr else "", fee=f"{pr['fee']:.2f}" if pr else "0.00", amount=f"{t['amount']:.2f}",
        tooth=pr["tooth"] if pr else "", surface=SURF_ES(pr) if pr else "", description=t["desc"], tran_date=es_date(t["date"]),
        date_entered=es_date(t["date"]), status="A",
        est_primary=f"{cl[1]['est']:.2f}" if cl else "", est_secondary=f"{sl['est']:.2f}" if sl else "",
        paid_primary=f"{cl[1]['paid']:.2f}" if cl else "",
        paid_secondary=f"{-t['amount']:.2f}" if secondary_payment else (f"{sl['paid']:.2f}" if sl else "")))
    td_rows.append(dict(tran_num=t["tran"], patient_id=t["patient"], provider_id=t["provider"], amount=f"{t['amount']:.2f}",
                        applied_to=t["applied_to"] or "", status=1, date_entered=es_date(t["date"])))
write_csv(ES / "transactions_header.csv", list(th_rows[0].keys()), th_rows)
write_csv(ES / "transactions_detail.csv", list(td_rows[0].keys()), td_rows)

ES_CLAIM_STATUS = {"paid": "D", "partially_paid": "D", "denied": "D", "submitted": "O"}  # D done/received, O open
SENT_AT = lambda d: datetime.combine(d, datetime.min.time()).replace(hour=17)  # noqa: E731
ic_rows = []
for c in [c for c in claims if c["rank"] == "primary"]:
    p = by_id[c["patient"]]
    pol = p["ins"][c["pol"]]
    sc = c.get("secondary")
    ic_rows.append(dict(
        claim_id=c["id"], patient_id=c["patient"], date_created=es_date(c["sent"]), prim_date_sent=es_date(SENT_AT(c["sent"])),
        prim_submitted_total=f"{c['total']:.2f}", prim_total_paid=f"{c['paid']:.2f}", prim_status=ES_CLAIM_STATUS[c["status"]],
        provider_id=c["provider"], submitted_total=f"{c['total']:.2f}", prim_insurance_company_id=PLANS[c["plan"]]["payer"],
        prim_employer_id=c["plan"], prim_responsible_id=pol["subscriber"], prim_relationship=REL_CODE[pol["rel"]],
        sec_date_sent=es_date(SENT_AT(sc["sent"])) if sc else "", sec_status=ES_CLAIM_STATUS[sc["status"]] if sc else "",
        sec_insurance_company_id=PLANS[sc["plan"]]["payer"] if sc else "", sec_submitted_total=f"{sc['total']:.2f}" if sc else "",
        sec_total_paid=f"{sc['paid']:.2f}" if sc else ""))
write_csv(ES / "insurance_claim.csv", list(ic_rows[0].keys()), ic_rows)

write_csv(ES / "operatory_notes.csv", ["note_id", "patient_id", "date_entered", "user_id", "note_type", "description", "note", "tooth", "surface",
                                      "service_code", "tran_num", "status", "color", "locked_eod"],
          [dict(note_id=n["id"], patient_id=n["patient"], date_entered=es_date(n["date"]), user_id=n["provider"], note_type="C",
                description="Clinical note", note=n["text"], status="A", color=32768, locked_eod="Y") for n in clinical_notes] +
          [dict(note_id=n["id"], patient_id=n["patient"], date_entered=es_date(n["date"]), user_id="AS1", note_type="A",
                description="Account note", note=n["text"], status="A", color=0, locked_eod="Y") for n in account_notes])

# ── iCoreOS package ──
FIELDS = {e["file"]: [f["name"] for f in e["fields"]] for e in ENTITIES}
pkg = {e["file"]: [] for e in ENTITIES}
d = lambda x: x.isoformat() if x else ""  # noqa: E731
dt = lambda x: x.strftime("%Y-%m-%dT%H:%M:%S") if x else ""  # noqa: E731
m2 = lambda x: f"{x:.2f}"  # noqa: E731
b = lambda x: "true" if x else "false"  # noqa: E731

pkg["locations.csv"].append(dict(source_id=LOC, name="Rojan Testing Data", timezone=TZ, address_line1="500 Test Lane", address_line2="Suite 100",
                                 city="Round Rock", state="TX", zip="78664", phone="5125550100", npi="1972644391", tax_id="99-0000001"))
for x in PROVIDERS:
    pkg["providers.csv"].append(dict(source_id=x["id"], first_name=x["first"], last_name=x["last"], role=x["role"],
                                     kind="clinician", specialty="general" if x["pos"] == 1 else "", npi=x["npi"],
                                     state_license=x["license"], license_state="TX" if x["license"] else "", email=f"{x['first'].lower()}@rojantesting.example.com",
                                     color=x["color"], billing_provider_source_id="DR1" if x["pos"] != 1 else "", location_source_ids=LOC))
for c, n, prv in CHAIRS:
    pkg["operatories.csv"].append(dict(source_id=c, location_source_id=LOC, name=n, assigned_provider_source_id=prv, sort_order=c, active="true"))

def export_primary(p):
    """The primary policy the Eaglesoft patient row carries (same choice as the writer above)."""
    return next((x for x in p["ins"] if x["rank"] == "primary" and x["terminated"] is None), None) or \
        next((x for x in p["ins"] if x["rank"] == "primary"), None)


def guarantor_relationship(p):
    if p["guarantor"] == p["id"]:
        return "self"
    pri = export_primary(p)
    if pri and pri["subscriber"] == p["guarantor"] and pri["rel"] in ("spouse", "child"):
        return pri["rel"]
    return "other"


GENDER = {"M": "male", "F": "female"}
MARITAL = {"M": "married", "S": "single", "D": "divorced", "W": "widowed"}
for p in people:
    status = "non_patient" if p["non_patient"] else "deceased" if p["deceased"] else "inactive" if p["status"] == "I" else "active"
    pkg["patients.csv"].append(dict(
        source_id=p["id"], chart_number=p["chart"], first_name=p["first"], middle_name=p["middle"], last_name=p["last"],
        preferred_name=p["preferred"], date_of_birth=d(p["dob"]), gender=GENDER[p["sex"]], marital_status=MARITAL.get(p["marital"], ""),
        patient_status=status, email=p["email"], phone_mobile=p["cell"], phone_home=p["home"], phone_work=p["work"],
        address_line1=p["addr"], address_line2=p["addr2"], city=p["city"] if p["addr"] else "", state="TX" if p["addr"] else "",
        zip=p["zip"] if p["addr"] else "", preferred_language=p["lang"], preferred_channel=p["channel"],
        do_not_text=b(p["dnt"]) if p["dnt"] else "", do_not_call=b(p["dnc"]) if p["dnc"] else "", do_not_email=b(p["dne"]) if p["dne"] else "",
        primary_location_source_id=LOC, preferred_provider_source_id="" if p["non_patient"] else p["pref_dentist"],
        preferred_hygienist_source_id="" if p["non_patient"] else p["pref_hyg"], guarantor_source_id=p["guarantor"],
        guarantor_relationship=guarantor_relationship(p), referral_source=p["referral"],
        emergency_contact_name=p["emergency"][0] if p["emergency"] else "", emergency_contact_relation=p["emergency"][1] if p["emergency"] else "",
        ssn=p["ssn"], first_visit_date=d(entered_on(p)) if entered_on(p) <= TODAY else "", notes=p["notes"]))
for k in (kid1, kid2):
    for g in (dad, mom):
        pkg["patient_guardians.csv"].append(dict(guardian_source_id=g["id"], dependent_source_id=k["id"], access_type="full", is_emergency_contact="true"))
pkg["patient_guardians.csv"].append(dict(guardian_source_id=np_mom["id"], dependent_source_id=mcd["id"], access_type="full", is_emergency_contact="true"))
pkg["patient_guardians.csv"].append(dict(guardian_source_id=tod_mom["id"], dependent_source_id=tod["id"], access_type="full", is_emergency_contact="true"))

for k, v in PAYERS.items():
    pkg["payers.csv"].append(dict(source_id=str(k), name=v["name"], edi_payer_id=v["edi"], payer_type="dental", phone=v["phone"],
                                  claim_submission_address=f"{v['addr']}, {v['city']}, TX {v['zip']}"))
for k, v in PLANS.items():
    pkg["insurance_plans.csv"].append(dict(source_id=str(k), payer_source_id=str(v["payer"]), name=f"{v['employer']} - {PAYERS[v['payer']]['name']}",
                                           plan_type=v["plan_type"], group_number=v["group"], employer_name=v["employer"],
                                           fee_schedule_name="" if v["fee_id"] == UCR_ID else FEE_SCHEDULES[v["fee_id"]][0],
                                           annual_max=m2(v["max"]) if v["max"] else "",
                                           deductible=m2(v["ded"]) if v["ded"] else "", coinsurance_preventive=100,
                                           coinsurance_basic=100 if v["plan_type"] == "medicaid" else 80,
                                           coinsurance_major=100 if v["plan_type"] == "medicaid" else 50, benefit_renewal_month=1))
policy_id = {}
for p in people:
    for i, pol in enumerate(p["ins"]):
        sid = f"{p['id']}-{pol['rank'][:3].upper()}-{pol['plan']}"
        policy_id[(p["id"], i)] = sid
        sub = by_id[pol["subscriber"]]
        pkg["insurance_policies.csv"].append(dict(
            source_id=sid, patient_source_id=p["id"], payer_source_id=str(PLANS[pol["plan"]]["payer"]), plan_source_id=str(pol["plan"]),
            rank=pol["rank"], member_id=pol["member"], group_number=PLANS[pol["plan"]]["group"], group_name=PLANS[pol["plan"]]["employer"],
            status="terminated" if pol["terminated"] and pol["terminated"] < TODAY else "active",
            plan_type=PLANS[pol["plan"]]["plan_type"], network_status=PLANS[pol["plan"]]["network"],
            effective_date=d(pol["effective"]), termination_date=d(pol["terminated"]), subscriber_relationship=pol["rel"],
            subscriber_source_id="" if pol["rel"] == "self" else sub["id"],
            fee_schedule_name="" if PLANS[pol["plan"]]["fee_id"] == UCR_ID else FEE_SCHEDULES[PLANS[pol["plan"]]["fee_id"]][0]))
for k, s in FEE_SCHEDULES.items():
    if k == UCR_ID:
        continue
    for c, v in CODES.items():
        if v[2] == "none":
            continue
        pkg["fee_schedules.csv"].append(dict(schedule_name=s[0], network_type="in_network", code=c, fee=m2(v[1] * s[2]), description=v[0]))
for c, v in CODES.items():
    pkg["fee_schedules.csv"].append(dict(schedule_name=OFFICE_FEE_SCHEDULE, network_type="ucr", code=c, fee=m2(v[1]), description=v[0]))

PKG_APPT_STATUS = {"completed": "completed", "scheduled": "scheduled", "confirmed": "confirmed", "cancelled": "cancelled", "no_show": "no_show"}
for a in appts:
    p = by_id[a["patient"]]
    _, pol = policy_on(p, "primary", a["start"].date())
    pi = next((i for i, x in enumerate(p["ins"]) if x is pol), None)
    pkg["appointments.csv"].append(dict(
        source_id=a["id"], location_source_id=LOC, patient_source_id=a["patient"], provider_source_id=a["hyg"] or a["provider"],
        hygienist_source_id=a["hyg"] or "", operatory_source_id=a["chair"], start_at=dt(a["start"]),
        end_at=dt(a["start"] + timedelta(minutes=a["minutes"])), status=PKG_APPT_STATUS[a["status"]],
        cancellation_reason=a["reason"] if a["status"] == "cancelled" else "", confirmed="true" if a["status"] == "confirmed" else "",
        notes=a["reason"] if a["status"] == "no_show" else "", primary_policy_source_id=policy_id.get((p["id"], pi), "") if pol else ""))
for bl in blocks:
    pkg["appointments.csv"].append(dict(source_id=bl["id"], location_source_id=LOC, operatory_source_id=bl["chair"], start_at=dt(bl["start"]),
                                        end_at=dt(bl["start"] + timedelta(minutes=bl["minutes"])), status="scheduled", block_label=bl["label"]))

for x in procs:
    cl = claim_line_of.get(x["id"])
    pkg["procedures.csv"].append(dict(
        source_id=x["id"], patient_source_id=x["patient"], code=x["code"], description=CODES[x["code"]][0], status=x["status"],
        provenance="performed_here", fee=m2(x["fee"]), tooth=x["tooth"], teeth="|".join(x["teeth"]), surfaces="|".join(x["surfaces"]),
        provider_source_id=x["provider"], location_source_id=LOC, appointment_source_id=x["appt"] or "",
        service_date=d(x["date"]) if x["status"] == "completed" else "", planned_date=d(x["planned"]),
        priority=x["priority"] or "", insurance_estimate=m2(cl[1]["est"]) if cl else ""))

for c in claims:
    p = by_id[c["patient"]]
    pol = p["ins"][c["pol"]]
    pkg["claims.csv"].append(dict(
        source_id=c["id"] if c["rank"] == "primary" else f"{c['primary_claim']}-SEC", patient_source_id=c["patient"],
        policy_source_id=policy_id[(p["id"], c["pol"])], location_source_id=LOC,
        status="submitted" if c["status"] == "submitted" else ("paid" if c["paid"] > 0 else "closed"),
        service_date=d(c["lines"][0]["proc"]["date"]), submitted_at=dt(datetime.combine(c["sent"], datetime.min.time()).replace(hour=17)),
        total_amount=m2(c["total"]), paid_amount=m2(c["paid"]), rendering_provider_source_id=c["provider"],
        billing_provider_source_id=c["provider"] if PROVIDER_POS[c["provider"]] == 1 else "DR1",
        primary_claim_source_id=c["primary_claim"] or "", pms_claim_number=c["id"] if c["rank"] == "primary" else "",
        place_of_service="11", filing_code="medicaid" if PLANS[c["plan"]]["plan_type"] == "medicaid" else "dental",
        denial_reason=c["denial"], closed_at=dt(datetime.combine(c["paid_on"], datetime.min.time()).replace(hour=12)) if c["paid_on"] else ""))
    for n, ln in enumerate(c["lines"], 1):
        x = ln["proc"]
        pkg["claim_procedures.csv"].append(dict(
            source_id=f"{pkg['claims.csv'][-1]['source_id']}-{n}", claim_source_id=pkg["claims.csv"][-1]["source_id"], procedure_source_id=x["id"],
            line_number=n, code=x["code"], description=CODES[x["code"]][0], service_date=d(x["date"]), tooth=x["tooth"],
            surfaces="|".join(x["surfaces"]), provider_source_id=x["provider"], fee=m2(ln["fee"]), insurance_estimate=m2(ln["est"]),
            allowed_amount=m2(ln["allowed"]), insurance_paid=m2(ln["paid"]), writeoff=m2(ln["writeoff"]), patient_portion=m2(ln["patient"])))

claim_src = {c["id"]: (c["id"] if c["rank"] == "primary" else f"{c['primary_claim']}-SEC") for c in claims}
for t in ledger:
    pr = proc_by_id.get(t["proc"]) if t["proc"] else None
    pkg["ledger_transactions.csv"].append(dict(
        source_id=t["tran"], patient_source_id=t["patient"], kind="transfer" if t["opening"] else t["kind"],
        amount=m2(t["amount"]), posted_date=d(t["date"]),
        service_date=d(pr["date"]) if pr else "", procedure_source_id=t["proc"] or "", claim_source_id=claim_src.get(t["claim"], ""),
        appointment_source_id=t["appt"] or "", provider_source_id=t["provider"], location_source_id=LOC,
        payment_method=t["method"] or "", insurance_payment_rank=t["rank"] or "", writeoff_reason=t["reason"] or "",
        tooth=pr["tooth"] if pr else "", description=t["desc"], is_opening_balance="true" if t["opening"] else ""))

for p in patients:
    for tooth, cond in p["conditions"]:
        pkg["tooth_conditions.csv"].append(dict(source_id=f"{p['id']}-C{tooth}", patient_source_id=p["id"], tooth=tooth, condition=cond,
                                                provenance="existing", charted_date=d(p["first_visit"])))
for p in R.sample([q for q in patients if age(q) >= 30 and not q["no_history"]], 12):
    tooth = R.choice(POSTERIOR)
    cond = R.choice(["restored", "crown", "missing", "root_canal"])
    pkg["tooth_conditions.csv"].append(dict(source_id=f"{p['id']}-C{tooth}", patient_source_id=p["id"], tooth=tooth, condition=cond,
                                            material="silver" if cond == "restored" else "", surfaces="occlusal" if cond == "restored" else "",
                                            provenance="existing", charted_date=d(p["first_visit"])))

PERIO_TEETH = [str(t) for t in range(2, 16)] + [str(t) for t in range(18, 32)]
for p in (pe1, pe2):
    exam_day = date(2026, 9, 14) if p is pe1 else date(2026, 10, 6)
    exam_id = f"PX-{p['id']}"
    for tooth in PERIO_TEETH:
        for site in ["distal_buccal", "buccal", "mesial_buccal", "distal_lingual", "lingual", "mesial_lingual"]:
            depth = R.choice([3, 4, 4, 5, 5, 6]) if p is pe1 else R.choice([2, 3, 3, 4, 5])
            pkg["perio_measurements.csv"].append(dict(exam_source_id=exam_id, patient_source_id=p["id"], exam_date=d(exam_day), provider_source_id="HY2",
                                                      tooth=tooth, site=site, pocket_depth=depth, recession=R.choice([0, 0, 1, 2]),
                                                      bleeding="true" if depth >= 5 else "false"))
        if tooth in ("3", "14", "19", "30"):
            pkg["perio_tooth_findings.csv"].append(dict(exam_source_id=exam_id, patient_source_id=p["id"], exam_date=d(exam_day), tooth=tooth,
                                                        mobility=R.choice([0, 1]), furcation_buccal=R.choice([0, 1, 2])))

for n in clinical_notes:
    pkg["clinical_notes.csv"].append(dict(source_id=n["id"], patient_source_id=n["patient"], provider_source_id=n["provider"],
                                          note_date=dt(n["date"]), service_date=d(n["date"].date()), note_type="progress", status="locked",
                                          appointment_source_id=n["appt"], procedure_source_ids="|".join(n["codes"]), content=n["text"]))
for n in account_notes:
    pkg["patient_notes.csv"].append(dict(source_id=n["id"], patient_source_id=n["patient"], category=n["category"], content=n["text"],
                                         created_at=dt(n["date"]), author_name="Casey Morgan", pinned="true" if n["category"] == "popup" else ""))
for p in people:
    for a in p["alerts"]:
        desc, kind, sev = ALERTS[a]
        pkg["medical_alerts.csv"].append(dict(source_id=f"{p['id']}-A{a}", patient_source_id=p["id"], kind=kind,
                                              value=desc.split(" - ", 1)[-1], severity=sev, active="true"))
for p in patients:
    if p["deceased"]:
        continue
    last_visit = max([a["start"].date() for a in appts if a["patient"] == p["id"] and a["status"] == "completed"], default=None)
    for r in p["recalls"]:
        _, rtype, months = RECALLS[r]
        due = (last_visit + timedelta(days=round(months * 30.44))) if last_visit else ""
        pkg["recalls.csv"].append(dict(source_id=f"{p['id']}-R{r}", patient_source_id=p["id"], type=rtype, interval_months=months, due_date=d(due) if due else ""))

# Documents and X-rays (placeholder JPEG bytes from the spec example).
jpg = (SPEC / "example" / "files" / "imaging" / "P1002" / "EX-1" / "BW-left.jpg").read_bytes()
FILES = PKG / "files"
doc_patients = [dad, mom, pe1, cr1, imp]
for i, p in enumerate(doc_patients, 1):
    rel = f"files/documents/{p['id']}/insurance-card-front.jpg"
    (PKG / rel).parent.mkdir(parents=True, exist_ok=True)
    (PKG / rel).write_bytes(jpg)
    pkg["documents.csv"].append(dict(source_id=f"D-{i}", patient_source_id=p["id"], file_path=rel, filename="insurance-card-front.jpg",
                                     kind="insurance_card", document_date=dt(datetime(2026, 1, 15, 10, 0)), mime_type="image/jpeg",
                                     sha256=hashlib.sha256(jpg).hexdigest(), location_source_id=LOC))
    tag(p, "Has a scanned insurance card (document)")
for i, (p, modality, teeth) in enumerate([(cr1, "periapical", "19"), (cr1, "bitewing", "2|3|4|5|28|29|30|31"), (imp, "pano", ""),
                                          (pe1, "bitewing", "12|13|14|15|18|19|20|21")], 1):
    exam_id = f"EX-{p['id']}"
    if not any(e["source_id"] == exam_id for e in pkg["imaging_exams.csv"]):
        pkg["imaging_exams.csv"].append(dict(source_id=exam_id, patient_source_id=p["id"], location_source_id=LOC, exam_date=dt(datetime(2026, 3, 9, 9, 0)),
                                             imaging_system="other", description="Synthetic X-rays"))
        tag(p, "Has X-ray images (imaging exam)")
    rel = f"files/imaging/{p['id']}/{exam_id}/img-{i}.jpg"
    (PKG / rel).parent.mkdir(parents=True, exist_ok=True)
    (PKG / rel).write_bytes(jpg)
    pkg["imaging_images.csv"].append(dict(source_id=f"IMG-{i}", exam_source_id=exam_id, patient_source_id=p["id"], file_path=rel, modality=modality,
                                          teeth=teeth, mount_position=i, acquired_at=dt(datetime(2026, 3, 9, 9, i)), mime_type="image/jpeg",
                                          sha256=hashlib.sha256(jpg).hexdigest()))

for name, rows in pkg.items():
    write_csv(PKG / "data" / name, FIELDS[name], rows)
(PKG / "manifest.json").write_text(json.dumps({
    "spec_version": "1.0.0", "package_id": PKG_ID, "practice": {"name": "Rojan Testing Data"},
    "source": {"system": "eaglesoft", "version": "synthetic", "imaging_system": "other"},
    "extracted_at": "2026-12-15T18:00:00-06:00", "cutover_date": TODAY.isoformat(), "ledger_mode": "full_history",
    "files": [], "notes": "Synthetic test data. No real patients.",
}, indent=2) + "\n")

# ── Case list ──
rows = []
for p in people:
    bal_cents = sum(round(t["amount"] * 100) for t in ledger if t["patient"] == p["id"])
    n_appt = sum(1 for a in appts if a["patient"] == p["id"])
    pol = ", ".join(f"{x['rank']}: {PLANS[x['plan']]['employer']} ({PLANS[x['plan']]['plan_type']}){' TERMINATED' if x['terminated'] and x['terminated'] < TODAY else ''}"
                    for x in p["ins"]) or "none (self-pay)"
    rows.append((p["id"], f"{p['first']} {p['last']}", p["dob"].isoformat() if p["dob"] else "—", pol, n_appt, bal_cents / 100,
                 "; ".join(cases[p["id"]]) or "—"))
lines = ["| Patient ID | Name | Born | Insurance | Appts | Balance | Test cases |", "|---|---|---|---|---|---|---|"]
for r in rows:
    lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]:.2f} | {r[6]} |")
(OUT / "PATIENTS-AND-CASES.md").write_text(
    "# Rojan Testing Data: every patient and what it tests\n\n"
    "100 patients (IDs 1001–1100) plus non-patient guarantors (IDs 2001+). Balance is the sum of the\n"
    "patient's ledger lines (positive = owes the practice, negative = credit).\n\n" + "\n".join(lines) + "\n")

stats = dict(patients=len(patients), non_patients=len(people) - len(patients), appointments=len(appts), blocks=len(blocks),
             procedures_completed=len(done), procedures_planned=len(planned), claims_primary=sum(1 for c in claims if c["rank"] == "primary"),
             claims_secondary=sum(1 for c in claims if c["rank"] == "secondary"), ledger_lines=len(ledger),
             ledger_total=round(sum(t["amount"] for t in ledger), 2), clinical_notes=len(clinical_notes))
(OUT / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
print(json.dumps(stats))
