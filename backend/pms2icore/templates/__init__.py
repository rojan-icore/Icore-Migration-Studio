"""Checked mappings for known source systems.

A template target is used as-is when the export has every table and column it reads;
any target it cannot cover is left for AI mapping. Templates follow the source
system's rules as iCoreOS's own importer applies them (see build_eaglesoft.py).
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from ..engine import validate_mapping

HERE = Path(__file__).resolve().parent
TEMPLATES = {"eaglesoft": HERE / "eaglesoft.json"}


def load_template(system: str) -> dict | None:
    path = TEMPLATES.get((system or "").lower().replace(" ", ""))
    return json.loads(path.read_text()) if path else None


def apply_template(system: str, headers: dict[str, list[str]], entities: list[dict]) -> tuple[dict, dict, list[str]]:
    """(covered target files, the value maps they use, targets left for AI)."""
    template = load_template(system)
    if not template:
        return {}, {}, [entity["file"] for entity in entities]
    covered, left = {}, []
    value_maps = template["value_maps"]
    for entity in entities:
        spec = copy.deepcopy(template["files"].get(entity["file"]))
        if spec is None:
            left.append(entity["file"])
            continue
        try:
            validate_mapping(spec, [field["name"] for field in entity["fields"]], headers, value_maps)
        except (ValueError, KeyError):
            left.append(entity["file"])
            continue
        covered[entity["file"]] = spec
    used = {name for name in value_maps if any(f'"map": "{name}"' in json.dumps(spec) for spec in covered.values())}
    return covered, {name: copy.deepcopy(value_maps[name]) for name in sorted(used)}, left
