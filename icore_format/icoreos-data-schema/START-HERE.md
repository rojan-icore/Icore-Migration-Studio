# How iCoreOS wants practice data: the short version

iCoreOS takes a practice's data as **one zipped folder of CSV files**, plus a
cover sheet (`manifest.json`) and the scanned documents and X-rays.

Read this first, then:

- `FORMAT.md`: the exact format on one page, with every file's header line and keys.
- `FIELDS.md`: what every column means and its allowed values.
- `example/`: a complete tiny practice that passes the checks.
- `template/`: a blank set of files to fill in.

## 1. The folder (send it as a .zip)

```
smith-dental-2026-12-15/          ← the package (zip this folder)
├── manifest.json                  ← cover sheet: practice, old system, date, list of files
├── data/                          ← the records, one CSV per kind of record
│   ├── locations.csv
│   ├── providers.csv
│   ├── patients.csv
│   ├── appointments.csv
│   ├── procedures.csv
│   ├── ledger_transactions.csv
│   └── … optional extras
└── files/                         ← the actual PDFs and images
    ├── documents/<patient id>/insurance-card.jpg
    └── imaging/<patient id>/<exam id>/bitewing-left.jpg
```

## 2. CSV files

Each file in `data/` is a table saved as text: one record per line, commas
between columns. It opens in Excel. Save it as **CSV UTF-8**.

```csv
source_id,first_name,last_name,date_of_birth,gender,phone_mobile,guarantor_source_id
P1000,James,Chen,1972-11-28,male,5125550102,P1000
P1001,Maria,Chen,1975-03-12,female,5125550103,P1000
```

- **Row 1 is the header:** column names spelled exactly as in `FORMAT.md`.
  Include every column, even ones you leave empty.
- **Every other row is one record.**

## 3. Which files

**Required (6).** Without these there's no practice to run:

| File | One row = |
|---|---|
| `locations.csv` | one office (with its timezone) |
| `providers.csv` | one dentist, hygienist or assistant |
| `patients.csv` | one patient |
| `appointments.csv` | one booking, past or future (a row with no patient is a schedule block, e.g. Lunch) |
| `procedures.csv` | one procedure, done or planned |
| `ledger_transactions.csv` | one money line (charge, payment, write-off…) |

**Optional (18).** Send them if the old system has the data:

- **Insurance:** payers, insurance plans, insurance policies, fee schedules, claims, claim lines
- **Clinical:** tooth conditions, perio charting, clinical notes, medical alerts
- **Front desk:** operatories, guardians, patient notes, recalls
- **Files:** documents, imaging exams, imaging images

## 4. How the files link together (keys)

- **Primary key: `source_id`.** Every row has an ID copied from the old system
  (patient `P1001`). It must be unique within its file and never reused.
- **Foreign keys: columns ending in `_source_id`.** These point to a row in
  another file. An appointment with `patient_source_id = P1001` belongs to
  patient P1001 in `patients.csv`. A link to an ID that doesn't exist makes
  iCoreOS refuse the package, and it tells you the file and line.
- **Four files have no ID of their own.** In these, a combination of columns
  must be unique instead:
  - fee schedules: schedule + code + office + provider
  - perio measurements: exam + tooth + site
  - perio tooth findings: exam + tooth
  - guardians: guardian + dependent

```
locations ← providers ← appointments → patients ← procedures
                                         ↑    ↑
                              insurance_policies  ledger_transactions
```

## 5. How to write values

| Kind | Write it like | Not like |
|---|---|---|
| Date | `2026-12-01` | `12/1/26` |
| Date + time | `2026-12-01T09:30:00` (office's local time) | `9:30 AM` |
| Money | `120.00` | `$120` |
| Ledger amount | `+` = patient owes more, `-` = owes less | |
| Yes / no | `true` / `false` | `Y`, `1` |
| Coded values | `male`, `completed`, `scheduled` | `M`, `C`, `Male` |
| Phone | `5125550102` | `(512) 555-0102` |
| Tooth | `1`–`32` adult, `A`–`T` baby | `11` (FDI) |
| Several values in one cell | `mesial\|occlusal` | `MO` |
| Unknown | leave the cell blank | `NULL`, `N/A`, `1900-01-01` |

## 6. The cover sheet: manifest.json

```json
{
  "spec_version": "1.0.0",
  "package_id": "smith-dental-2026-12-15",
  "practice": { "name": "Smith Dental" },
  "source": { "system": "dentrix" },
  "extracted_at": "2026-12-15T18:00:00-06:00",
  "files": [ { "name": "patients.csv", "rows": 1243, "sha256": "…" } ]
}
```

It lists every CSV with its row count and a fingerprint (sha256), so iCoreOS can
tell whether a file is missing or changed. You don't write it by hand; run
the tool in step 7.

## 7. Check it, then send it

```bash
python3 tools/make_manifest.py <your package folder>
python3 tools/validate.py <your package folder>     # must end with: VALID: 0 errors
```

Then zip the folder as `<package_id>.zip`.

## 8. What iCoreOS does with it

1. **Checks everything:** the columns, the values, and that every link points to a
   real row. One error and nothing is imported; you get a list of file:line problems.
2. **Previews** what will land: number of patients, appointments, ledger total…
3. **Imports all of it in one step.** Either everything goes in or nothing does.
   The old IDs are kept, so every record traces back to the source system.
