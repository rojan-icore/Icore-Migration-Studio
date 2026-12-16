# iCoreOS data import format (spec 1.0.0)

This one file is the complete contract for getting a dental practice's data into
iCoreOS. It lists every file, column, allowed value, key and rule. A package that
follows it passes iCoreOS's checks; one that breaks any **error** rule below is refused
in full, and nothing is imported.

## 0. Brief for whoever builds the export (person or AI agent)

**Goal:** read the practice's data from its current system and write an *import package*:
a folder of CSV files plus `manifest.json` (and any documents/X-ray files) laid out
exactly as this document says.

**Done means:**
1. The folder matches §1 exactly: file names, folder names, no extra files in `data/`.
2. Every CSV follows §2 and §3: UTF-8 without BOM, a header row with **all** the file's
   columns (§5 gives each file's exact header line), values in the stated formats.
3. Every primary key is unique and every foreign key points to a row that exists (§4).
4. The cross-file rules in §6 hold.
5. `manifest.json` lists every CSV with its data-row count and sha256 (§7).
6. The checker, if you have it, reports `VALID: 0 errors` (§9).

**Mapping rules:**
- Map the source's codes to the lower-case allowed values listed per column (e.g. `M` → `male`).
  Never invent a value outside the list. If a source value has no clear match, use the
  column's `other`/`unknown` value when it has one; otherwise leave an optional cell blank.
- `source_id` is always the source system's own ID for that record, copied as text.
  Never generate random IDs: re-running the export must produce the same IDs.
- Blank means unknown. Never write `NULL`, `N/A`, `0`, `1900-01-01` as a placeholder.
- Leave out an optional file when the source doesn't have that data. If you include a file,
  it needs its full header row.
- Don't put patient data anywhere except inside the package.

## 1. Folder layout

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

## 2. CSV rules (every file)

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

## 3. Value types

Each column in §5 has one of these types.

| Type | How to write it |
|---|---|
| `string` | Free text. UTF-8. `max` gives the longest allowed length. |
| `id` | The source system's own stable identifier for the row (text, max 200). Must be unique within the file and never reused. |
| `ref` | A `source_id` from another file in the same package (named in the column description). |
| `date` | Calendar day, `YYYY-MM-DD`. |
| `datetime` | `YYYY-MM-DDTHH:MM:SS` on the practice's wall clock (the location's timezone), or with an explicit offset / `Z`. |
| `money` | Dollars with at most 2 decimals, `.` as decimal point, no `$` or thousands separator. May be negative only where stated. |
| `int` | Whole number. |
| `percent` | Whole number 0–100. |
| `bool` | `true` or `false`. |
| `enum` | Exactly one of the listed values (lower case). |
| `enum_list` | One or more listed values separated by `\|`. |
| `phone` | 10 US digits, no punctuation (e.g. `5125550101`). |
| `email` | An email address. |
| `state` | Two-letter US state code, upper case. |
| `zip` | `12345` or `12345-6789`. |
| `tooth` | Universal numbering: permanent `1`–`32`, primary `A`–`T`. |
| `tooth_list` | One or more `tooth` values separated by `\|`. |
| `code` | Procedure code as billed: CDT `D0000`–`D9999`, or the practice's own code. |
| `timezone` | IANA timezone name, e.g. `America/Chicago`. |
| `path` | Path of a file under `files/`, relative to the package root, using `/`. |
| `sha256` | 64 lower-case hex characters. |

## 4. Keys and relationships

- **Primary key (PK):** identifies a row; no two rows in the same file may share it.
  For 20 files it is `source_id`. The four files with no ID of their own use a
  combination of columns (listed below); blank parts count as a value.
- **Foreign key (FK):** a `*_source_id` column whose value must equal the `source_id`
  of a row in the named file. An optional FK left blank means "none".
  A list FK holds several IDs separated by `|`.
- **Unique:** no two rows may share the value.

### 4.1 Primary keys

| File | Primary key |
|---|---|
| `locations.csv` | `source_id` |
| `providers.csv` | `source_id` |
| `operatories.csv` | `source_id` |
| `patients.csv` | `source_id` |
| `patient_guardians.csv` | `guardian_source_id` + `dependent_source_id` |
| `payers.csv` | `source_id` |
| `insurance_plans.csv` | `source_id` |
| `insurance_policies.csv` | `source_id` |
| `fee_schedules.csv` | `schedule_name` + `code` + `location_source_id` + `provider_source_id` |
| `appointments.csv` | `source_id` |
| `procedures.csv` | `source_id` |
| `claims.csv` | `source_id` |
| `claim_procedures.csv` | `source_id` |
| `ledger_transactions.csv` | `source_id` |
| `tooth_conditions.csv` | `source_id` |
| `perio_measurements.csv` | `exam_source_id` + `tooth` + `site` |
| `perio_tooth_findings.csv` | `exam_source_id` + `tooth` |
| `clinical_notes.csv` | `source_id` |
| `patient_notes.csv` | `source_id` |
| `medical_alerts.csv` | `source_id` |
| `recalls.csv` | `source_id` |
| `documents.csv` | `source_id` |
| `imaging_exams.csv` | `source_id` |
| `imaging_images.csv` | `source_id` |

### 4.2 Every foreign key

| File | Column | Points to | Required |
|---|---|---|---|
| `providers.csv` | `billing_provider_source_id` | `providers.csv` → `source_id` | no |
| `providers.csv` | `location_source_ids` (`\|`-list) | `locations.csv` → `source_id` | no |
| `operatories.csv` | `location_source_id` | `locations.csv` → `source_id` | yes |
| `operatories.csv` | `assigned_provider_source_id` | `providers.csv` → `source_id` | no |
| `patients.csv` | `primary_location_source_id` | `locations.csv` → `source_id` | no |
| `patients.csv` | `preferred_provider_source_id` | `providers.csv` → `source_id` | no |
| `patients.csv` | `preferred_hygienist_source_id` | `providers.csv` → `source_id` | no |
| `patients.csv` | `guarantor_source_id` | `patients.csv` → `source_id` | no |
| `patient_guardians.csv` | `guardian_source_id` | `patients.csv` → `source_id` | yes |
| `patient_guardians.csv` | `dependent_source_id` | `patients.csv` → `source_id` | yes |
| `insurance_plans.csv` | `payer_source_id` | `payers.csv` → `source_id` | yes |
| `insurance_policies.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `insurance_policies.csv` | `payer_source_id` | `payers.csv` → `source_id` | yes |
| `insurance_policies.csv` | `plan_source_id` | `insurance_plans.csv` → `source_id` | no |
| `insurance_policies.csv` | `subscriber_source_id` | `patients.csv` → `source_id` | no |
| `fee_schedules.csv` | `location_source_id` | `locations.csv` → `source_id` | no |
| `fee_schedules.csv` | `provider_source_id` | `providers.csv` → `source_id` | no |
| `appointments.csv` | `location_source_id` | `locations.csv` → `source_id` | yes |
| `appointments.csv` | `patient_source_id` | `patients.csv` → `source_id` | no |
| `appointments.csv` | `provider_source_id` | `providers.csv` → `source_id` | no |
| `appointments.csv` | `hygienist_source_id` | `providers.csv` → `source_id` | no |
| `appointments.csv` | `operatory_source_id` | `operatories.csv` → `source_id` | no |
| `appointments.csv` | `primary_policy_source_id` | `insurance_policies.csv` → `source_id` | no |
| `procedures.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `procedures.csv` | `provider_source_id` | `providers.csv` → `source_id` | no |
| `procedures.csv` | `location_source_id` | `locations.csv` → `source_id` | no |
| `procedures.csv` | `appointment_source_id` | `appointments.csv` → `source_id` | no |
| `claims.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `claims.csv` | `policy_source_id` | `insurance_policies.csv` → `source_id` | yes |
| `claims.csv` | `location_source_id` | `locations.csv` → `source_id` | no |
| `claims.csv` | `rendering_provider_source_id` | `providers.csv` → `source_id` | no |
| `claims.csv` | `billing_provider_source_id` | `providers.csv` → `source_id` | no |
| `claims.csv` | `primary_claim_source_id` | `claims.csv` → `source_id` | no |
| `claim_procedures.csv` | `claim_source_id` | `claims.csv` → `source_id` | yes |
| `claim_procedures.csv` | `procedure_source_id` | `procedures.csv` → `source_id` | no |
| `claim_procedures.csv` | `provider_source_id` | `providers.csv` → `source_id` | no |
| `ledger_transactions.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `ledger_transactions.csv` | `procedure_source_id` | `procedures.csv` → `source_id` | no |
| `ledger_transactions.csv` | `claim_source_id` | `claims.csv` → `source_id` | no |
| `ledger_transactions.csv` | `claim_procedure_source_id` | `claim_procedures.csv` → `source_id` | no |
| `ledger_transactions.csv` | `appointment_source_id` | `appointments.csv` → `source_id` | no |
| `ledger_transactions.csv` | `provider_source_id` | `providers.csv` → `source_id` | no |
| `ledger_transactions.csv` | `location_source_id` | `locations.csv` → `source_id` | no |
| `tooth_conditions.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `tooth_conditions.csv` | `provider_source_id` | `providers.csv` → `source_id` | no |
| `perio_measurements.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `perio_measurements.csv` | `provider_source_id` | `providers.csv` → `source_id` | no |
| `perio_tooth_findings.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `clinical_notes.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `clinical_notes.csv` | `provider_source_id` | `providers.csv` → `source_id` | yes |
| `clinical_notes.csv` | `appointment_source_id` | `appointments.csv` → `source_id` | no |
| `clinical_notes.csv` | `procedure_source_ids` (`\|`-list) | `procedures.csv` → `source_id` | no |
| `patient_notes.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `patient_notes.csv` | `claim_source_id` | `claims.csv` → `source_id` | no |
| `patient_notes.csv` | `appointment_source_id` | `appointments.csv` → `source_id` | no |
| `medical_alerts.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `recalls.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `documents.csv` | `patient_source_id` | `patients.csv` → `source_id` | no |
| `documents.csv` | `location_source_id` | `locations.csv` → `source_id` | no |
| `documents.csv` | `claim_source_id` | `claims.csv` → `source_id` | no |
| `documents.csv` | `appointment_source_id` | `appointments.csv` → `source_id` | no |
| `imaging_exams.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |
| `imaging_exams.csv` | `location_source_id` | `locations.csv` → `source_id` | yes |
| `imaging_images.csv` | `exam_source_id` | `imaging_exams.csv` → `source_id` | yes |
| `imaging_images.csv` | `patient_source_id` | `patients.csv` → `source_id` | yes |

