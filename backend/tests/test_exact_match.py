"""Guards that a converted package means what the source meant, and that the
iCoreOS importer accepts it, beyond what the bundled validate.py checks."""
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

from pms2icore import cli
from pms2icore.llm import MapperClient
from pms2icore.package import convert, importer_checks
from pms2icore.privacy import is_pii
from pms2icore.profile import profile_source

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "Rojan-Testing-Data/eaglesoft-export/db"
RECORDED = ROOT / "backend/tests/fixtures/llm/eaglesoft_mapping.json"
EXAMPLE = ROOT / "icore_format/icoreos-data-schema/example"


def col(name): return {"col": name}
def op(name, *args, **extra): return {"op": name, "args": list(args), **extra}


class CodeResponses:
    """Records each value-map request and answers from a fixed code table."""
    def __init__(self, answers):
        self.answers, self.payloads = answers, []

    def create(self, **request):
        payload = json.loads(request["input"][1]["content"])
        self.payloads.append(payload)
        values = {code: self.answers.get(code, payload["allowed_values"][0]) for code in payload["observed_codes"]}
        return SimpleNamespace(output_text=json.dumps({"values": values, "default": "unknown" if "unknown" in payload["allowed_values"] else "",
                                                        "confidence": .95, "reason": "test"}), usage=None)


def patients_mapping(gender_expr):
    mapping = json.loads(RECORDED.read_text())
    source = mapping["files"]["patients.csv"]["sources"][0]
    source["columns"]["gender"] = gender_expr
    mapping["value_maps"].pop("gender_wrapped", None)
    return mapping


def test_wrapped_value_map_receives_the_codes_conversion_will_look_up(tmp_path):
    """The live failure: value_map(upper(trim(patient.sex))) used to get no codes,
    so all 101 patients became gender=unknown."""
    mapping = patients_mapping(op("value_map", op("upper", op("trim", col("patient.sex"))), map="gender_wrapped"))
    responses = CodeResponses({"F": "female", "M": "male"})
    client = MapperClient(tmp_path, client=SimpleNamespace(responses=responses), model="test")
    cli.create_value_maps(client, mapping, profile_source(SOURCE, "strict"), SOURCE)
    sent = next(p for p in responses.payloads if p["target_column"] == "patients.csv.gender")
    assert sent["observed_codes"] == ["F", "M"]
    assert mapping["value_maps"]["gender_wrapped"]["values"] == {"F": "female", "M": "male"}
    report = convert(SOURCE, tmp_path / "wrapped-gender", mapping)
    assert report["ready"], report["review_required"]
    import csv
    with (tmp_path / "wrapped-gender/data/patients.csv").open(newline="") as handle:
        genders = {row["gender"] for row in csv.DictReader(handle)}
    assert genders == {"female", "male"}


def test_joined_lookup_label_codes_reach_the_mapper(tmp_path):
    """Write-off types live in adjustment_type.description; they must be mappable."""
    mapping = json.loads(RECORDED.read_text())
    ledger = mapping["files"]["ledger_transactions.csv"]["sources"][0]
    ledger["joins"] = [{"table": "adjustment_type", "type": "left",
                        "on": [["transactions_header.adjustment_type", "adjustment_type.adjustment_type_id"]]}]
    ledger["columns"]["writeoff_reason"] = op("value_map", op("upper", col("adjustment_type.description")), map="wo_reason")
    responses = CodeResponses({"PPO WRITE-OFF": "ppo_contractual"})
    client = MapperClient(tmp_path, client=SimpleNamespace(responses=responses), model="test")
    cli.create_value_maps(client, mapping, profile_source(SOURCE, "strict"), SOURCE)
    sent = next(p for p in responses.payloads if p["target_column"] == "ledger_transactions.csv.writeoff_reason")
    assert "PPO WRITE-OFF" in sent["observed_codes"]


