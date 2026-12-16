"""Run our Eaglesoft package through iCoreOS's own importer code (read + map, no database).

Needs an iCoreOS checkout with the standard-package importer and its node_modules. Set
ICOREOS_ROOT to it; the test is skipped when none is found.
"""
import json
import os
import subprocess
from pathlib import Path

import pytest

from test_eaglesoft_template import ROOT, build

TOOL = ROOT / "backend/tools/icoreos_dry_run.ts"
REFERENCE = ROOT / "Rojan-Testing-Data/icoreos-package/rojan-testing-data-2026-12-15"
CANDIDATES = [os.environ.get("ICOREOS_ROOT", ""),
              str(Path.home() / "Downloads/icoreos/wt-standard-import-package")]
ICOREOS = next((Path(p) for p in CANDIDATES if p and
                (Path(p) / "packages/backend/src/lib/standardImport/mapPackage.ts").exists() and
                (Path(p) / "node_modules/.bin/tsx").exists()), None)

# What the Eaglesoft export does not carry, so the converter cannot produce it (see README).
NOT_IN_EXPORT = {
    "locations": {"taxId"},
    "providers": {"role", "color"},
    "operatories": {"assignedProviderId"},
    "patients": {"preferredLanguage", "preferredChannel", "doNotCall", "referralSource",
                 "emergencyContactName", "emergencyContactRelation"},
    "insurancePlans": {"planType", "coinsurancePreventive", "coinsuranceBasic", "coinsuranceMajor"},
    "insurancePolicies": {"planType", "networkStatus", "effectiveDate", "status", "terminationDate"},
    "appointments": {"insurancePolicyId"},  # follows the policy dates above
    "treatmentPlanItemRegions": {"itemId", "toothNumber", "surface"},  # multi-tooth `teeth`
    "claims": {"filingCode", "closedAt", "denialReason"},
    "claimProcedures": {"allowedAmount", "writeoff", "patientResponsibility"},
    "patientNotes": {"category", "pinned", "popsUp"},
    "medicalAlerts": {"severity"},
    "recalls": {"sourceDueDate"},
}
ONLY_IN_REFERENCE = {"treatmentPlanItemRegions", "guardians", "toothConditions", "perioMeasurements",
                     "perioToothFindings", "documents", "uploads"}


@pytest.mark.skipif(ICOREOS is None, reason="no iCoreOS checkout with the standard-package importer")
def test_icoreos_importer_accepts_and_stores_what_the_reference_stores(tmp_path):
    package = build(tmp_path)
    result = subprocess.run([str(ICOREOS / "node_modules/.bin/tsx"), str(TOOL), str(package), str(REFERENCE)],
                            cwd=ICOREOS / "packages/backend", capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stderr[-2000:]
    report = json.loads(result.stdout)
    assert report["accepted"], report.get("errors")
    assert report["counts"]["patients"] == 101 and report["counts"]["ledgerCents"] == 546412
    unexpected = {}
    for table, diff in report["differences"].items():
        fields = set(diff["fields"]) - NOT_IN_EXPORT.get(table, set())
        if fields or diff["onlyOurs"] or (diff["onlyRef"] and table not in ONLY_IN_REFERENCE):
            unexpected[table] = diff
    assert not unexpected, unexpected