### 4.3 Unique columns (besides primary keys)

- `patients.csv`: `chart_number`

### 4.4 Diagram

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

### 4.5 The important relationships, in words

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

## 5. Files and columns

Files are listed in load order. **Req ✔** means the cell must be filled in every row;
every column must still appear in the header even when its cells are empty.

### 5.1 `data/locations.csv`: **required file**

Each physical office. Everything else is placed in one of these.

- Lands in iCoreOS table: `locations`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,name,timezone,address_line1,address_line2,city,state,zip,phone,fax,email,npi,tax_id,taxonomy_code,archived
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤64 chars) | ✔ | Office ID in the source system (≤64 characters). |
| `name` |  | `string` (≤128 chars) | ✔ | Office name as patients see it. |
| `timezone` |  | `timezone` | ✔ | Office timezone. Used to read every wall-clock datetime for this office. |
| `address_line1` |  | `string` (≤255 chars) |  |  |
| `address_line2` |  | `string` (≤255 chars) |  |  |
| `city` |  | `string` (≤128 chars) |  |  |
| `state` |  | `state` |  |  |
| `zip` |  | `zip` |  |  |
| `phone` |  | `phone` |  |  |
| `fax` |  | `phone` |  |  |
| `email` |  | `email` |  |  |
| `npi` |  | `string` (≤10 chars) |  | Type 2 (group) NPI, 10 digits. |
| `tax_id` |  | `string` (≤16 chars) |  | TIN/EIN as billed. |
| `taxonomy_code` |  | `string` (≤10 chars) |  |  |
| `archived` |  | `bool` |  | `true` if the office is closed. |

### 5.2 `data/providers.csv`: **required file**

Dentists, hygienists, assistants and billing entities. Every appointment, procedure and note author points here.

- Lands in iCoreOS table: `providers`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,first_name,middle_name,last_name,role,kind,specialty,npi,dea,state_license,license_state,email,color,billing_provider_source_id,location_source_ids,archived
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ | Provider ID or code in the source system. |
| `first_name` |  | `string` (≤128 chars) | ✔ |  |
| `middle_name` |  | `string` (≤128 chars) |  |  |
| `last_name` |  | `string` (≤128 chars) | ✔ |  |
| `role` |  | `enum`: `dentist_owner`, `dentist`, `hygienist`, `assistant` | ✔ |  |
| `kind` |  | `enum`: `clinician`, `billing_entity`, `non_clinical_staff` |  | Default `clinician`. Use `billing_entity` for a pay-to/billing-only provider and `non_clinical_staff` for front-desk users who own rows. |
| `specialty` |  | `enum`: `general`, `endodontics`, `periodontics`, `prosthodontics`, `oral_surgery`, `orthodontics`, `pediatric`, `other`, `unknown` |  | Default `general`. |
| `npi` |  | `string` (≤10 chars) |  | Type 1 (individual) NPI, 10 digits. |
| `dea` |  | `string` (≤12 chars) |  |  |
| `state_license` |  | `string` (≤64 chars) |  | License number. |
| `license_state` |  | `state` |  |  |
| `email` |  | `email` |  |  |
| `color` |  | `string` (≤32 chars) |  | Schedule colour, `#RRGGBB`. |
| `billing_provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  | Provider (in this file) that claims bill under. |
| `location_source_ids` | FK list → `locations.csv` | `string` |  | Offices this provider works at, `\|`-separated `locations.source_id`s. |
| `archived` |  | `bool` |  | `true` if no longer at the practice. |

### 5.3 `data/operatories.csv`: optional file

Chairs / rooms that appointments are booked into.

- Lands in iCoreOS table: `operatories`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,location_source_id,name,abbreviation,assigned_provider_source_id,sort_order,active
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `location_source_id` | FK → `locations.csv` | `ref` (≤200 chars) | ✔ | Office the chair is in. |
| `name` |  | `string` (≤64 chars) | ✔ |  |
| `abbreviation` |  | `string` (≤8 chars) |  |  |
| `assigned_provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  | Default provider for the chair. |
| `sort_order` |  | `int` |  | Left-to-right position on the schedule. |
| `active` |  | `bool` |  | Default `true`. |

### 5.4 `data/patients.csv`: **required file**

One row per person, including guarantors and subscribers who are not patients themselves (`patient_status` = `non_patient`).

- Lands in iCoreOS table: `patients`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,chart_number,first_name,middle_name,last_name,preferred_name,date_of_birth,gender,marital_status,patient_status,email,phone_mobile,phone_home,phone_work,address_line1,address_line2,city,state,zip,preferred_language,preferred_channel,do_not_text,do_not_call,do_not_email,primary_location_source_id,preferred_provider_source_id,preferred_hygienist_source_id,guarantor_source_id,guarantor_relationship,referral_source,emergency_contact_name,emergency_contact_relation,emergency_contact_phone,primary_physician_name,primary_physician_phone,pharmacy_name,pharmacy_phone,ssn,first_visit_date,notes
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ | Patient ID in the source system. |
| `chart_number` | unique | `string` (≤32 chars) |  | Chart number staff search by. Unique if given. |
| `first_name` |  | `string` (≤128 chars) | ✔ |  |
| `middle_name` |  | `string` (≤128 chars) |  |  |
| `last_name` |  | `string` (≤128 chars) | ✔ |  |
| `preferred_name` |  | `string` (≤128 chars) |  |  |
| `date_of_birth` |  | `date` |  | Strongly expected for every real patient. |
| `gender` |  | `enum`: `male`, `female`, `other`, `unknown` |  |  |
| `marital_status` |  | `enum`: `single`, `married`, `divorced`, `widowed`, `separated`, `other`, `unknown` |  |  |
| `patient_status` |  | `enum`: `active`, `inactive`, `prospect`, `non_patient`, `deceased`, `archived` |  | Default `active`. |
| `email` |  | `email` |  |  |
| `phone_mobile` |  | `phone` |  |  |
| `phone_home` |  | `phone` |  |  |
| `phone_work` |  | `phone` |  |  |
| `address_line1` |  | `string` (≤255 chars) |  |  |
| `address_line2` |  | `string` (≤255 chars) |  |  |
| `city` |  | `string` (≤128 chars) |  |  |
| `state` |  | `state` |  |  |
| `zip` |  | `zip` |  |  |
| `preferred_language` |  | `enum`: `english`, `spanish`, `vietnamese`, `mandarin`, `punjabi`, `hindi`, `arabic`, `russian`, `tagalog`, `korean`, `portuguese` |  | Default `english`. |
| `preferred_channel` |  | `enum`: `sms`, `email`, `phone` |  |  |
| `do_not_text` |  | `bool` |  |  |
| `do_not_call` |  | `bool` |  |  |
| `do_not_email` |  | `bool` |  |  |
| `primary_location_source_id` | FK → `locations.csv` | `ref` (≤200 chars) |  | Home office. |
| `preferred_provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  | Primary dentist. |
| `preferred_hygienist_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  |  |
| `guarantor_source_id` | FK → `patients.csv` | `ref` (≤200 chars) |  | Person responsible for the bill. Blank or own `source_id` = self. |
| `guarantor_relationship` |  | `enum`: `self`, `spouse`, `child`, `other` |  | Patient's relationship to the guarantor. |
| `referral_source` |  | `string` (≤255 chars) |  |  |
| `emergency_contact_name` |  | `string` (≤128 chars) |  |  |
| `emergency_contact_relation` |  | `string` (≤64 chars) |  |  |
| `emergency_contact_phone` |  | `phone` |  |  |
| `primary_physician_name` |  | `string` (≤128 chars) |  |  |
| `primary_physician_phone` |  | `phone` |  |  |
| `pharmacy_name` |  | `string` (≤128 chars) |  |  |
| `pharmacy_phone` |  | `phone` |  |  |
| `ssn` |  | `string` (≤9 chars) |  | 9 digits, no dashes. Stored encrypted; only the last 4 are shown. Leave blank unless the practice needs it. |
| `first_visit_date` |  | `date` |  |  |
| `notes` |  | `string` (≤65535 chars) |  | General patient note. |