def test_unmapped_source_codes_block_the_package(tmp_path):
    mapping = patients_mapping(op("value_map", col("patient.sex"), map="gender_partial"))
    mapping["value_maps"]["gender_partial"] = {"values": {"F": "female"}, "default": "unknown", "confidence": 1, "reason": "test"}
    report = convert(SOURCE, tmp_path / "partial-gender", mapping)
    assert report["valid"]  # the format alone cannot see this mistake
    assert not report["ready"]
    issue = next(i for i in report["review_required"] if i["map"] == "gender_partial")
    assert issue["columns"] == ["patients.csv.gender"] and issue["distinct_codes"] == 1
    assert "M" not in json.dumps(issue["message"].replace("Map", ""))  # counts only, no source values


def test_withheld_codes_are_never_guessed(tmp_path):
    mapping = patients_mapping(op("value_map", col("patient.first_name"), map="gender_from_name"))
    responses = CodeResponses({})
    client = MapperClient(tmp_path, client=SimpleNamespace(responses=responses), model="test")
    cli.create_value_maps(client, mapping, profile_source(SOURCE, "strict"), SOURCE)
    assert not any(p["target_column"] == "patients.csv.gender" for p in responses.payloads)
    assert mapping["value_maps"]["gender_from_name"]["values"] == {}
    assert not convert(SOURCE, tmp_path / "withheld", mapping)["ready"]


def test_lookup_labels_only_from_small_catalog_tables():
    profile = profile_source(SOURCE, "strict")
    labels = {(t["name"], c["name"]) for t in profile["tables"] for c in t["columns"] if c.get("lookup_label")}
    assert ("paytype", "description") in labels and ("adjustment_type", "description") in labels
    assert not any(table in {"patient", "provider", "practice", "insurance_company", "employer"} for table, _ in labels)


def test_code_suffix_columns_are_codes_but_free_text_is_not():
    assert not is_pii("note_type", ["C", "P", "A"])
    assert is_pii("note_type", ["Patient called about pain"])
    assert is_pii("member_code", ["W123456789"])
    assert is_pii("note", ["C"])


def copy_example(tmp_path):
    package = tmp_path / "example-package"
    shutil.copytree(EXAMPLE, package)
    return package


def edit_cell(package, file, column, value, line=2):
    import csv
    path = package / "data" / file
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    rows[line - 1][rows[0].index(column)] = value
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle, lineterminator="\r\n").writerows(rows)


def test_importer_checks_pass_on_the_official_example(tmp_path):
    assert importer_checks(copy_example(tmp_path)) == []


def test_importer_checks_catch_what_validate_py_misses(tmp_path):
    package = copy_example(tmp_path)
    edit_cell(package, "locations.csv", "timezone", "America/Atlantis")
    edit_cell(package, "patients.csv", "date_of_birth", "1980-02-30")
    edit_cell(package, "patients.csv", "first_name", "Ma\x00ria")
    problems = "\n".join(importer_checks(package))
    assert "locations.csv:2: `timezone`" in problems
    assert "patients.csv:2: `date_of_birth` is not a real calendar date" in problems
    assert "NUL character" in problems
    assert "Atlantis" not in problems and "Ma" not in problems.replace("Map", "")


def test_importer_needs_a_location_row(tmp_path):
    package = copy_example(tmp_path)
    path = package / "data/locations.csv"
    path.write_text(path.read_text().splitlines()[0] + "\r\n")
    assert any("at least one office" in problem for problem in importer_checks(package))


