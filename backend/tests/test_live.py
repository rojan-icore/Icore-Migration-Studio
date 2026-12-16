"""Opt-in real OpenAI smoke test on the supplied synthetic export."""
import json
import os
from pathlib import Path

import pytest

from pms2icore import cli

SOURCE = Path(__file__).resolve().parents[2] / "Rojan-Testing-Data/eaglesoft-export/db"


@pytest.mark.skipif(os.getenv("PMS2ICORE_LIVE") != "1", reason="Set PMS2ICORE_LIVE=1 to call OpenAI")
def test_live_eaglesoft_pipeline(tmp_path):
    cli.load_env()
    if not os.getenv("OPENAI_API_KEY"):
        pytest.skip("Set OPENAI_API_KEY in backend/.env")
    package = tmp_path / "rojan-live-test"
    run_dir = tmp_path / "run"
    status = cli.main(["run", "--source", str(SOURCE), "--out", str(package),
                       "--run-dir", str(run_dir), "--privacy", "strict", "--system", "eaglesoft"])
    assert status == 0
    assert (package / "manifest.json").is_file()
    assert (run_dir / "MAPPING-REVIEW.md").is_file()
    assert json.loads((run_dir / "validation.json").read_text())["valid"]