### 5.5 `data/patient_guardians.csv`: optional file

Parents/guardians who may act for a dependent (portal, consent). Both people must be in patients.csv.

- Lands in iCoreOS table: `patient_guardians`
- Primary key: `guardian_source_id` + `dependent_source_id`

Header line (copy exactly):

```csv
guardian_source_id,dependent_source_id,access_type,is_emergency_contact
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `guardian_source_id` | PK, FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `dependent_source_id` | PK, FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `access_type` |  | `enum`: `full`, `view_only` |  | Default `full`. |
| `is_emergency_contact` |  | `bool` |  |  |

### 5.6 `data/payers.csv`: optional file

Insurance carriers. Required if insurance_plans.csv or insurance_policies.csv is present.

- Lands in iCoreOS table: `payers`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,name,edi_payer_id,payer_type,phone,claim_submission_address,website,timely_filing_days,paper_only
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ | Carrier ID in the source system. |
| `name` |  | `string` (≤128 chars) | ✔ |  |
| `edi_payer_id` |  | `string` (≤20 chars) |  | Electronic payer ID (e.g. `CDCA1`). Needed for e-claims. |
| `payer_type` |  | `enum`: `dental`, `medical` |  | Default `dental`. |
| `phone` |  | `phone` |  |  |
| `claim_submission_address` |  | `string` (≤255 chars) |  | Paper-claims mailing address, one line. |
| `website` |  | `string` (≤255 chars) |  |  |
| `timely_filing_days` |  | `int` |  |  |
| `paper_only` |  | `bool` |  |  |

### 5.7 `data/insurance_plans.csv`: optional file

Employer/group plans (benefit templates). Many patients' policies share one plan.

- Lands in iCoreOS table: `insurance_plans`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,payer_source_id,name,plan_type,group_number,employer_name,fee_schedule_name,annual_max,ortho_max,deductible,family_deductible,coinsurance_preventive,coinsurance_basic,coinsurance_major,benefit_renewal_month,note
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `payer_source_id` | FK → `payers.csv` | `ref` (≤200 chars) | ✔ |  |
| `name` |  | `string` (≤200 chars) | ✔ | Plan name (often the employer). |
| `plan_type` |  | `enum`: `ppo`, `dhmo`, `epo`, `indemnity`, `discount`, `medicaid`, `medicare`, `tricare`, `self_pay`, `other`, `unknown` |  | Default `unknown`. |
| `group_number` |  | `string` (≤64 chars) |  |  |
| `employer_name` |  | `string` (≤255 chars) |  |  |
| `fee_schedule_name` |  | `string` (≤64 chars) |  | Must match a `schedule_name` in fee_schedules.csv. |
| `annual_max` |  | `money` |  |  |
| `ortho_max` |  | `money` |  | Lifetime. |
| `deductible` |  | `money` |  | Individual. |
| `family_deductible` |  | `money` |  |  |
| `coinsurance_preventive` |  | `percent` |  | % the plan pays. |
| `coinsurance_basic` |  | `percent` |  |  |
| `coinsurance_major` |  | `percent` |  |  |
| `benefit_renewal_month` |  | `int` |  | 1–12. 1 = calendar year. |
| `note` |  | `string` (≤10000 chars) |  |  |

### 5.8 `data/insurance_policies.csv`: optional file

One row per patient per coverage (primary, secondary…).

- Lands in iCoreOS table: `insurance_policies`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,payer_source_id,plan_source_id,rank,member_id,group_number,group_name,status,plan_type,network_status,effective_date,termination_date,subscriber_relationship,subscriber_source_id,subscriber_first_name,subscriber_last_name,subscriber_dob,subscriber_gender,cob_type,annual_max,annual_max_used,deductible,deductible_met,ortho_max,ortho_max_used,coinsurance_preventive,coinsurance_basic,coinsurance_major,benefit_renewal_month,fee_schedule_name,assignment_of_benefits,release_info,plan_note
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ | The covered patient. |
| `payer_source_id` | FK → `payers.csv` | `ref` (≤200 chars) | ✔ |  |
| `plan_source_id` | FK → `insurance_plans.csv` | `ref` (≤200 chars) |  |  |
| `rank` |  | `enum`: `primary`, `secondary`, `tertiary`, `alternate` | ✔ |  |
| `member_id` |  | `string` (≤256 chars) |  | Subscriber ID on the card. |
| `group_number` |  | `string` (≤256 chars) |  |  |
| `group_name` |  | `string` (≤255 chars) |  |  |
| `status` |  | `enum`: `active`, `pending`, `terminated`, `unknown` |  | Default `active` when there is no termination date. |
| `plan_type` |  | `enum`: `ppo`, `dhmo`, `epo`, `indemnity`, `discount`, `medicaid`, `medicare`, `tricare`, `self_pay`, `other`, `unknown` |  |  |
| `network_status` |  | `enum`: `in_network`, `out_of_network`, `unknown` |  |  |
| `effective_date` |  | `date` |  |  |
| `termination_date` |  | `date` |  |  |
| `subscriber_relationship` |  | `enum`: `self`, `spouse`, `child`, `other` | ✔ | Patient's relationship to the subscriber. |
| `subscriber_source_id` | FK → `patients.csv` | `ref` (≤200 chars) |  | Subscriber's row in patients.csv. Required unless relationship is `self` or the subscriber name/DOB columns are filled. |
| `subscriber_first_name` |  | `string` (≤120 chars) |  | Only when the subscriber is not in patients.csv. |
| `subscriber_last_name` |  | `string` (≤120 chars) |  |  |
| `subscriber_dob` |  | `date` |  |  |
| `subscriber_gender` |  | `enum`: `male`, `female`, `other`, `unknown` |  |  |
| `cob_type` |  | `enum`: `standard`, `non_duplication`, `carve_out` |  | Default `standard`. |
| `annual_max` |  | `money` |  | Overrides the plan's. |
| `annual_max_used` |  | `money` |  | Used this benefit year at cut-over. |
| `deductible` |  | `money` |  |  |
| `deductible_met` |  | `money` |  | Met this benefit year at cut-over. |
| `ortho_max` |  | `money` |  |  |
| `ortho_max_used` |  | `money` |  |  |
| `coinsurance_preventive` |  | `percent` |  |  |
| `coinsurance_basic` |  | `percent` |  |  |
| `coinsurance_major` |  | `percent` |  |  |
| `benefit_renewal_month` |  | `int` |  | 1–12. |
| `fee_schedule_name` |  | `string` (≤64 chars) |  |  |
| `assignment_of_benefits` |  | `bool` |  |  |
| `release_info` |  | `bool` |  |  |
| `plan_note` |  | `string` (≤10000 chars) |  |  |

### 5.9 `data/fee_schedules.csv`: optional file

One row per schedule × procedure code (× office/provider when fees differ). Must include the office UCR schedule.

- Lands in iCoreOS table: `fee_schedules`
- Primary key: `schedule_name` + `code` + `location_source_id` + `provider_source_id`

Header line (copy exactly):

```csv
schedule_name,network_type,code,fee,location_source_id,provider_source_id,description,effective_from,effective_until
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `schedule_name` | PK | `string` (≤64 chars) | ✔ | e.g. `UCR`, `Delta PPO`. Referenced by plans/policies. |
| `network_type` |  | `enum`: `ucr`, `in_network`, `out_of_network`, `copay`, `fixed_benefit` | ✔ |  |
| `code` | PK | `code` | ✔ |  |
| `fee` |  | `money` | ✔ |  |
| `location_source_id` | PK, FK → `locations.csv` | `ref` (≤200 chars) |  | Only if this fee is for one office. |
| `provider_source_id` | PK, FK → `providers.csv` | `ref` (≤200 chars) |  | Only if this fee is for one provider. |
| `description` |  | `string` (≤255 chars) |  | Practice's description of the code. |
| `effective_from` |  | `date` |  |  |
| `effective_until` |  | `date` |  |  |

