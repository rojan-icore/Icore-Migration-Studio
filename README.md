# Icore Migration Studio

Icore Migration Studio is a local desktop app for turning dental practice management system (PMS) CSV exports into an [iCoreOS Import Package](icore_format/icoreos-data-schema/FORMAT.md). It profiles the source tables, helps build and review a field mapping, converts the rows locally, and validates the resulting package.

The desktop source selector supports **Eaglesoft** and **Dentrix** exports. You can select a CSV or TSV file, a ZIP of tabular files, or a folder containing them. The Python command-line tool accepts a folder of headered CSV files. Neither tool connects directly to a proprietary PMS database or imports data into iCoreOS.

## Requirements

- Node.js and npm
- Python 3.11 or newer
- An OpenAI API key when generating a new mapping. Conversion with an existing mapping does not need one.

## Run the desktop app

From the project root:

```bash
npm install
python3 -m venv backend/.venv
backend/.venv/bin/pip install -e backend
cp backend/.env.example backend/.env
npm start
```

On Windows, use `py -3 -m venv backend/.venv` and `backend\.venv\Scripts\python.exe -m pip install -e backend` for the Python setup. Before requesting a new mapping, set `OPENAI_API_KEY` in `backend/.env`. That file is ignored by Git. You can also set `OPENAI_MODEL` there; see [backend/.env.example](backend/.env.example).

## Migration workflow

1. Select the source PMS, enter a practice name, and choose the export.
2. Inspect the detected tables, fields, and row counts.
3. Generate a mapping for the 24 iCoreOS data files. Review low-confidence fields and required fields without a mapping. The app saves the full `mapping.json` and `MAPPING-REVIEW.md` locally.
4. Choose an output location and build the package. The converter processes source rows locally and copies referenced documents and images when available.
5. Check the source and output counts, unused tables, mapping review, and validator report before importing the package into iCoreOS.

The app uses the bundled [iCoreOS data schema](icore_format/icoreos-data-schema/README.md) and its validator. A package that passes format validation still requires a clinical and financial review of the mapped values. If validation fails, the package remains in the chosen output folder so it can be corrected.

## Privacy and local files

The default `strict` mapping mode sends table and column metadata, value shapes, and limited non-personal code labels to OpenAI. Source rows and attached files stay local. The backend saves the exact outbound mapping requests in the local run directory for audit. The API key stays in `backend/.env` and is not sent to the desktop interface.

The optional CLI `samples` mode can send source values and requires the explicit `--i-have-a-baa` flag. See [backend/README.md](backend/README.md) for its requirements, the mapping cache, review process, and CLI commands. Do not add practice exports, run artifacts, or API keys to a Git commit.

## Included example and project layout

| Path | Purpose |
| --- | --- |
| `desktop/` | Electron interface and Python bridge |
| `backend/pms2icore/` | Profiling, mapping, conversion, and validation CLI |
| `icore_format/icoreos-data-schema/` | Import format, schemas, template, and validator |
| `Rojan-Testing-Data/` | Synthetic Eaglesoft export and reference iCoreOS package |
| `tests/` and `backend/tests/` | Desktop, bridge, and converter tests |

The [synthetic test data](Rojan-Testing-Data/README.md) contains no real patients. It is useful for exploring the format and checking a conversion, but some reference package attachments and perio data have no equivalent in its source CSVs.

## Test and validate

```bash
npm test
backend/.venv/bin/pip install pytest
backend/.venv/bin/pytest backend/tests tests/test_desktop_bridge.py -q
python3 icore_format/icoreos-data-schema/tools/validate.py \
  Rojan-Testing-Data/icoreos-package/rojan-testing-data-2026-12-15
```

The default tests use recorded mapping responses and do not require an API key. The optional live API test is described in [backend/README.md](backend/README.md).

## Current scope

The app works with tabular exports. Export quality and mapping review determine how complete and accurate a migration can be. In particular, AI-generated mappings can assign a valid but incorrect clinical or financial meaning to a field. Review the mapping and reconcile the output with the source system before any live import.
