# pms2icore

Python 3.11+ command-line converter for dental PMS CSV exports. It profiles a source folder, asks OpenAI for **mapping specifications only**, applies those specifications locally, and creates an iCoreOS Import Package with all 24 CSV headers, a manifest, and any available files. The converter runs the official `icore_format/icoreos-data-schema/tools/validate.py` before reporting success.

## Setup

Run from the project root:

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -e backend
cp backend/.env.example backend/.env
```

Set `OPENAI_API_KEY` in `backend/.env` for a new mapping. Keep this file local; it is ignored by Git. `OPENAI_MODEL` defaults to `gpt-6-luna`. To estimate cost for another model, set `OPENAI_INPUT_USD_PER_M` and `OPENAI_OUTPUT_USD_PER_M` in the same file.

## Run

Give `--source` a folder containing one headered CSV per source table. The Eaglesoft test export is `Rojan-Testing-Data/eaglesoft-export/db`. Name `--out` with a valid iCoreOS package ID using lowercase letters, numbers, and hyphens. For example:

```bash
backend/.venv/bin/pms2icore run \
  --source Rojan-Testing-Data/eaglesoft-export/db \
  --out rojan-testing-data-2026-12-15 \
  --run-dir backend/run/rojan \
  --privacy strict \
  --system eaglesoft
