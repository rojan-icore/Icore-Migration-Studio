import csv
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pms2icore.engine import Evaluator, safe_regex, schema_for_target, validate_mapping
from pms2icore.files import resolve, safe_segment, sniff
from pms2icore.llm import MapperClient, api_schema
from pms2icore.package import convert
from pms2icore.privacy import safe_validator_errors, safe_validator_warnings
from pms2icore.profile import profile_source


def test_openai_mapping_schema_is_valid_json_schema():
    from jsonschema import Draft202012Validator

    Draft202012Validator.check_schema(api_schema(schema_for_target(["source_id", "name"])))


def test_attachment_type_and_path_confinement(tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    image = root / "scan.eop"
    image.write_bytes(b"\xff\xd8\xff" + b"image")
    assert sniff(image) == (".jpg", "image/jpeg")
    assert resolve(root, "scan.jpg") == image
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"%PDF-1.7")
    (root / "escape.pdf").symlink_to(outside)
    assert resolve(root, "escape.pdf") is None
    assert resolve(root, "../outside.pdf") is None
    assert safe_segment("..") == "unknown"


def test_warning_summary_removes_row_values():
    warnings = safe_validator_warnings([
        "WARN  ledger_transactions.csv:12: payment amount -20.00 has the unusual sign",
        "WARN  ledger_transactions.csv:13: payment amount -25.00 has the unusual sign",
        "WARN  patients.csv:4: active patient without date_of_birth",
    ])
    assert {item["category"]: item["count"] for item in warnings} == {
        "ledger_unusual_sign": 2, "birth_date_missing": 1}
    assert "-20.00" not in str(warnings)


def col(name): return {"col": name}
def const(value): return {"const": value}
def op(name, *args, **extras): return {"op": name, "args": list(args), **extras}


@pytest.mark.parametrize("expression,expected", [
    (col("patient.id"), " 12 "), (const("x"), "x"),
    (op("trim", col("patient.id")), "12"), (op("upper", const("ab")), "AB"),
    (op("lower", const("AB")), "ab"), (op("blank_to_null", const("  ")), ""),
    (op("concat", const("A"), const("B"), sep="-"), "A-B"),
    (op("coalesce", const(""), const("B")), "B"),
    (op("substring", const("ABCDE"), start=1, length=2), "BC"),
    (op("regex_extract", const("ABC-12"), pattern=r"([A-Z]+)-", group=1), "ABC"),
    (op("parse_date", const("03/09/2026"), format="%m/%d/%Y"), "2026-03-09"),
    (op("parse_datetime", const("2026-03-09 09:00:00.000"), format="%Y-%m-%d %H:%M:%S.%f"), "2026-03-09T09:00:00"),
    (op("add_minutes", const("2026-03-09T09:00:00"), const("30")), "2026-03-09T09:30:00"),
    (op("money", const("$1,200.225"), negate=False, abs=False), "1200.23"),
    (op("money", const("-20"), negate=True, abs=True), "-20.00"),
    (op("value_map", const("M"), map="gender"), "male"),
    (op("split_list", const("A,B"), sep=","), ["A", "B"]),
    (op("join_list", const("A|B"), sep=","), "A,B"),
    (op("tooth_universal", const("11"), notation="fdi"), "8"),
    (op("surfaces", const("MOD")), "mesial|occlusal|distal"),
    (op("phone10", const("+1 (212) 555-0101")), "2125550101"),
    (op("bool", const("Y")), "true"),
    ({"op": "lookup", "col": "patient.id"}, " 12 "),
    (op("abs", const("-4")), "4.00"),
    (op("negate", const("4")), "-4.00"),
])
def test_operations(expression, expected):
    evaluator = Evaluator({"gender": {"values": {"M": "male"}, "default": "unknown"}})
    assert evaluator.expr(expression, {"patient.id": " 12 "}) == expected


def test_case_row_number_and_conditions():
    evaluator = Evaluator({})
    expression = {"op": "case", "cases": [{"when": {"op": "eq", "args": [const("Y"), const("Y")]}, "then": const("yes")}], "else": const("no")}
    assert evaluator.expr(expression, {}) == "yes"
    number = {"op": "row_number", "partition_by": [const("family")]}
    assert [evaluator.expr(number, {}) for _ in range(3)] == ["1", "2", "3"]
    for name, args, expected in [
        ("ne", [const("a"), const("b")], True), ("in", [const("a"), const("a"), const("b")], True),
        ("not_in", [const("c"), const("a")], True), ("blank", [const("")], True),
        ("not_blank", [const("x")], True), ("gt", [const("4"), const("2")], True),
        ("lt", [const("2"), const("4")], True)]:
        assert evaluator.condition({"op": name, "args": args}, {}) is expected
    assert evaluator.condition({"op": "and", "args": [{"op": "blank", "args": [const("")]}, {"op": "not", "args": [{"op": "eq", "args": [const("a"), const("b")]}]}]}, {})


def minimal_spec(expr):
    return {"target": "patients.csv", "sources": [{"name": "patients", "from": "patient", "joins": [], "where": None,
            "group_by": [], "aggregates": [], "columns": {"source_id": expr}, "file_paths": [], "reviews": [],
            "confidence": 1.0, "reason": "fixture"}], "unmapped_required": [], "notes": ""}


def test_rejects_unknown_op_regex_and_column():
    headers = {"patient": ["patient_id"]}
    for expr, message in [
        ({"op": "execute", "args": []}, "not valid"),
        (op("regex_extract", const("a"), pattern="(a+)+", group=1), "Unsafe regular expression"),
        (col("patient.missing"), "Unknown source column")]:
        with pytest.raises(Exception, match=message):
            validate_mapping(minimal_spec(expr), ["source_id"], headers, {})


def test_strict_profile_has_no_patient_values():
    root = Path(__file__).resolve().parents[2] / "Rojan-Testing-Data/eaglesoft-export/db"
    profile = profile_source(root, "strict")
    serialized = json.dumps(profile, ensure_ascii=False)
    assert len(profile["tables"]) == 24
    with (root / "patient.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for field in ("first_name", "last_name", "cell_phone", "email_address", "social_security"):
            value = row[field].strip()
            if value and len(value) > 2:
                assert value not in serialized


def test_validator_redaction_drops_values():
    errors = safe_validator_errors(["ERROR patients.csv:2: `first_name`='Alice' is not a valid string"])
    assert "Alice" not in json.dumps(errors)


class MockResponses:
    def __init__(self, result):
        self.result = result
        self.calls = 0
    def create(self, **_request):
        self.calls += 1
        return SimpleNamespace(output_text=json.dumps(self.result), usage=SimpleNamespace(input_tokens=10, output_tokens=10))


def test_mock_openai_logs_request_and_cache_can_bypass(tmp_path):
    result = minimal_spec(col("patient.patient_id"))
    mock = MockResponses(result)
    client = MapperClient(tmp_path, client=SimpleNamespace(responses=mock), model="test-model")
    returned = client.ask("map-patients", "system", {"profile": {"tables": []}}, schema_for_target(["source_id"]))
    assert returned == result
    assert mock.calls == 1
    assert list((tmp_path / "llm-requests").glob("*.json"))
    assert json.loads((tmp_path / "usage.json").read_text())["calls"] == 1