### 5.10 `data/appointments.csv`: **required file**

Past and future visits, plus schedule blocks (rows with no patient).

- Lands in iCoreOS table: `appointments`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,location_source_id,patient_source_id,provider_source_id,hygienist_source_id,operatory_source_id,start_at,end_at,status,cancelled_at,cancellation_reason,confirmed,block_label,color,notes,primary_policy_source_id
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `location_source_id` | FK → `locations.csv` | `ref` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) |  | Blank only for a schedule block (lunch, meeting). |
| `provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  | Dentist or hygienist the visit is booked with. |
| `hygienist_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  | Second provider (e.g. hygienist on a doctor visit). |
| `operatory_source_id` | FK → `operatories.csv` | `ref` (≤200 chars) |  |  |
| `start_at` |  | `datetime` | ✔ |  |
| `end_at` |  | `datetime` | ✔ | Must be after `start_at`. |
| `status` |  | `enum`: `scheduled`, `confirmed`, `checked_in`, `in_chair`, `completed`, `checked_out`, `cancelled`, `no_show`, `pending_reschedule`, `outcome_unknown`, `ready`, `financial_consult` | ✔ | Past visits whose outcome the source never recorded: `outcome_unknown` (not `no_show`). |
| `cancelled_at` |  | `datetime` |  |  |
| `cancellation_reason` |  | `string` (≤500 chars) |  |  |
| `confirmed` |  | `bool` |  |  |
| `block_label` |  | `string` (≤65535 chars) |  | Text for a schedule block (no patient). |
| `color` |  | `string` (≤7 chars) |  | `#RRGGBB`. |
| `notes` |  | `string` (≤65535 chars) |  | Appointment note. |
| `primary_policy_source_id` | FK → `insurance_policies.csv` | `ref` (≤200 chars) |  | Coverage billed for this visit. |

### 5.11 `data/procedures.csv`: **required file**

Every procedure: completed work (history), planned/treatment-plan work, and work charted as existing. Completed procedures produce the charges in ledger_transactions.csv.

- Lands in iCoreOS table: `treatment_plan_items`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,code,description,status,provenance,fee,tooth,teeth,surfaces,quadrant_or_arch,provider_source_id,location_source_id,appointment_source_id,service_date,planned_date,phase,priority,insurance_estimate,secondary_insurance_estimate,patient_estimate,discount,material,note
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `code` |  | `code` | ✔ |  |
| `description` |  | `string` (≤255 chars) |  |  |
| `status` |  | `enum`: `proposed`, `presented`, `accepted`, `declined`, `deferred`, `scheduled`, `completed`, `voided` | ✔ | `completed` = done here. `proposed`/`accepted`/… = treatment plan. |
| `provenance` |  | `enum`: `performed_here`, `pre_existing`, `legacy_unadjudicated` |  | `pre_existing` = work done elsewhere, charted only. Default `performed_here`. |
| `fee` |  | `money` | ✔ | Office fee for this line. |
| `tooth` |  | `tooth` |  |  |
| `teeth` |  | `tooth_list` |  | For multi-tooth work (bridges, quadrant SRP). |
| `surfaces` |  | `enum_list`: `whole`, `mesial`, `occlusal`, `distal`, `buccal`, `facial`, `lingual`, `incisal` |  |  |
| `quadrant_or_arch` |  | `string` (≤8 chars) |  | `UR`,`UL`,`LR`,`LL`,`U`,`L` when not tooth-specific. |
| `provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  | Provider who did (or will do) the work. Required when `status` = `completed`. |
| `location_source_id` | FK → `locations.csv` | `ref` (≤200 chars) |  |  |
| `appointment_source_id` | FK → `appointments.csv` | `ref` (≤200 chars) |  | Visit it was done at / scheduled for. |
| `service_date` |  | `date` |  | Date performed. Required when `status` = `completed`. |
| `planned_date` |  | `date` |  | Date added to the treatment plan. |
| `phase` |  | `int` |  | Treatment-plan phase/visit number. |
| `priority` |  | `int` |  | Order within the phase. |
| `insurance_estimate` |  | `money` |  | Primary estimate shown on the plan. |
| `secondary_insurance_estimate` |  | `money` |  |  |
| `patient_estimate` |  | `money` |  |  |
| `discount` |  | `money` |  |  |
| `material` |  | `enum`: `gold`, `silver`, `white` |  |  |
| `note` |  | `string` (≤65535 chars) |  |  |

### 5.12 `data/claims.csv`: optional file

Insurance claims (not pre-authorizations), with their current status.

- Lands in iCoreOS table: `claims`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,policy_source_id,location_source_id,status,service_date,submitted_at,total_amount,paid_amount,rendering_provider_source_id,billing_provider_source_id,primary_claim_source_id,payer_claim_number,pms_claim_number,prior_authorization_number,place_of_service,filing_code,narrative,remarks,denial_reason,closed_at
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `policy_source_id` | FK → `insurance_policies.csv` | `ref` (≤200 chars) | ✔ | Coverage the claim was sent to. |
| `location_source_id` | FK → `locations.csv` | `ref` (≤200 chars) |  |  |
| `status` |  | `enum`: `draft`, `waiting_to_send`, `submitted`, `in_review`, `on_hold`, `pending_primary`, `approved`, `paid`, `clearinghouse_accepted`, `clearinghouse_rejected`, `denied`, `appealed`, `resubmitted`, `closed`, `void`, `transmitting`, `partially_paid`, `no_pay`, `payer_no_record` | ✔ |  |
| `service_date` |  | `date` | ✔ | First date of service. |
| `submitted_at` |  | `datetime` |  |  |
| `total_amount` |  | `money` | ✔ | Billed total; must equal the sum of its lines' `fee`. |
| `paid_amount` |  | `money` |  | Paid so far. |
| `rendering_provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  |  |
| `billing_provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  |  |
| `primary_claim_source_id` | FK → `claims.csv` | `ref` (≤200 chars) |  | For a secondary claim: the primary claim. |
| `payer_claim_number` |  | `string` (≤64 chars) |  | Payer's claim control number. |
| `pms_claim_number` |  | `string` (≤64 chars) |  | Claim number shown in the source system. |
| `prior_authorization_number` |  | `string` (≤64 chars) |  |  |
| `place_of_service` |  | `string` (≤2 chars) |  | 2-digit POS code. Default `11`. |
| `filing_code` |  | `enum`: `dental`, `medical`, `medicaid`, `other` |  |  |
| `narrative` |  | `string` (≤65535 chars) |  |  |
| `remarks` |  | `string` (≤400 chars) |  |  |
| `denial_reason` |  | `string` (≤65535 chars) |  |  |
| `closed_at` |  | `datetime` |  |  |

### 5.13 `data/claim_procedures.csv`: optional file

Lines of each claim, with the payer's adjudication when known.

- Lands in iCoreOS table: `claim_procedures`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,claim_source_id,procedure_source_id,line_number,code,description,service_date,tooth,surfaces,provider_source_id,fee,insurance_estimate,allowed_amount,deductible,insurance_paid,writeoff,patient_portion,remarks
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `claim_source_id` | FK → `claims.csv` | `ref` (≤200 chars) | ✔ |  |
| `procedure_source_id` | FK → `procedures.csv` | `ref` (≤200 chars) |  | Procedure in procedures.csv this line bills. |
| `line_number` |  | `int` |  |  |
| `code` |  | `code` | ✔ |  |
| `description` |  | `string` (≤255 chars) |  |  |
| `service_date` |  | `date` |  |  |
| `tooth` |  | `tooth` |  |  |
| `surfaces` |  | `enum_list`: `whole`, `mesial`, `occlusal`, `distal`, `buccal`, `facial`, `lingual`, `incisal` |  |  |
| `provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  |  |
| `fee` |  | `money` | ✔ | Billed. |
| `insurance_estimate` |  | `money` |  |  |
| `allowed_amount` |  | `money` |  |  |
| `deductible` |  | `money` |  | Deductible applied by the payer. |
| `insurance_paid` |  | `money` |  |  |
| `writeoff` |  | `money` |  |  |
| `patient_portion` |  | `money` |  |  |
| `remarks` |  | `string` (≤65535 chars) |  | Payer remark codes / text. |

### 5.14 `data/ledger_transactions.csv`: **required file**

The patient ledger: charges, payments, adjustments, write-offs. For a balance-forward conversion, one `charge` (or `credit`) per guarantor with `is_opening_balance` = `true` is enough.

