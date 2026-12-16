"""Local PII classification and outbound request controls."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

PII_NAME = re.compile(
    r"(^|_)(name|fname|lname|birth|dob|phone|fax|email|address|street|city|zip|ssn|social|"
    r"member|subscriber|chart|memo|note|description|comment|narrative|password|secret|token|"
    r"license|dea|bank|account_number|contact|physician|pharmacy|patient_number)(_|$)", re.I)
CODE_NAME = re.compile(
    r"(^|_)(sex|gender|status|type|kind|role|rank|class|classification|relationship|"
    r"method|indicator|flag|active|archived|disabled|state|surface|modality|category|"
    r"specialty|reason|marital|site|provenance|color)(_|$)", re.I)
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE = re.compile(r"^(?:\+?1[-. ]?)?\(?\d{3}\)?[-. ]?\d{3}[-. ]?\d{4}$")
SSN = re.compile(r"^\d{3}[- ]?\d{2}[- ]?\d{4}$")
DATE = re.compile(r"^(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})$")
STREET = re.compile(r"\b\d+\s+\S+\s+(?:st|street|ave|avenue|rd|road|blvd|drive|dr)\b", re.I)
SAFE_WORDS = {"active", "inactive", "pending", "paid", "denied", "open", "closed", "completed",
              "scheduled", "cancelled", "confirmed", "male", "female", "unknown", "other",
              "primary", "secondary", "self", "spouse", "child", "true", "false", "yes", "no",
              "cash", "check", "card", "credit", "debit", "dental", "medical", "ppo", "dhmo"}


def is_pii(column: str, samples: list[str]) -> bool:
    """Bias toward withholding when a field may identify a person."""
    name = column.lower()
    if name.endswith("_id") or name == "id":
        return True
    if PII_NAME.search(name):
        # `note_type`, `contact_status`: a code column about a sensitive thing is still a code
        # when every value is a short upper-case or numeric code such as C, P or 07.
        coded_suffix = re.search(r"_(type|status|kind|code|flag|class|category)$", name)
        if not (coded_suffix and samples and all(re.fullmatch(r"[A-Z0-9]{1,3}", value.strip()) for value in samples)):
            return True
    if not CODE_NAME.search(name):
        return True  # Unknown free text is not safe to expose as a code.
    for value in samples:
        value = value.strip()
        if EMAIL.fullmatch(value) or PHONE.fullmatch(value) or SSN.fullmatch(value) or DATE.fullmatch(value) or STREET.search(value):
            return True
        if len(value) > 12 or "\n" in value:
            return True
        if re.search(r"[a-z]", value) and value.lower() not in SAFE_WORDS:
            return True
    return False


def looks_identifying(value: str) -> bool:
    value = value.strip()
    return bool(EMAIL.fullmatch(value) or PHONE.fullmatch(value) or SSN.fullmatch(value)
                or DATE.fullmatch(value) or STREET.search(value) or "\n" in value or "@" in value)


def safe_label_values(values: list[str]) -> bool:
    """Short catalog labels such as `PPO Write-off` or `Visa/MC`, never personal data."""
    return bool(values) and all(0 < len(value.strip()) <= 40 and not looks_identifying(value)
                                and not re.search(r"\d{4,}", value) for value in values)


def safe_code_values(values: list[str]) -> bool:
    """Values derived only from safe code columns, checked again before leaving this machine."""
    return all(len(value) <= 40 and not looks_identifying(value) for value in values)


def visible_codes(column: str, samples: list[str], distinct_count: int) -> list[str]:
    if distinct_count > 40 or is_pii(column, samples):
        return []
    if any(len(value) > 12 for value in samples):
        return []
    return sorted(set(samples))


def check_mode(mode: str, baa: bool) -> None:
    if mode not in {"strict", "samples"}:
        raise ValueError("privacy must be strict or samples")
    if mode == "samples" and not baa:
        raise ValueError("--privacy samples requires --i-have-a-baa")


def log_request(run_dir: Path, label: str, body: dict[str, Any]) -> Path:
    folder = run_dir / "llm-requests"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{label}.json"
    path.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def safe_validator_errors(lines: list[str]) -> list[dict[str, str]]:
    """Never forward the validator's raw messages, which can contain PHI."""
    groups: dict[tuple[str, str, str], int] = {}
    for line in lines:
        if not line.startswith("ERROR "):
            continue
        file_match = re.search(r"([a-z_]+\.csv|manifest\.json)", line)
        field_match = re.search(r"`([a-z_]+)`", line)
        file = file_match.group(1) if file_match else "package"
        field = field_match.group(1) if field_match else "unknown"
        if "is required" in line:
            category = "required_missing"
        elif "not one of" in line:
            category = "invalid_enum"
        elif "not a valid" in line or "not a real" in line or "timezone" in line or "NUL character" in line:
            category = "invalid_type"
        elif "needs at least one" in line or "package_id must be" in line:
            category = "required_missing"
        elif "does not match" in line or "missing" in line:
            category = "missing_reference_or_file"
        elif "duplicate" in line:
            category = "duplicate"
        elif "sum" in line or "total" in line:
            category = "total_mismatch"
        else:
            category = "other_validation_error"
        key = (file, field, category)
        groups[key] = groups.get(key, 0) + 1
    return [{"file": f, "field": c, "category": k, "count": n} for (f, c, k), n in sorted(groups.items())]


def safe_validator_warnings(lines: list[str]) -> list[dict[str, str | int]]:
    """Summarize validator warnings without retaining row values or identifiers."""
    patterns = {
        "appointment_missing_patient_or_block": "no patient and no block_label",
        "procedure_missing_fee": "has no fee in fee_schedules.csv",
        "claim_missing_lines": "claim has no lines",
        "ledger_unusual_sign": "has the unusual sign",
        "payment_method_missing": "without payment_method",
        "posted_after_cutover": "posted after cutover_date",
        "birth_date_missing": "without date_of_birth",
        "guarantor_chain": "guarantor has a guarantor",
        "file_unreferenced": "not referenced by any row",
        "utf8_bom": "has a UTF-8 BOM",
    }
    groups: dict[tuple[str, str], int] = {}
    for line in lines:
        if not line.startswith("WARN "):
            continue
        file_match = re.search(r"([a-z_]+\.csv|files/)", line)
        file = file_match.group(1) if file_match else "package"
        category = next((name for name, marker in patterns.items() if marker in line), "other_warning")
        groups[(file, category)] = groups.get((file, category), 0) + 1
    return [{"file": file, "category": category, "count": count}
            for (file, category), count in sorted(groups.items())]
