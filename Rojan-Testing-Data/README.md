# Rojan Testing Data: a synthetic Eaglesoft practice (100 patients)

Everything in here is **fake**: no real people. Phones are 512-555-01xx, emails are @example.com,
SSNs start with 9 (never issued), and insurers, member IDs and NPIs are invented.
"Today" in the data is **2026-12-15**; history runs from January 2025.

## What's inside

| Folder / file | What it is |
|---|---|
| `eaglesoft-export/db/*.csv` | The practice as an **Eaglesoft (Patterson) table dump**: one CSV per `PPM` table, with a header row. This is what you feed a converter or importer. |
| `icoreos-package/rojan-testing-data-2026-12-15/` | The **same practice in iCoreOS Import Package format**: what a correct converter should produce from the Eaglesoft files. It passes `validate.py` with 0 errors. |
| `PATIENTS-AND-CASES.md` | Every patient: ID, name, insurance, appointment count, balance, and the test cases they cover. |
| `stats.json` | Row counts. |
| `generator/make_rojan_testing_data.py` | The script that made all of it (fixed random seed, so the output is the same every run). |

## The Eaglesoft side

24 tables, named and laid out the way iCoreOS's own Eaglesoft importer reads them:

practice, provider, chairs, appt_types, patient, patient_alerts, alert, patient_recalls, recalls,
insurance_company, employer (= the insurance plan, as in Eaglesoft), fee_schedule, fees, services,
appointment, appointment_provider, existing_services, planned_services, transactions_header,
transactions_detail, insurance_claim, paytype, adjustment_type, operatory_notes.

Eaglesoft conventions used:
- Patient IDs are numbers (`1001`–`1100`; `2001` is a non-patient guarantor). Provider IDs: `DR1`, `DR2`, `HY1`, `HY2`, `AS1`.
- Dates are SQL Anywhere style: `2026-03-09 09:00:00.000`.
- `sex` M/F; `marital_status` M/S/D/W; `status` A/I; `death_indicator` Y/N; `patient_status` N = non-patient.
- `prim_relationship` / `sec_relationship`: S self, W spouse, C child.
- Appointments: `classification` 1 = patient, 2 = block (lunch, meeting, closed); `arrival_status` 4 = completed, 5 = cancelled; `confirmation_status` 1 = confirmed. A past appointment with no arrival/walkout is a no-show.
- `planned_services.status`: P proposed, A accepted, R declined.
- Ledger: `transactions_header.type` S charge, P patient payment, I insurance payment, W write-off, R refund, A adjustment, D debit adjustment (the balance forward, impacts A). `amount` is **signed** (charges +, payments and credits −). `transactions_detail` says which patient and provider each line belongs to. A secondary insurance payment sits on the primary claim's `claim_id` with `paid_secondary`.
- `insurance_claim.prim_status` / `sec_status`: D done/received (adjudicated: paid, partly paid or denied), O open (sent, waiting). Sent dates carry the time sent.
- `fee_schedule` / `fees` hold the payer (contracted) schedules; the office's own prices are `services.fee`. Plans billed at office prices have no `fee_schedule`.

The package side follows iCoreOS's own Eaglesoft import (`ingest-eaglesoft.ts`) wherever it has a rule:
claim status (open = submitted; done = paid when insurance paid, else closed), primary provider
(the earliest provider block, so the hygienist on a hygiene visit), guarantor relationship
(spouse/child only when the guarantor is also the primary subscriber, else other), fee schedules
(payer schedules in network plus the "Office Fee Schedule" at UCR), the claim's billing provider
(`provider_on_insurance`), and the balance forward as a transfer.

**Honest limits.** Real Eaglesoft has ~300 tables. This covers the ones that carry the practice's
data and that iCoreOS reads, with the columns the importer uses, not every column Eaglesoft has.
Perio charts in Eaglesoft are stored as binary blobs, so **perio and the X-ray/document files are only
in the iCoreOS package**, not in the Eaglesoft CSVs.

## Size

100 patients + 1 non-patient guarantor · 5 providers · 4 operatories · 553 appointments (incl. 10 blocks)
· 1,144 procedures (16 planned) · 288 claims (2 secondary) · 1,859 ledger lines · 152 clinical notes
· 2 perio exams · 5 documents · 4 X-rays.

## Cases covered (see PATIENTS-AND-CASES.md for who)

- **Families:** guarantor + spouse + kids; single parent; a non-patient guarantor (mother of a Medicaid child); guardian links.
- **Insurance:** self-pay; PPO in-network with write-offs; out-of-network; indemnity; Medicaid; dual coverage with secondary claims; child on both parents' plans; terminated plan then a new plan.
- **Status:** active, inactive (with an opening balance from an old system), deceased, brand-new patient with only a future visit.
- **Names & contact:** accents, apostrophe, hyphenated, Vietnamese diacritics, very long names, preferred names, two "Michael Johnson"s, no contact info at all, do-not-text, Spanish/Vietnamese speakers, missing DOB (the 1 expected warning), blank chart number, age 96 and age 2.
- **Clinical:** exams, prophy, bitewings, sealants, fluoride, fillings with surfaces, root canal + build-up + crown, extraction → implant → implant crown, SRP in 4 quadrants → perio maintenance, emergency visit, primary-teeth child, planned 3-unit bridge, proposed/accepted/declined treatment, practice-only codes (WHITEN, NOSHOW).
- **Schedule:** completed, scheduled, confirmed, today, cancelled with reason, no-shows, lunch/meeting/office-closed blocks.
- **Money:** claims paid / partially paid / denied / still pending; cash, check, card, CareCredit; late payment; credit balance; refund; courtesy discount; 120+ day unpaid balance.
- **Alerts & recalls:** penicillin, latex, codeine allergies; premedication; diabetes; blood thinner; 6-month prophy, 3-month perio maintenance, bitewing and pano recalls.
- **CSV quoting:** a patient memo with line breaks, commas and double quotes.

## Check it

```bash
python3 icore_format/icoreos-data-schema/tools/validate.py Rojan-Testing-Data/icoreos-package/rojan-testing-data-2026-12-15
```
Expected: `VALID: 0 errors, 1 warnings` (the missing-DOB patient, on purpose).
