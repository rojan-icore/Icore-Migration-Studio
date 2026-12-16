# iCoreOS Import Package — data format spec (v1.0.0)

This is the shape iCoreOS expects practice data to arrive in when it is
migrated from another system. It covers one folder, one CSV per kind of
record, the files (documents, x-rays) beside them, and a `manifest.json` that
describes the delivery.

It is PMS-neutral: whoever extracts the data (a vendor export, our own
`pms-export` dumpers, a practice's IT person, a script) converts it into this
shape. Then one checker (`tools/validate.py`) says whether it is ready to load.

Every column is mapped to the iCoreOS table/column it lands in. The mapping
comes from `packages/backend/src/db/schema.ts` and
`packages/shared/src/enums.ts` in the icoreos repo (as of commit
`0209f854e82`, 2026-12-14).

## What's in this folder

| Path | What it is |
|---|---|
| [`START-HERE.md`](START-HERE.md) | Plain-language overview: what iCoreOS wants and why. |
| `README.md` | This spec: layout, rules, relationships. |
| [`FORMAT.md`](FORMAT.md) | **Start here.** The exact format on one page: folder tree, CSV rules, every file's header line, the manifest. |
| [`FIELDS.md`](FIELDS.md) | Every column of every file: type, required, allowed values, target iCoreOS column. |
| `schemas/*.schema.json` | JSON Schema (draft 2020-12) for each CSV row and for `manifest.json`. |
| `template/` | An empty package: every CSV with only its header row. Copy it and fill it in. |
| `example/` | A small complete package (one office, a family of three) that passes validation. |
| `tools/spec.py` | **Source of truth.** Schemas, FIELDS.md and the template are generated from it. |
| `tools/build.py` | Regenerates `schemas/`, `FIELDS.md`, `FORMAT.md`, `template/` and the importer's spec after editing `spec.py`. |
| `tools/make_manifest.py` | Fills in a package's manifest file list, row counts and checksums. |
| `tools/validate.py` | Checks a package (stdlib Python 3.8+). |

## Package layout

```
<package_id>/                         e.g. sample-family-dental-2026-12-15/
├── manifest.json                     required: who, from what system, when, file list + checksums
├── data/
│   ├── locations.csv                 required
│   ├── providers.csv                 required
│   ├── operatories.csv
│   ├── patients.csv                  required
│   ├── patient_guardians.csv
│   ├── payers.csv
│   ├── insurance_plans.csv
│   ├── insurance_policies.csv
│   ├── fee_schedules.csv
│   ├── appointments.csv              required
│   ├── procedures.csv                required
│   ├── claims.csv
│   ├── claim_procedures.csv
│   ├── ledger_transactions.csv       required
│   ├── tooth_conditions.csv
│   ├── perio_measurements.csv
│   ├── perio_tooth_findings.csv
│   ├── clinical_notes.csv
│   ├── patient_notes.csv
│   ├── medical_alerts.csv
│   ├── recalls.csv
│   ├── documents.csv
│   ├── imaging_exams.csv
│   └── imaging_images.csv
└── files/
    ├── documents/<patient_source_id>/<any file name>
    └── imaging/<patient_source_id>/<exam_source_id>/<any file name>
```

* Files not marked *required* may be left out. If a file is included, it must
  have the full header row, even if it has no data rows.
* No other files go in `data/`. Anything in `files/` must be referenced by a
  row in `documents.csv` or `imaging_images.csv`.
* Deliver the folder as one `.zip` (or `.tar.gz`) named `<package_id>.zip`.

## Format rules (apply to every CSV)

| Rule | Detail |
|---|---|
| Encoding | UTF-8, **no BOM**. |
| CSV dialect | RFC 4180: comma separator, `"` quoting, `""` for a quote inside a quoted value. Line breaks inside quoted note text are allowed. |
| Header | First row = column names exactly as in `FIELDS.md`. Any column order; no extra or missing columns. |
| Empty | An empty cell means "unknown / not set". Never write `NULL`, `N/A`, `0000-00-00`, `1900-01-01` or similar placeholders. |
| Whitespace | No leading/trailing spaces in values. |
| IDs | `source_id` = the source system's own stable ID for that row (text, ≤200 chars; ≤64 for offices). Unique within its file, the same in every re-delivery, never reused. Other files point to it via `*_source_id` columns. iCoreOS keeps it on the imported row (`source_id = standard:<file>:<id>`), so every row traces back to the source system. |
| Dates | `YYYY-MM-DD`. |
| Date-times | `YYYY-MM-DDTHH:MM:SS` = wall-clock time **at the office** (the `timezone` in `locations.csv`). An explicit offset (`-06:00`) or `Z` is also accepted. iCoreOS stores UTC. |
| Money | Dollars, `.` decimal point, ≤2 decimals, no `$` or `,` (`1250.5`, `1250.50`). Only `ledger_transactions.amount` may be negative. |
| Ledger sign | `amount` is **signed**: `+` = the patient owes more (charges, refunds), `−` = they owe less (payments, insurance payments, write-offs, credits). |
| Booleans | `true` / `false`. |
| Coded values | Lower-case values from the lists in `FIELDS.md` (e.g. `gender` = `male`, not `M` or `Male`). Map source codes before delivery. |
| Lists | Several values in one cell are separated by `\|` (`mesial\|occlusal`, `2\|3\|30`). |
| Teeth | Universal numbering: `1`–`32` permanent, `A`–`T` primary. Convert from FDI/Palmer first. |
| Surfaces | `whole`, `mesial`, `occlusal`, `distal`, `buccal`, `facial`, `lingual`, `incisal` (so `MOD` → `mesial\|occlusal\|distal`). |
| Phones | 10 digits, no punctuation. |
| Procedure codes | As billed (`D2392`). Practice-specific codes are allowed, but each must appear in `fee_schedules.csv`. |

## How the files link together

```mermaid
erDiagram
    locations ||--o{ operatories : has
    locations ||--o{ appointments : "booked at"
    providers ||--o{ appointments : "seen by"
    patients ||--o{ appointments : ""
    patients }o--o| patients : "guarantor_source_id"
    patients ||--o{ patient_guardians : ""
    payers ||--o{ insurance_plans : ""
    payers ||--o{ insurance_policies : ""
    insurance_plans ||--o{ insurance_policies : ""
    patients ||--o{ insurance_policies : "covered / subscriber"
    patients ||--o{ procedures : ""
    appointments ||--o{ procedures : "done / scheduled at"
    insurance_policies ||--o{ claims : "billed to"
    claims ||--o{ claim_procedures : lines
    procedures ||--o{ claim_procedures : "billed by"
    patients ||--o{ ledger_transactions : ""
    procedures ||--o| ledger_transactions : "charge for"
    claims ||--o{ ledger_transactions : "ins payment / write-off"
    patients ||--o{ tooth_conditions : ""
    patients ||--o{ perio_measurements : ""
    patients ||--o{ clinical_notes : ""
    patients ||--o{ patient_notes : ""
    patients ||--o{ medical_alerts : ""
    patients ||--o{ recalls : ""
    patients ||--o{ documents : ""
    patients ||--o{ imaging_exams : ""
    imaging_exams ||--o{ imaging_images : ""
```

**Load order** is the order of the files in the tree above. A file only points
to files listed before it. The exceptions are `patients → patients`
(guarantor) and `claims → claims` (secondary → primary).

## The important relationships, in words

1. **Families / accounts.** Everyone on an account is a row in `patients.csv`,
   including a guarantor or subscriber who is not a patient
   (`patient_status = non_patient`). Each member's `guarantor_source_id` points
   at the account holder. The holder points at themself or leaves it blank.
2. **Insurance has three layers.** `payers.csv` is the carrier (Delta Dental).
   `insurance_plans.csv` is the employer/group plan and its benefits.
   `insurance_policies.csv` is one patient's coverage on a plan, with rank,
   member ID and subscriber. The subscriber is either another row in
   `patients.csv` (`subscriber_source_id`) or named inline.
3. **Procedures are the clinical-financial spine.** Every completed procedure
   and every treatment-plan item is a row in `procedures.csv`. A completed
   procedure has a `charge` in `ledger_transactions.csv` (`procedure_source_id`)
   and, if billed, a line in `claim_procedures.csv` (`procedure_source_id`).
   Work done elsewhere that is only charted uses `provenance = pre_existing`
   and has no charge.
4. **Claim totals must reconcile.** `claims.total_amount` = the sum of its
   lines' `fee`. Insurance payments and write-offs in the ledger carry
   `claim_source_id`. Lines split from one check share a `payment_group_id`.
5. **Ledger mode** (in `manifest.json`):
   * `full_history`: every charge, payment, adjustment and write-off. The
     balance is the sum of `amount` per guarantor's family.
   * `balance_forward`: past lines are left out. Instead, one `charge`
     (owes) or `credit` (has credit) row per account, with
     `is_opening_balance = true`, dated the day before `cutover_date`.
6. **Charting is separate from procedures.** `tooth_conditions.csv` is the
   odontogram state (missing teeth, existing crowns, watches).
   `perio_measurements.csv` has six rows per tooth per exam, grouped by
   `exam_source_id`.
7. **Files.** Each document or image is a real file under `files/`, plus one
   row that gives its `file_path`. Add `sha256` whenever possible so the
   transfer can be checked.

## How to produce and check a package

```bash
cp -R template my-practice-2026-12-15        # start from the empty package
# ...fill data/*.csv and copy files into files/...
python3 tools/make_manifest.py my-practice-2026-12-15   # then edit practice/source/cutover_date in manifest.json
python3 tools/validate.py my-practice-2026-12-15
```

`validate.py` checks:
* the manifest, plus row counts and checksums for every listed file
* headers
* required values, types, lengths and allowed values
* unique `source_id`s
* every `*_source_id` reference resolves
* `end_at` is after `start_at`
* completed procedures have a date and provider
* policies identify a subscriber
* claim totals equal the sum of their lines
* image rows match their exam's patient
* attached files exist and match their sha256
* unusual ledger signs and missing DOBs are flagged as warnings

It exits with code 1 if there are any errors. If the `jsonschema` package is
installed, the manifest is also checked against `schemas/manifest.schema.json`.

The JSON Schemas can be used on their own with any JSON Schema validator.
Treat each CSV row as an object of strings keyed by header, with `""` for an
empty cell. Cross-file rules (references, totals, files) are only checked by
`validate.py`.

## Loading a package into iCoreOS

`packages/backend/src/scripts/ingest-standard-package.ts` loads a package into a
**new sandbox practice** on the sandbox database (`icoreos_demo`). Preview first,
then commit with the preview's plan hash:

```bash
npx tsx packages/backend/src/scripts/ingest-standard-package.ts --input=<package dir> --dry-run --actor-user-id=<usr_...>
npx tsx packages/backend/src/scripts/ingest-standard-package.ts --input=<package dir> --commit --actor-user-id=<usr_...> --approved-plan-hash=<planHash>
```

- The importer re-runs every check `validate.py` makes, then maps rows with
  `packages/backend/src/lib/standardImport/mapPackage.ts`. Every imported row
  carries `source_id = standard:<entity>:<source_id>`.
- The plan hash covers the manifest (which pins each CSV by sha256), the
  practice name, the actor and the mapped counts. A package imports once.
- Files upload first; then all rows land in one transaction that re-counts
  patients, appointments, procedures, claims, ledger lines, the ledger total
  and files, and rolls back on any difference.
- Appointments with no patient become schedule blocks. Image files become
  patient documents that iCoreOS groups into imaging exams after the commit.
- Free text runs through the PMS note privacy scrubber; SSNs, member ids and
  document filenames are field-encrypted. Output is ids and counts only.
- Practice codes that are not CDT codes are stored as given on procedures and
  fees; no practice-code rows are created for them.

`tools/build.py` also writes the importer's copy of the spec
(`packages/backend/src/lib/standardImport/spec.generated.ts`); a backend test
fails if it drifts from `schemas/`.

## Changing the spec

1. Edit `tools/spec.py`: add or change a field, or update an allowed-values
   list to match `packages/shared/src/enums.ts`.
2. Bump `SPEC_VERSION`. Use a minor version for new optional columns and a
   major version for anything that breaks an existing package.
3. Run `python3 tools/build.py`, then `python3 tools/make_manifest.py example && python3 tools/validate.py example`.

## Not covered in v1

The following have no file yet. They come through the PMS-specific importers
or are set up in iCoreOS after go-live:
* pre-authorizations (pre-determinations)
* lab cases
* payment plans
* membership plans
* referrals in/out
* prescriptions
* communication history (SMS/email)
* forms and their answers
* users/logins and roles
* practice settings
