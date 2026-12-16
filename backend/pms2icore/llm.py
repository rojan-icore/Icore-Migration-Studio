"""Structured-output OpenAI mapping calls. No source rows are passed here."""
from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from .engine import OPS, schema_for_target, validate_mapping
from .privacy import log_request

DEFAULT_MODEL = "gpt-6-luna"
SYSTEM_MAP = (
    "You map a dental practice management system's database export into the iCoreOS Import Package format. "
    "You receive the target file specification and privacy-safe source profiles. Return only a mapping spec matching "
    "the JSON schema. Use only allowed operations; every required target column must be mapped or listed in "
    "unmapped_required with a reason. Foreign keys must use the same ID expression as their target file. "
    "Ledger amounts are signed: positive means owed, negative means paid or credited. Datetimes are office "
    "wall-clock time. Never invent a column absent from the profile. When uncertain, map it with confidence "
    "below 0.8 and explain why. Never request or produce patient rows, code, SQL or executable text. "
    "Every source must include all schema fields; set unused column expressions to null. "
    "A value_map must read a column whose profile lists top_values (a code or lookup_label column), "
    "joining the lookup table when its label explains the code; codes from other columns cannot be mapped. "
    "Write every source column as table.column using the profile's table name (no .csv), and refer to an "
    "aggregate's result as agg.<aggregate name>."
)


def api_schema(schema: dict) -> dict:
    """Remove JSON Schema features unsupported by strict Structured Outputs."""
    def clean(value: Any) -> Any:
        if isinstance(value, list):
            return [clean(item) for item in value]
        if not isinstance(value, dict):
            return value
        result = {key: clean(item) for key, item in value.items()
                  if key not in {"$schema", "title", "minimum", "maximum", "minItems", "maxItems", "prefixItems"}}
        if "prefixItems" in value:
            result["items"] = {"type": "string"}
        if "type" not in result and (isinstance(result.get("enum"), list) or
                                     ("const" in result and not isinstance(result["const"], dict))):
            result["type"] = "string"
        return result
    return clean(schema)


class MapperClient:
    def __init__(self, run_dir: Path, client: Any = None, model: str | None = None):
        self.run_dir = run_dir
        self.model = model or os.getenv("OPENAI_MODEL") or DEFAULT_MODEL
        if client is None:
            from openai import OpenAI
            if not os.getenv("OPENAI_API_KEY"):
                raise RuntimeError("OPENAI_API_KEY is missing; set it in backend/.env or use --mapping")
            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.client = client
        self._lock = threading.Lock()
        self.usage = {"model": self.model, "calls": 0, "input_tokens": 0, "output_tokens": 0, "estimated_usd": 0.0}

    def _record_usage(self, response: Any) -> None:
        usage = getattr(response, "usage", None)
        if not usage:
            return
        with self._lock:
            self.usage["input_tokens"] += int(getattr(usage, "input_tokens", 0) or 0)
            self.usage["output_tokens"] += int(getattr(usage, "output_tokens", 0) or 0)
            in_rate = os.getenv("OPENAI_INPUT_USD_PER_M") or ("0.1" if self.model == DEFAULT_MODEL else None)
            out_rate = os.getenv("OPENAI_OUTPUT_USD_PER_M") or ("0.5" if self.model == DEFAULT_MODEL else None)
            self.usage["estimated_usd"] = (round((self.usage["input_tokens"] * float(in_rate) + self.usage["output_tokens"] * float(out_rate)) / 1_000_000, 6)
                                            if in_rate and out_rate else None)

    def save_usage(self) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        with self._lock:
            (self.run_dir / "usage.json").write_text(json.dumps(self.usage, indent=2) + "\n")

    def ask(self, label: str, system: str, payload: dict, schema: dict, validator=None) -> dict:
        last_error = None
        safe_label = re.sub(r"[^A-Za-z0-9_-]", "_", label)[:64]
        for schema_attempt in range(3):
            message = {**payload}
            if last_error:
                message["schema_error"] = last_error
            request = {"model": self.model,
                       "input": [{"role": "system", "content": system},
                                 {"role": "user", "content": json.dumps(message, ensure_ascii=False)}],
                       "text": {"format": {"type": "json_schema", "name": safe_label.replace("-", "_"),
                                           "strict": True, "schema": api_schema(schema)}},
                       "store": False}
            for retry in range(5):
                log_request(self.run_dir, f"{safe_label}-{schema_attempt}-{retry}", request)
                with self._lock:
                    self.usage["calls"] += 1
                try:
                    response = self.client.responses.create(**request)
                    self._record_usage(response)
                    data = json.loads(response.output_text)
                    if validator:
                        validator(data)
                    self.save_usage()
                    return data
                except Exception as exc:
                    status = getattr(exc, "status_code", None)
                    if status == 429 or status in {500, 502, 503, 504}:
                        if retry < 4:
                            time.sleep(min(16, 2**retry) + random.random())
                            continue
                    if status is not None:
                        self.save_usage()
                        raise RuntimeError(f"OpenAI request failed (HTTP {status})") from None
                    path = getattr(exc, "absolute_path", None)
                    if path is not None:
                        last_error = f"JSON schema error at {'/'.join(map(str, path))}: {getattr(exc, 'validator', 'invalid value')}"
                    elif isinstance(exc, (ValueError, KeyError)):
                        last_error = f"{type(exc).__name__}: {str(exc)[:250]}"
                    else:
                        last_error = f"{type(exc).__name__}: structured response rejected"
                    break
        self.save_usage()
        raise ValueError(f"Structured output failed validation 3 times: {last_error}")


def identify_schema(tables: list[str], targets: list[str]) -> dict:
    table = {"type": "object", "additionalProperties": False,
             "properties": {"table": {"type": "string", "enum": tables},
                            "entities": {"type": "array", "items": {"type": "string", "enum": targets + ["ignore"]}},
                            "reason": {"type": "string"}}, "required": ["table", "entities", "reason"]}
    return {"type": "object", "additionalProperties": False,
            "properties": {"system": {"type": "string"}, "confidence": {"type": "number"},
                           "tables": {"type": "array", "items": table}},
            "required": ["system", "confidence", "tables"]}


def value_map_schema(values: list[str], allowed: list[str]) -> dict:
    return {"type": "object", "additionalProperties": False,
            "properties": {"values": {"type": "object", "additionalProperties": False,
                                      "properties": {value: {"type": "string", "enum": allowed + [""]} for value in values},
                                      "required": values},
                           "default": {"type": "string", "enum": allowed + [""]},
                           "confidence": {"type": "number"}, "reason": {"type": "string"}},
            "required": ["values", "default", "confidence", "reason"]}


def map_target(client: MapperClient, entity: dict, profiles: list[dict], hints: str, prior: dict,
               source_headers: dict[str, list[str]]) -> dict:
    fields = [field["name"] for field in entity["fields"]]
    schema = schema_for_target(fields)
    payload = {"target": entity, "source_profiles": profiles, "source_hints": hints,
               "prior_mappings": prior, "allowed_operations": sorted(OPS)}
    def validate(value: dict) -> None:
        if value["target"] != entity["file"]:
            raise ValueError("Wrong target file")
        validate_mapping(value, fields, source_headers, None)
    return client.ask(f"map-{entity['file'][:-4]}", SYSTEM_MAP, payload, schema, validate)