```

Add `--files <folder>` if images and documents live separately from the CSVs. Add `--practice-name` when there is no `practice.csv` containing a name. `--extracted-at` accepts an ISO timestamp and fixes the manifest timestamp when needed. `--cutover-date` sets the cutover date.

The steps can also be run separately:

```bash
backend/.venv/bin/pms2icore profile --source Rojan-Testing-Data/eaglesoft-export/db --run-dir backend/run/rojan
backend/.venv/bin/pms2icore map --source Rojan-Testing-Data/eaglesoft-export/db --run-dir backend/run/rojan --system eaglesoft
backend/.venv/bin/pms2icore convert --source Rojan-Testing-Data/eaglesoft-export/db --mapping backend/run/rojan/mapping.json --out rojan-testing-data-2026-12-15 --run-dir backend/run/rojan
backend/.venv/bin/pms2icore validate rojan-testing-data-2026-12-15
```

`convert --mapping` makes no API calls. It applies the complete `mapping.json` plus its `value_maps`, so an edited mapping gives repeatable results on the same export. Remove or choose another output folder before rerunning; an existing package is never overwritten.

If a saved mapping produces validation errors, `run --mapping <file> --repair` sends only grouped, redacted validator errors and the mapping back to OpenAI for up to three correction rounds. It saves the corrected mapping in the run directory.

## Privacy and review

`--privacy strict` is the default. The request body contains table and column metadata, counts, types, value shapes, key candidates, and short non-PII code values. The local PII classifier withholds names, dates of birth, phone numbers, emails, addresses, identifiers, and free text. Short labels from small catalog tables (for example `paytype.description` = `Visa/MC` or `adjustment_type.description` = `PPO Write-off`) are also sent, because they are the only record of what a payment or write-off code means. A table qualifies only when it has at most 200 rows, exactly one label column, and nothing else but IDs and codes; each label must be at most 40 characters and look like no personal data. Every exact request sent to OpenAI is saved under `<run-dir>/llm-requests/*.json` for audit. Source rows are processed locally and are never sent to the LLM. The API key is never written to request logs.

`--privacy samples` may send real values. It requires `--i-have-a-baa`, which confirms a signed agreement with OpenAI and zero data retention. The tool warns before profiling in this mode.

Value maps are built from the codes each map will really receive, evaluated locally (after `trim`, `upper`, `concat` and joins). Codes from columns that may identify a patient are never sent; such maps stay empty for you to fill in. During conversion, any non-blank source code missing from its map is counted, and the package is reported as needing review (exit code 1) instead of silently using the map's default. Conversion also runs checks the iCoreOS importer depends on but `validate.py` does not: at least one location, real IANA timezones, real calendar dates and times, no NUL characters, and the importer's package ID rule.

Read `<run-dir>/MAPPING-REVIEW.md` after mapping. It marks confidence below 0.8, required columns with no mapping, and unused source tables. Edit `<run-dir>/mapping.json` if needed, then rerun with `convert --mapping`. Once satisfied, approve a schema-specific reusable mapping:

```bash
backend/.venv/bin/pms2icore review \
  --source Rojan-Testing-Data/eaglesoft-export/db \
  --mapping backend/run/rojan/mapping.json \
  --run-dir backend/run/rojan \
  --approve
```

Approval saves a mapping under `backend/.cache/` keyed by sorted source table and column names. A later `run` with the same schema uses it with zero OpenAI calls. The cache strips the earlier practice name, cutover date, and extraction timestamp; set those per office as needed.

Run artifacts include `profile.json`, `mapping.json`, `MAPPING-REVIEW.md`, `validation.json`, `usage.json`, and outbound request logs. These are local and ignored by Git. Usage reports input and output tokens and estimated cost when pricing is configured.

## Checked Eaglesoft mapping

For Eaglesoft, the main data (office, providers, chairs, patients, payers, plans, policies,
fee schedules, appointments, procedures, claims, claim lines, ledger, notes, alerts,
recalls) comes from a checked mapping, `pms2icore/templates/eaglesoft.json`, built by
`build_eaglesoft.py`. It follows iCoreOS's own Eaglesoft import rule by rule, for example:
patient status (non-patient, deceased, inactive), guarantor and subscriber relationships,
appointment status (walkout/arrival codes, past with no signal = no-show, measured against
the cutover date), the primary provider (the earliest provider block), claim status
(`O`/`P` open, `D`/`C` resolved, paid only when insurance paid), transaction kinds and
payment methods, every `fees` row as an in-network schedule plus the "Office Fee Schedule"
from `services.fee`, and no guardian links. Procedures, charges and notes are linked to
their same-day visit; claim lines and charges to their procedure.

A target is taken from the template only when the export has every column it reads; any
other target is mapped by AI as before. Saved and cached mappings are upgraded when the
template version changes. After editing the builder, run
`python -m pms2icore.templates.build_eaglesoft`; a test checks the JSON is current.

## Eaglesoft X-rays and documents

For Eaglesoft exports that contain an `images` or `document` table, `documents.csv`,
`imaging_exams.csv` and `imaging_images.csv` come from a fixed stage
(`pms2icore/eaglesoft_files.py`) instead of the AI mapping, so no file rows are ever
guessed. It follows the same rules as iCoreOS's own Eaglesoft ingest:

- Point the run at the whole pms-export dump (`db/`, `files/`, `files-decrypted/`), or
  upload it as one ZIP in the desktop app. The decrypted tree is searched first.
- Files are found from row ids: `images/<pid>/<pid>~<image_id>`,
  `Documents/<ref_table>/<ref_id>/<ref_id>~<document_id>` (also `images/<pid>/` for
  patient SmartDocs) and `archive_path` + `archive_name` for archived volumes. Files
  are matched by stem and typed by their bytes; `.esd` SmartDoc wrappers are unzipped.
- `image_type` (X, I, O/P, S, V) plus the description gives the modality: bitewing,
  periapical, intraoral X-ray, pano, ceph, intraoral or extraoral photo, scanned image.
  Videos go to documents. `tooth_number` (the 52-character Y/N bitmap) becomes `teeth`.
  Images that share an Eaglesoft `exam_id` on the same day form one exam.
- SmartDoc folders set the kind: insurance card, ID card, consent/HIPAA, referral, lab
  slip, EOB, statement, intake form, patient record. Practice-level documents keep a
  blank patient. Captured signatures (GUID files in `images/<pid>/`) become consents.
- Skipped, as in iCoreOS: deleted images, documents hidden from the Document Manager,
  provider and lab documents, Pearl AI `.eai` analysis files.
- Still-encrypted files are never guessed at: they are counted under "Not migrated" with
  the fix (run the pms-export decrypt step). The report gives counts only, never names.

## Tests

```bash
backend/.venv/bin/pip install pytest
backend/.venv/bin/pytest backend/tests -q
```

The default suite uses recorded structured responses and needs no API key. It validates the package against the official validator and compares clinical and financial meaning with the supplied synthetic reference. To run the optional live API smoke test, set `PMS2ICORE_LIVE=1`, set `OPENAI_API_KEY` in `backend/.env`, and run `backend/.venv/bin/pytest backend/tests/test_live.py -q`.

The supplied synthetic source export has no source image or document table or source files. The fixture reference package includes file examples that cannot be reconstructed from the CSVs alone; the converter produces valid empty file CSVs for this fixture. Real exports can use file mapping templates and `--files` for available attachments.

## Dry run through iCoreOS's importer

`tools/icoreos_dry_run.ts` feeds a package to iCoreOS's own import code (`readPackage.ts` and
`mapPackage.ts`) and stops before the database: nothing is saved anywhere. It reports whether
iCoreOS accepted the package (its own `file:line` errors if not, never values), the importer's
counts and, given a reference package, which stored fields differ. Run it from an iCoreOS checkout
that has the standard-package importer:

    cd <icoreos>/packages/backend
    ../../node_modules/.bin/tsx <this repo>/backend/tools/icoreos_dry_run.ts <package> [<reference package>]

`tests/test_icoreos_importer.py` runs it on the converted test practice and fails on any
difference other than the fields the Eaglesoft export does not carry. It finds the checkout through
`ICOREOS_ROOT` (or `~/Downloads/icoreos/wt-standard-import-package`) and is skipped without one.