def test_table_named_by_its_file_is_normalized_not_rejected():
    from pms2icore.engine import validate_mapping
    spec = {"target": "payers.csv", "sources": [{"name": "payers", "from": "insurance_company.csv",
            "joins": [{"table": "employer.csv", "type": "left",
                       "on": [["insurance_company.csv.insurance_company_id", "employer.csv.insurance_company_id"]]}],
            "where": None, "group_by": [], "aggregates": [],
            "columns": {"source_id": {"op": "trim", "args": [{"col": "insurance_company.csv.insurance_company_id"}]}},
            "file_paths": [], "reviews": [], "confidence": 1.0, "reason": "test"}], "unmapped_required": [], "notes": ""}
    headers = {"insurance_company": ["insurance_company_id"], "employer": ["insurance_company_id"]}
    validate_mapping(spec, ["source_id"], headers, {})
    source = spec["sources"][0]
    assert source["from"] == "insurance_company" and source["joins"][0]["table"] == "employer"
    assert source["columns"]["source_id"]["args"][0]["col"] == "insurance_company.insurance_company_id"


def test_bare_column_is_qualified_only_when_unambiguous():
    import pytest
    from pms2icore.engine import validate_mapping
    def spec(column, joins=()):
        return {"target": "locations.csv", "sources": [{"name": "l", "from": "practice", "joins": list(joins),
                "where": None, "group_by": [], "aggregates": [], "columns": {"source_id": {"col": column}},
                "file_paths": [], "reviews": [], "confidence": 1.0, "reason": "t"}], "unmapped_required": [], "notes": ""}
    headers = {"practice": ["practice_id"], "provider": ["practice_id", "provider_id"]}
    one = spec("practice_id")
    validate_mapping(one, ["source_id"], headers, {})
    assert one["sources"][0]["columns"]["source_id"]["col"] == "practice.practice_id"
    both = spec("practice_id", [{"table": "provider", "type": "left", "on": [["practice_id", "practice_id"]]}])
    with pytest.raises(ValueError, match="Unknown source column"):
        validate_mapping(both, ["source_id"], headers, {})  # two tables have it: never guess
    assert both["sources"][0]["joins"][0]["on"] == [["practice.practice_id", "provider.practice_id"]]


def test_bare_aggregate_name_becomes_agg_reference():
    from pms2icore.engine import validate_mapping
    spec = {"target": "appointments.csv", "sources": [{"name": "a", "from": "appointment_provider", "joins": [],
            "where": None, "group_by": [{"col": "appointment_provider.appointment_id"}],
            "aggregates": [{"name": "provider_first", "op": "first", "expr": {"col": "provider_id"}}],
            "columns": {"source_id": {"col": "appointment_id"}, "provider_source_id": {"col": "provider_first"}},
            "file_paths": [], "reviews": [], "confidence": 1.0, "reason": "t"}], "unmapped_required": [], "notes": ""}
    validate_mapping(spec, ["source_id", "provider_source_id"], {"appointment_provider": ["appointment_id", "provider_id"]}, {})
    source = spec["sources"][0]
    assert source["columns"]["provider_source_id"]["col"] == "agg.provider_first"
    assert source["aggregates"][0]["expr"]["col"] == "appointment_provider.provider_id"


def test_one_office_practice_fills_blank_office(tmp_path):
    import csv
    mapping = json.loads(RECORDED.read_text())
    for target in ("appointments.csv", "operatories.csv", "providers.csv"):
        for source in mapping["files"][target]["sources"]:
            for name in ("location_source_id", "location_source_ids"):
                if name in source["columns"]:
                    source["columns"][name] = None
    report = convert(SOURCE, tmp_path / "one-office-test", mapping)
    assert report["valid"], report["errors"]
    filled = report["single_location_filled"]
    assert filled["appointments.csv.location_source_id"] == 553
    assert filled["operatories.csv.location_source_id"] == 4
    assert filled["providers.csv.location_source_ids"] == 5
    with (tmp_path / "one-office-test/data/appointments.csv").open(newline="") as handle:
        assert {row["location_source_id"] for row in csv.DictReader(handle)} == {"1"}


def test_two_office_practice_is_never_guessed(tmp_path):
    from pms2icore.package import single_location_id
    path = tmp_path / "locations.csv"
    path.write_text("source_id,name\n1,North\n2,South\n")
    assert single_location_id(path) == ""
    path.write_text("source_id,name\n1,North\n")
    assert single_location_id(path) == "1"