- Lands in iCoreOS table: `patient_transactions`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,kind,amount,posted_date,service_date,procedure_source_id,claim_source_id,claim_procedure_source_id,appointment_source_id,provider_source_id,location_source_id,payment_method,insurance_payment_rank,writeoff_reason,reference,payment_group_id,tooth,description,note,is_opening_balance
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ | Patient the line belongs to. |
| `kind` |  | `enum`: `charge`, `patient_payment`, `insurance_payment`, `adjustment_production`, `adjustment_collection`, `writeoff`, `refund`, `credit`, `transfer`, `deposit`, `unearned` | ✔ |  |
| `amount` |  | `money` (signed: may be negative) | ✔ | SIGNED: `+` = patient owes more (charges), `−` = owes less (payments, write-offs, credits). |
| `posted_date` |  | `date` | ✔ | Day it was entered/posted. |
| `service_date` |  | `date` |  | Production day for charges. |
| `procedure_source_id` | FK → `procedures.csv` | `ref` (≤200 chars) |  | For a charge: the completed procedure. |
| `claim_source_id` | FK → `claims.csv` | `ref` (≤200 chars) |  | For an insurance payment / write-off. |
| `claim_procedure_source_id` | FK → `claim_procedures.csv` | `ref` (≤200 chars) |  |  |
| `appointment_source_id` | FK → `appointments.csv` | `ref` (≤200 chars) |  |  |
| `provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  | Provider credited with the production/collection. |
| `location_source_id` | FK → `locations.csv` | `ref` (≤200 chars) |  |  |
| `payment_method` |  | `enum`: `cash`, `check`, `card`, `ach`, `eft`, `insurance`, `credit`, `other`, `carecredit`, `hfd`, `klarna`, `affirm`, `cherry`, `clerri`, `vyne_trellis`, `sunbit` |  | Expected for payments and refunds. |
| `insurance_payment_rank` |  | `enum`: `primary`, `secondary` |  | For insurance payments. |
| `writeoff_reason` |  | `enum`: `ppo_contractual`, `courtesy`, `bad_debt`, `denial`, `financing_fee`, `short_pay`, `plan_non_billable`, `benefit_max_met`, `late_filing` |  | For write-offs. |
| `reference` |  | `string` (≤128 chars) |  | Check number, card last 4, EFT trace. |
| `payment_group_id` |  | `string` (≤128 chars) |  | Same value on every line split from one payment / one insurance check. |
| `tooth` |  | `tooth` |  |  |
| `description` |  | `string` (≤255 chars) |  | Text shown on the ledger/statement. |
| `note` |  | `string` (≤65535 chars) |  |  |
| `is_opening_balance` |  | `bool` |  | `true` for a balance-forward line created for the conversion. |

### 5.15 `data/tooth_conditions.csv`: optional file

Odontogram: existing restorations, missing teeth, watches, etc. (separate from procedures).

- Lands in iCoreOS table: `tooth_conditions`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,tooth,condition,custom_label,surfaces,material,provenance,charted_date,provider_source_id,note
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `tooth` |  | `tooth` | ✔ |  |
| `condition` |  | `enum`: `healthy`, `caries`, `restored`, `veneer`, `crown`, `buildup`, `bridge`, `implant`, `missing`, `extracted`, `root_canal`, `sealant`, `watch`, `impacted`, `unerupted`, `space_maintainer`, `fractured`, `fused`, `pontic`, `abfraction`, `referred`, `peg_lateral`, `custom` | ✔ |  |
| `custom_label` |  | `string` (≤64 chars) |  | Required when `condition` = `custom`. |
| `surfaces` |  | `enum_list`: `whole`, `mesial`, `occlusal`, `distal`, `buccal`, `facial`, `lingual`, `incisal` |  | Default `whole`. |
| `material` |  | `enum`: `gold`, `silver`, `white` |  |  |
| `provenance` |  | `enum`: `existing`, `completed`, `planned` |  | Default `existing`. |
| `charted_date` |  | `date` |  |  |
| `provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  |  |
| `note` |  | `string` (≤65535 chars) |  |  |

### 5.16 `data/perio_measurements.csv`: optional file

Perio charting: one row per exam × tooth × site (6 sites per tooth).

- Lands in iCoreOS table: `perio_measurements`
- Primary key: `exam_source_id` + `tooth` + `site`

Header line (copy exactly):

```csv
exam_source_id,patient_source_id,exam_date,provider_source_id,tooth,site,pocket_depth,recession,bleeding,suppuration,plaque,calculus,mgj
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `exam_source_id` | PK | `string` (≤255 chars) | ✔ | Groups all rows of one perio exam. |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `exam_date` |  | `date` | ✔ |  |
| `provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) |  |  |
| `tooth` | PK | `tooth` | ✔ |  |
| `site` | PK | `enum`: `mesial_buccal`, `buccal`, `distal_buccal`, `mesial_lingual`, `lingual`, `distal_lingual` | ✔ |  |
| `pocket_depth` |  | `int` |  | mm. |
| `recession` |  | `int` |  | mm (gingival margin; negative = hyperplasia). |
| `bleeding` |  | `bool` |  |  |
| `suppuration` |  | `bool` |  |  |
| `plaque` |  | `bool` |  |  |
| `calculus` |  | `bool` |  |  |
| `mgj` |  | `int` |  | Mucogingival junction, mm. |

### 5.17 `data/perio_tooth_findings.csv`: optional file

Per-tooth perio findings for an exam (mobility, furcation).

- Lands in iCoreOS table: `perio_tooth_findings`
- Primary key: `exam_source_id` + `tooth`

Header line (copy exactly):

