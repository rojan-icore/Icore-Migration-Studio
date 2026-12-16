"""Mocked structured-output path, privacy audit, and approved cache reuse."""
import csv
import json
from pathlib import Path
from types import SimpleNamespace

from pms2icore import cli
from pms2icore.llm import MapperClient
from pms2icore.package import convert
from pms2icore.profile import write_profile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "Rojan-Testing-Data/eaglesoft-export/db"
RECORDED = ROOT / "backend/tests/fixtures/llm/eaglesoft_mapping.json"


class RecordedResponses:
    def __init__(self, mapping):
        self.mapping = mapping
        self.calls = 0

    def create(self, **request):
        self.calls += 1
        label = request["text"]["format"]["name"]
        if label == "identify":
            assignments = {}
            for target, spec in self.mapping["files"].items():
                for source in spec["sources"]:
                    assignments.setdefault(source["from"], set()).add(target[:-4])
                    for join in source["joins"]:
                        assignments.setdefault(join["table"], set()).add(target[:-4])
            result = {"system": "eaglesoft", "confidence": 1.0,
                      "tables": [{"table": path.stem, "entities": sorted(assignments.get(path.stem, {"ignore"})),
                                  "reason": "Recorded fixture classification"} for path in sorted(SOURCE.glob("*.csv"))]}
        elif label.startswith("map_"):
            result = self.mapping["files"][label[4:] + ".csv"]
        elif label.startswith("value_map_"):
            name = label.removeprefix("value_map_")
            recorded = self.mapping["value_maps"][name]
            requested = request["text"]["format"]["schema"]["properties"]["values"]["required"]
            result = {"values": {value: recorded["values"].get(value, recorded["default"]) for value in requested},
                      "default": recorded["default"], "confidence": .95, "reason": "Recorded fixture codes"}
        else:
            raise AssertionError(f"Unexpected structured-output call: {label}")
        return SimpleNamespace(output_text=json.dumps(result),
                               usage=SimpleNamespace(input_tokens=10, output_tokens=10))


def test_mocked_pipeline_privacy_and_cache(tmp_path, monkeypatch, capsys):
    from pms2icore import templates
    monkeypatch.setattr(templates, "TEMPLATES", {})  # exercise the AI path for every target
    recorded = json.loads(RECORDED.read_text())
    profile = write_profile(SOURCE, tmp_path / "first-run", "strict")
    mock = RecordedResponses(recorded)
    client = MapperClient(tmp_path / "first-run", client=SimpleNamespace(responses=mock), model="test-model")
    mapping = cli.generate_mapping(SOURCE, tmp_path / "first-run", profile, client, "eaglesoft")
    mapping["practice_name"] = recorded["practice_name"]
    mapping["cutover_date"] = recorded["cutover_date"]
    assert mock.calls > 0
    output = tmp_path / "mapped-package"
    report = convert(SOURCE, output, mapping)
    assert report["valid"], report["errors"]
    assert report["warnings"] == 1

    request_dir = tmp_path / "first-run/llm-requests"
    assert len(list(request_dir.glob("*.json"))) == mock.calls
    requests = "\n".join(path.read_text() for path in request_dir.glob("*.json"))
    with (SOURCE / "patient.csv").open(encoding="utf-8", newline="") as handle:
        for patient in csv.DictReader(handle):
            for field in ("first_name", "last_name", "cell_phone", "email_address", "social_security"):
                value = patient[field].strip()
                if value and len(value) > 2:
                    assert value not in requests

    monkeypatch.setattr(cli, "CACHE", tmp_path / "cache")
    approved = tmp_path / "approved.json"
    approved.write_text(json.dumps(mapping))
    assert cli.main(["review", "--source", str(SOURCE), "--mapping", str(approved),
                     "--run-dir", str(tmp_path / "approval"), "--approve"]) == 0
    cached = json.loads(cli.cache_path(cli.source_headers(SOURCE)).read_text())
    assert cached["practice_name"] == ""
    assert cached["extracted_at"] == ""
    second = tmp_path / "second-package"
    status = cli.main(["run", "--source", str(SOURCE), "--out", str(second),
                       "--run-dir", str(tmp_path / "second-run"), "--privacy", "strict"])
    assert status == 0
    assert json.loads((tmp_path / "second-run/usage.json").read_text())["calls"] == 0
    assert not (tmp_path / "second-run/llm-requests").exists()
    assert "0 OpenAI calls" in capsys.readouterr().out
