"""Desktop ZIP flow through the Python backend, without network calls."""
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desktop import bridge  # noqa: E402

ZIP = Path("/Users/rojanupreti/Downloads/icoreos/Rojan-Testing-Data.zip")
RECORDED = ROOT / "backend/tests/fixtures/llm/eaglesoft_mapping.json"


def test_zip_inspect_map_and_build(tmp_path):
    payload = {"sourcePath": str(ZIP), "workspaceRoot": str(tmp_path / "workspaces")}
    inspected = bridge.inspect(payload)
    assert len(inspected["tables"]) == 24
    assert any(table["name"] == "patient" and table["rows"] == 101 for table in inspected["tables"])
    process = subprocess.run([sys.executable, str(ROOT / "desktop/bridge.py")],
                             input=json.dumps({**payload, "action": "inspect"}), text=True,
                             capture_output=True, check=True)
    assert json.loads(process.stdout)["result"]["tables"] == inspected["tables"]
    assert "PROGRESS\t" in process.stderr
    run_dir = Path(inspected["runDir"])
    (run_dir / "mapping.json").write_text(RECORDED.read_text())

    mapped = bridge.map_source({"sourcePath": str(ZIP), "workspaceRoot": str(tmp_path / "workspaces"), "pms": "eaglesoft"})
    assert len(mapped["files"]) == 24
    assert mapped["mappingPath"] == str(run_dir / "mapping.json")

    result = bridge.build({"sourcePath": str(ZIP), "workspaceRoot": str(tmp_path / "workspaces"),
                           "mappingPath": mapped["mappingPath"], "outputPath": str(tmp_path),
                           "packageId": "desktop-zip-test", "practiceName": "Rojan Testing Data",
                           "cutoverDate": "2026-12-15", "ledgerMode": "full_history"})
    assert result["valid"], result["errors"]
    assert result["warnings"] == 1
    assert len(list((tmp_path / "desktop-zip-test/data").glob("*.csv"))) == 24