```csv
exam_source_id,patient_source_id,exam_date,tooth,mobility,furcation_buccal,furcation_lingual,furcation_mesial,furcation_distal
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `exam_source_id` | PK | `string` (≤255 chars) | ✔ | Same value as in perio_measurements.csv. |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `exam_date` |  | `date` | ✔ |  |
| `tooth` | PK | `tooth` | ✔ |  |
| `mobility` |  | `int` |  | 0–3. |
| `furcation_buccal` |  | `int` |  | 0–3. |
| `furcation_lingual` |  | `int` |  | 0–3. |
| `furcation_mesial` |  | `int` |  | 0–3. |
| `furcation_distal` |  | `int` |  | 0–3. |

### 5.18 `data/clinical_notes.csv`: optional file

Clinical / progress notes written by a provider.

- Lands in iCoreOS table: `chart_notes`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,provider_source_id,note_date,service_date,note_type,status,appointment_source_id,procedure_source_ids,tooth,code,content,signed_at
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `provider_source_id` | FK → `providers.csv` | `ref` (≤200 chars) | ✔ | Author. |
| `note_date` |  | `datetime` | ✔ | When written. |
| `service_date` |  | `date` |  | Visit date the note is about. |
| `note_type` |  | `enum`: `soap`, `progress`, `treatment_plan`, `clinical` |  | Default `progress`. |
| `status` |  | `enum`: `draft`, `pending_review`, `signed`, `amended`, `locked` |  | Imported notes are normally `locked`. |
| `appointment_source_id` | FK → `appointments.csv` | `ref` (≤200 chars) |  |  |
| `procedure_source_ids` | FK list → `procedures.csv` | `string` |  | `\|`-separated procedures.csv `source_id`s the note documents. |
| `tooth` |  | `tooth` |  |  |
| `code` |  | `code` |  |  |
| `content` |  | `string` (≤65535 chars) | ✔ | Full note text. |
| `signed_at` |  | `datetime` |  |  |

### 5.19 `data/patient_notes.csv`: optional file

Non-clinical account notes (billing, family, pop-ups, communication log).

- Lands in iCoreOS table: `patient_notes`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,category,content,created_at,author_name,claim_source_id,appointment_source_id,pinned
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `category` |  | `enum`: `general`, `administrative`, `billing`, `clinical_flag`, `family`, `legal`, `popup`, `hyg_recall`, `pending_treatment_followup`, `communication`, `personal` |  | Default `general`. `popup` shows when the chart opens. |
| `content` |  | `string` (≤65535 chars) | ✔ |  |
| `created_at` |  | `datetime` |  |  |
| `author_name` |  | `string` (≤255 chars) |  | Name of the staff member who wrote it. |
| `claim_source_id` | FK → `claims.csv` | `ref` (≤200 chars) |  |  |
| `appointment_source_id` | FK → `appointments.csv` | `ref` (≤200 chars) |  |  |
| `pinned` |  | `bool` |  |  |

### 5.20 `data/medical_alerts.csv`: optional file

Allergies, medications, medical conditions, premedication flags.

- Lands in iCoreOS table: `patient_medical_alerts`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,kind,value,severity,recorded_date,active,note
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `kind` |  | `enum`: `allergy`, `medication`, `condition`, `precaution`, `premedication` | ✔ |  |
| `value` |  | `string` (≤255 chars) | ✔ | e.g. `Penicillin`, `Lisinopril 10mg`, `Hypertension`. |
| `severity` |  | `enum`: `low`, `moderate`, `high`, `severe` |  |  |
| `recorded_date` |  | `date` |  | Blank = unknown. |
| `active` |  | `bool` |  | Default `true`. `false` = resolved / no longer taking. |
| `note` |  | `string` (≤65535 chars) |  |  |

### 5.21 `data/recalls.csv`: optional file

Recall / continuing-care schedule per patient.

- Lands in iCoreOS table: `patient_recalls`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,type,interval_months,interval_days,due_date,disabled
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `type` |  | `enum`: `prophy`, `perio_maint`, `exam`, `pano`, `fmx`, `bitewings` | ✔ |  |
| `interval_months` |  | `int` |  | Give months or days. |
| `interval_days` |  | `int` |  |  |
| `due_date` |  | `date` |  | Next due date in the source. |
| `disabled` |  | `bool` |  |  |

### 5.22 `data/documents.csv`: optional file

Scanned and attached files (forms, consents, insurance cards, EOBs, referral letters). Image studies go in imaging_*.csv instead.

- Lands in iCoreOS table: `documents`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,file_path,filename,kind,document_date,mime_type,sha256,location_source_id,claim_source_id,appointment_source_id,note
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) |  | Blank only for practice-level documents. |
| `file_path` |  | `path` | ✔ | e.g. `files/documents/P1001/consent-2024-03-01.pdf`. |
| `filename` |  | `string` (≤512 chars) | ✔ | Name shown to staff. |
| `kind` |  | `enum`: `xray`, `photo`, `patient_photo`, `intraoral`, `pano`, `ceph`, `video`, `intake_form`, `patient_record`, `consent`, `treatment_plan`, `insurance_card`, `id_card`, `referral`, `statement`, `eob`, `prescription`, `lab_slip`, `perio_chart`, `other` | ✔ |  |
| `document_date` |  | `datetime` |  | When the document was created/scanned. |
| `mime_type` |  | `string` (≤128 chars) |  | e.g. `application/pdf`. |
| `sha256` |  | `sha256` |  | Of the file bytes. |
| `location_source_id` | FK → `locations.csv` | `ref` (≤200 chars) |  |  |
| `claim_source_id` | FK → `claims.csv` | `ref` (≤200 chars) |  |  |
| `appointment_source_id` | FK → `appointments.csv` | `ref` (≤200 chars) |  |  |
| `note` |  | `string` (≤65535 chars) |  |  |

### 5.23 `data/imaging_exams.csv`: optional file

X-ray / photo studies (one row per exam: an FMX, a pano, a set of BWs).

- Lands in iCoreOS table: `imaging_exams`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,patient_source_id,location_source_id,exam_date,imaging_system,template,description
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ | Exam ID in the imaging system. |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ |  |
| `location_source_id` | FK → `locations.csv` | `ref` (≤200 chars) | ✔ |  |
| `exam_date` |  | `datetime` | ✔ |  |
| `imaging_system` |  | `string` (≤100 chars) | ✔ | Source software, e.g. `dexis`, `sidexis`, `romexis`, `eaglesoft`. |
| `template` |  | `string` (≤128 chars) |  | Mount/template name, e.g. `FMX 18`. |
| `description` |  | `string` (≤65535 chars) |  |  |

### 5.24 `data/imaging_images.csv`: optional file

Each image file in an exam.

- Lands in iCoreOS table: `documents + imaging_document_references`
- Primary key: `source_id`

Header line (copy exactly):

```csv
source_id,exam_source_id,patient_source_id,file_path,modality,teeth,mount_position,acquired_at,mime_type,sha256
```

| Column | Key | Type / allowed values | Req | Notes |
|---|---|---|---|---|
| `source_id` | PK | `id` (≤200 chars) | ✔ | Image ID in the imaging system. |
| `exam_source_id` | FK → `imaging_exams.csv` | `ref` (≤200 chars) | ✔ |  |
| `patient_source_id` | FK → `patients.csv` | `ref` (≤200 chars) | ✔ | Must match the exam's patient. |
| `file_path` |  | `path` | ✔ | e.g. `files/imaging/P1001/EX-1/BW-R.dcm`. |
| `modality` |  | `enum`: `intraoral_xray`, `bitewing`, `periapical`, `pano`, `ceph`, `cbct`, `intraoral_photo`, `extraoral_photo`, `other` | ✔ |  |
| `teeth` |  | `tooth_list` |  | Teeth visible in the image. |
| `mount_position` |  | `int` |  | Slot in the mount template. |
| `acquired_at` |  | `datetime` |  | Defaults to the exam date. |
| `mime_type` |  | `string` (≤128 chars) |  | e.g. `application/dicom`, `image/jpeg`. |
| `sha256` |  | `sha256` |  |  |

## 6. Cross-file rules

**Errors** (the whole package is refused):

- Each required file (`locations`, `providers`, `patients`, `appointments`, `procedures`,
  `ledger_transactions`) is present, even if it has no data rows.
- No file in `data/` other than the 24 listed; headers have exactly the file's columns
  (any order, none missing, none extra, none repeated); every row has as many cells as the header.
- Every value matches its type, allowed values and maximum length (§3, §5); no leading or
  trailing spaces; required cells are filled.
- Primary keys and unique columns are unique; every foreign key (including each item of a
  `|`-list) matches an existing `source_id` (§4).
- `appointments.csv`: `end_at` is after `start_at`.
- `procedures.csv`: a `completed` procedure with `provenance` blank or `performed_here` has
  both `service_date` and `provider_source_id`.
- `procedures.csv`: when `fee_schedules.csv` is included, a code that is not a CDT code
  (`D` + 4 digits) must appear in `fee_schedules.csv`.
- `insurance_policies.csv`: when `subscriber_relationship` is not `self`, give
  `subscriber_source_id`, or both `subscriber_first_name` and `subscriber_last_name`.
- `tooth_conditions.csv`: `condition` = `custom` needs `custom_label`.
- `claims.csv`: `total_amount` equals the sum of `fee` over the claim's rows in `claim_procedures.csv`.
- `imaging_images.csv`: `patient_source_id` is the same as on its exam in `imaging_exams.csv`.
- `documents.csv` / `imaging_images.csv`: `file_path` stays inside the package, the file
  exists, and its sha256 matches when `sha256` is given.
- `manifest.json` (§7): valid, lists every CSV present (and only those) with the right
  data-row count and sha256.

**Warnings** (imported, but check them):

- A CSV starts with a UTF-8 BOM.
- An appointment has no patient and no `block_label`.
- A CDT code in `procedures.csv` has no fee in `fee_schedules.csv`.
- A claim has no lines in `claim_procedures.csv`.
- A ledger line has the unusual sign for its kind (`charge` and `refund` are normally
  positive; `patient_payment`, `insurance_payment` and `writeoff` are normally negative).
- A `patient_payment` or `refund` has no `payment_method`.
- A ledger line is posted after the manifest's `cutover_date`.
- An active patient has no `date_of_birth`.
- A patient's guarantor has a different guarantor of their own (guarantor chains should be
  one level: point everyone in the family at the head of household).
- A file in `files/` is not referenced by any row.

## 7. `manifest.json`

Sits at the package root. Required keys: `spec_version`, `package_id`, `practice`, `source`, `extracted_at`, `files`.

| Key | Required | Format / meaning |
|---|---|---|
| `spec_version` | ✔ | Exactly `1.0.0`. |
| `package_id` | ✔ | Lower-case letters, digits and `-`, 3–81 characters, e.g. `smith-dental-2026-12-15`. Also the zip file's name. |
| `practice.name` | ✔ | The practice's name. |
| `practice.icoreos_tenant_id` |  | Only if iCoreOS gave you one: `tnt_` + 32 hex characters. |
| `practice.contact_email` |  | Who to contact about the data. |
| `source.system` | ✔ | The system the data came from, e.g. `eaglesoft`, `dentrix`, `opendental`, `curve`, `other`. |
| `source.version` |  | That system's version. |
| `source.imaging_system` |  | The imaging system the X-rays came from, e.g. `dexis`. |
| `extracted_at` | ✔ | When the data was taken, ISO 8601 with offset, e.g. `2026-12-15T18:00:00-06:00`. |
| `cutover_date` |  | First day the practice works in iCoreOS, `YYYY-MM-DD`. |
| `ledger_mode` |  | `full_history` (every ledger line) or `balance_forward` (one opening-balance line per guarantor). |
| `files` | ✔ | One entry per CSV in `data/`: `name` (e.g. `patients.csv`), `rows` (data rows, header not counted), `sha256` (64 lower-case hex characters of the file's bytes). |
| `attachments` |  | `file_count` and `total_bytes` of everything under `files/`. |
| `notes` |  | Free text for iCoreOS (no patient data). |

No other keys are allowed. Example (from the sample package; `files` shortened):

```json
{
  "spec_version": "1.0.0",
  "package_id": "sample-family-dental-2026-12-15",
  "practice": {
    "name": "Sample Family Dental"
  },
  "source": {
    "system": "other",
    "version": "n/a",
    "imaging_system": "dexis"
  },
  "extracted_at": "2026-12-15T18:00:00-06:00",
  "cutover_date": "2026-12-15",
  "ledger_mode": "full_history",
  "files": [
    {
      "name": "locations.csv",
      "rows": 1,
      "sha256": "fc61f6d2065d563605a073c297e08bd3fa521c676845b805c31b15e242072582"
    },
    {
      "name": "providers.csv",
      "rows": 2,
      "sha256": "df18bf7375205b7815630727149a2069a73d6344da7a02a46ccb539138132ce5"
    },
    {
      "name": "operatories.csv",
      "rows": 2,
      "sha256": "cdcae6a13b12d168539b3dacd6feaf27bed4ec0ba80375b0c812416992f0a7fe"
    }
  ],
  "attachments": {
    "file_count": 3,
    "total_bytes": 98
  }
}
```

## 8. Complete worked example

A tiny practice that passes every check: one office, two providers, a family of three,
insurance, a paid claim, perio, notes, a document and two X-rays. The image and document
files themselves are placeholders (`files/documents/P1001/insurance-card-front.jpg`,
`files/imaging/P1002/EX-1/BW-left.jpg`, `files/imaging/P1002/EX-1/BW-right.jpg`).

`data/locations.csv`

```csv
source_id,name,timezone,address_line1,address_line2,city,state,zip,phone,fax,email,npi,tax_id,taxonomy_code,archived
1,Sample Family Dental,America/Chicago,742 Oak Street,,Austin,TX,78701,5125550100,,,1234567893,74-1234567,,
```

`data/providers.csv`

```csv
source_id,first_name,middle_name,last_name,role,kind,specialty,npi,dea,state_license,license_state,email,color,billing_provider_source_id,location_source_ids,archived
DR1,Alex,,Rivera,dentist_owner,clinician,general,1588667638,,TX12345,TX,,#2E86DE,DR1,1,
HY1,Jordan,,Lee,hygienist,,general,,,,,,#27AE60,,1,
```

`data/operatories.csv`

```csv
source_id,location_source_id,name,abbreviation,assigned_provider_source_id,sort_order,active
OP1,1,Op 1,OP1,DR1,1,true
OP2,1,Hygiene 1,HYG1,HY1,2,true
```

`data/patients.csv`

```csv
source_id,chart_number,first_name,middle_name,last_name,preferred_name,date_of_birth,gender,marital_status,patient_status,email,phone_mobile,phone_home,phone_work,address_line1,address_line2,city,state,zip,preferred_language,preferred_channel,do_not_text,do_not_call,do_not_email,primary_location_source_id,preferred_provider_source_id,preferred_hygienist_source_id,guarantor_source_id,guarantor_relationship,referral_source,emergency_contact_name,emergency_contact_relation,emergency_contact_phone,primary_physician_name,primary_physician_phone,pharmacy_name,pharmacy_phone,ssn,first_visit_date,notes
P1000,1000,James,,Chen,,1972-11-28,male,married,active,james.chen@example.com,5125550102,,,2100 Maple Ave,,Round Rock,TX,78664,,sms,,,,1,DR1,,P1000,self,,,,,,,,,,2019-04-02,
P1001,1001,Maria,,Chen,,1975-03-12,female,married,active,maria.chen@example.com,5125550103,,,2100 Maple Ave,,Round Rock,TX,78664,english,,,,,1,DR1,HY1,P1000,spouse,,,,,,,,,,,
P1002,1002,Lily,,Chen,,2014-07-04,female,,active,,,5125550104,,2100 Maple Ave,,Round Rock,TX,78664,,,,,,1,DR1,,P1000,child,,Maria Chen,Mother,5125550103,,,,,,,
```

`data/patient_guardians.csv`

```csv
guardian_source_id,dependent_source_id,access_type,is_emergency_contact
P1001,P1002,full,true
```

`data/payers.csv`

```csv
source_id,name,edi_payer_id,payer_type,phone,claim_submission_address,website,timely_filing_days,paper_only
CAR-7,Delta Dental of Texas,CDTX1,dental,8005550199,,,365,
```

`data/insurance_plans.csv`

```csv
source_id,payer_source_id,name,plan_type,group_number,employer_name,fee_schedule_name,annual_max,ortho_max,deductible,family_deductible,coinsurance_preventive,coinsurance_basic,coinsurance_major,benefit_renewal_month,note
PLAN-55,CAR-7,Acme Corp PPO,ppo,GRP-2201,Acme Corp,Delta PPO,1500,,50,150,100,80,50,1,
```

`data/insurance_policies.csv`

```csv
source_id,patient_source_id,payer_source_id,plan_source_id,rank,member_id,group_number,group_name,status,plan_type,network_status,effective_date,termination_date,subscriber_relationship,subscriber_source_id,subscriber_first_name,subscriber_last_name,subscriber_dob,subscriber_gender,cob_type,annual_max,annual_max_used,deductible,deductible_met,ortho_max,ortho_max_used,coinsurance_preventive,coinsurance_basic,coinsurance_major,benefit_renewal_month,fee_schedule_name,assignment_of_benefits,release_info,plan_note
POL-1,P1000,CAR-7,PLAN-55,primary,DD1001002,GRP-2201,,active,ppo,in_network,2022-01-01,,self,P1000,,,,,,,0,,0,,,,,,,,,,
POL-2,P1001,CAR-7,PLAN-55,primary,DD1001002,GRP-2201,,active,ppo,in_network,2022-01-01,,spouse,P1000,,,,,,,146,,0,,,,,,,,,,
POL-3,P1002,CAR-7,PLAN-55,primary,DD1001002,GRP-2201,,active,ppo,in_network,2022-01-01,,child,P1000,,,,,,,,,,,,,,,,,,,
```

`data/fee_schedules.csv`

```csv
schedule_name,network_type,code,fee,location_source_id,provider_source_id,description,effective_from,effective_until
UCR,ucr,D0120,65,,,Periodic oral evaluation,,
UCR,ucr,D1110,120,,,Prophylaxis - adult,,
UCR,ucr,D0274,85,,,Bitewings - four films,,
UCR,ucr,D2392,245,,,"Resin composite - two surfaces, posterior",,
UCR,ucr,D1120,90,,,Prophylaxis - child,,
UCR,ucr,D0272,55,,,Bitewings - two films,,
UCR,ucr,D2750,1250,,,Crown - porcelain fused to high noble metal,,
Delta PPO,in_network,D0120,46,,,,,
Delta PPO,in_network,D1110,82,,,,,
Delta PPO,in_network,D0274,60,,,,,
Delta PPO,in_network,D2392,168,,,,,
Delta PPO,in_network,D1120,62,,,,,
Delta PPO,in_network,D0272,40,,,,,
```

`data/appointments.csv`

```csv
source_id,location_source_id,patient_source_id,provider_source_id,hygienist_source_id,operatory_source_id,start_at,end_at,status,cancelled_at,cancellation_reason,confirmed,block_label,color,notes,primary_policy_source_id
A-500,1,P1001,HY1,,OP2,2026-11-03T09:00:00,2026-11-03T10:00:00,completed,,,,,,,POL-2
A-501,1,P1001,DR1,,OP1,2027-01-12T14:00:00,2027-01-12T15:00:00,scheduled,,,false,,,Filling #19 MO,POL-2
A-502,1,P1002,HY1,,OP2,2026-10-14T15:30:00,2026-10-14T16:15:00,no_show,,,,,,,
A-503,1,,DR1,,OP1,2027-01-12T12:00:00,2027-01-12T13:00:00,scheduled,,,,Lunch,,,
A-504,1,P1002,HY1,,OP2,2026-12-01T15:30:00,2026-12-01T16:15:00,completed,,,,,,,POL-3
```

`data/procedures.csv`

```csv
source_id,patient_source_id,code,description,status,provenance,fee,tooth,teeth,surfaces,quadrant_or_arch,provider_source_id,location_source_id,appointment_source_id,service_date,planned_date,phase,priority,insurance_estimate,secondary_insurance_estimate,patient_estimate,discount,material,note
PR-1,P1001,D0120,Periodic oral evaluation,completed,,65,,,,,DR1,1,A-500,2026-11-03,,,,,,,,,
PR-2,P1001,D1110,Prophylaxis - adult,completed,,120,,,,,HY1,1,A-500,2026-11-03,,,,,,,,,
PR-3,P1001,D0274,Bitewings - four films,completed,,85,,,,,HY1,1,A-500,2026-11-03,,,,,,,,,
PR-4,P1001,D2392,"Resin composite - two surfaces, posterior",scheduled,,245,19,,mesial|occlusal,,DR1,1,A-501,,2026-11-03,1,1,134.40,,33.60,,white,
PR-5,P1001,D2750,Crown - porcelain fused to high noble,completed,pre_existing,0,30,,,,,,,,,,,,,,,,
PR-6,P1002,D1120,Prophylaxis - child,completed,,90,,,,,HY1,1,A-504,2026-12-01,,,,,,,,,
PR-7,P1002,D0272,Bitewings - two films,completed,,55,,,,,HY1,1,A-504,2026-12-01,,,,,,,,,
```

`data/claims.csv`

```csv
source_id,patient_source_id,policy_source_id,location_source_id,status,service_date,submitted_at,total_amount,paid_amount,rendering_provider_source_id,billing_provider_source_id,primary_claim_source_id,payer_claim_number,pms_claim_number,prior_authorization_number,place_of_service,filing_code,narrative,remarks,denial_reason,closed_at
CL-900,P1001,POL-2,1,paid,2026-11-03,2026-11-03T17:05:00,270,188,DR1,DR1,,2026310000123,900,,11,dental,,,,
```

`data/claim_procedures.csv`

```csv
source_id,claim_source_id,procedure_source_id,line_number,code,description,service_date,tooth,surfaces,provider_source_id,fee,insurance_estimate,allowed_amount,deductible,insurance_paid,writeoff,patient_portion,remarks
CP-1,CL-900,PR-1,1,D0120,,2026-11-03,,,DR1,65,46,46,0,46,19,0,
CP-2,CL-900,PR-2,2,D1110,,2026-11-03,,,HY1,120,82,82,0,82,38,0,
CP-3,CL-900,PR-3,3,D0274,,2026-11-03,,,HY1,85,60,60,0,60,25,0,
```

`data/ledger_transactions.csv`

```csv
source_id,patient_source_id,kind,amount,posted_date,service_date,procedure_source_id,claim_source_id,claim_procedure_source_id,appointment_source_id,provider_source_id,location_source_id,payment_method,insurance_payment_rank,writeoff_reason,reference,payment_group_id,tooth,description,note,is_opening_balance
T-1,P1001,charge,65.00,2026-11-03,2026-11-03,PR-1,,,A-500,DR1,1,,,,,,,D0120 Periodic oral evaluation,,
T-2,P1001,charge,120.00,2026-11-03,2026-11-03,PR-2,,,A-500,HY1,1,,,,,,,,,
T-3,P1001,charge,85.00,2026-11-03,2026-11-03,PR-3,,,A-500,HY1,1,,,,,,,,,
T-4,P1001,insurance_payment,-188.00,2026-11-24,,,CL-900,,,DR1,1,eft,primary,,TRN 1234567890,EFT-1234567890,,,,
T-5,P1001,writeoff,-82.00,2026-11-24,,,CL-900,,,,1,,,ppo_contractual,,EFT-1234567890,,,,
T-6,P1002,charge,90.00,2026-12-01,2026-12-01,PR-6,,,A-504,HY1,1,,,,,,,,,
T-7,P1002,charge,55.00,2026-12-01,2026-12-01,PR-7,,,A-504,HY1,1,,,,,,,,,
T-8,P1002,patient_payment,-25.00,2026-12-01,,,,,,,1,card,,,VISA 4242,,,Copay,,
T-9,P1000,charge,40.00,2026-12-14,,,,,,,,,,,,,,Balance forward from prior system,,true
```

`data/tooth_conditions.csv`

```csv
source_id,patient_source_id,tooth,condition,custom_label,surfaces,material,provenance,charted_date,provider_source_id,note
TC-1,P1001,30,crown,,whole,,existing,2023-05-10,,
TC-2,P1001,1,missing,,,,existing,,,
TC-3,P1001,19,caries,,mesial|occlusal,,existing,2026-11-03,DR1,
```

`data/perio_measurements.csv`

```csv
exam_source_id,patient_source_id,exam_date,provider_source_id,tooth,site,pocket_depth,recession,bleeding,suppuration,plaque,calculus,mgj
PX-1,P1001,2026-11-03,HY1,3,distal_buccal,3,0,false,,,,
PX-1,P1001,2026-11-03,HY1,3,buccal,2,0,false,,,,
PX-1,P1001,2026-11-03,HY1,3,mesial_buccal,3,0,true,,,,
PX-1,P1001,2026-11-03,HY1,3,distal_lingual,4,0,true,,,,
PX-1,P1001,2026-11-03,HY1,3,lingual,3,0,false,,,,
PX-1,P1001,2026-11-03,HY1,3,mesial_lingual,3,0,false,,,,
```

`data/perio_tooth_findings.csv`

```csv
exam_source_id,patient_source_id,exam_date,tooth,mobility,furcation_buccal,furcation_lingual,furcation_mesial,furcation_distal
PX-1,P1001,2026-11-03,3,0,1,,,
```

`data/clinical_notes.csv`

```csv
source_id,patient_source_id,provider_source_id,note_date,service_date,note_type,status,appointment_source_id,procedure_source_ids,tooth,code,content,signed_at
N-1,P1001,HY1,2026-11-03T10:02:00,2026-11-03,progress,locked,A-500,PR-1|PR-2|PR-3,,,"Prophy, 4BW taken. Light plaque, localized bleeding #3 DL. Caries noted #19 MO, tx planned. OHI given.",2026-11-03T10:05:00
```

`data/patient_notes.csv`

```csv
source_id,patient_source_id,category,content,created_at,author_name,claim_source_id,appointment_source_id,pinned
PN-1,P1001,popup,Prefers afternoon appointments.,2024-02-10T11:00:00,Front Desk,,,
PN-2,P1000,billing,Guarantor for family; send statements by email.,2025-01-05T09:30:00,,,,
```

`data/medical_alerts.csv`

```csv
source_id,patient_source_id,kind,value,severity,recorded_date,active,note
MA-1,P1001,allergy,Penicillin,high,2019-04-02,true,
MA-2,P1000,medication,Lisinopril 10mg,,2025-06-01,true,
MA-3,P1000,condition,Hypertension,moderate,,true,
```

`data/recalls.csv`

```csv
source_id,patient_source_id,type,interval_months,interval_days,due_date,disabled
R-1,P1001,prophy,6,,2027-05-03,
R-2,P1001,bitewings,12,,2027-11-03,
R-3,P1002,prophy,6,,2027-06-01,
```

`data/documents.csv`

```csv
source_id,patient_source_id,file_path,filename,kind,document_date,mime_type,sha256,location_source_id,claim_source_id,appointment_source_id,note
D-1,P1001,files/documents/P1001/insurance-card-front.jpg,Insurance card (front).jpg,insurance_card,2024-02-10T11:05:00,image/jpeg,bc060f33618c57a6be1ef399033f0ee63e3a69bdd332bdd08335332f691cd14c,1,,,
```

`data/imaging_exams.csv`

```csv
source_id,patient_source_id,location_source_id,exam_date,imaging_system,template,description
EX-1,P1002,1,2026-12-01T15:40:00,dexis,2 BW,Bitewings
```

`data/imaging_images.csv`

```csv
source_id,exam_source_id,patient_source_id,file_path,modality,teeth,mount_position,acquired_at,mime_type,sha256
IMG-1,EX-1,P1002,files/imaging/P1002/EX-1/BW-right.jpg,bitewing,2|3|30|31,1,,image/jpeg,c6b7948e88495e94604fd0251ba45be2e77eacecdc0b137970ee7b1828af3859
IMG-2,EX-1,P1002,files/imaging/P1002/EX-1/BW-left.jpg,bitewing,14|15|18|19,2,,image/jpeg,59cab4bd55aded8f7a1ac8a5e1e1dfcebe41e78e3c344db81cf7e8301c227a58
```

## 9. Checking a package

The format folder (`icoreos-import-format-1.0.0.zip`) includes two scripts (Python 3.8+, no installs):

```bash
python3 tools/make_manifest.py <package dir>   # fills in manifest.json files/rows/sha256 and attachments
python3 tools/validate.py <package dir>        # lists every error/warning as file:line; must end VALID: 0 errors
```

Without the scripts, compute each CSV's sha256 over its exact bytes (for example
`shasum -a 256 data/patients.csv`) and count its data rows (lines after the header,
counting a quoted multi-line value as one row).

Deliver the folder zipped as `<package_id>.zip`. iCoreOS runs the same checks again before
it imports anything.
