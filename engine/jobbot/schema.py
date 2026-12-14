"""Load the shared contract and validate payloads."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from jobbot.paths import CONTRACTS, FIXTURES


class ContractError(ValueError):
    pass


@lru_cache(maxsize=8)
def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((CONTRACTS / name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _errors(validator: Draft202012Validator, payload: Any) -> str:
    found = sorted(validator.iter_errors(payload), key=lambda err: list(err.path))
    if not found:
        return ""
    parts = []
    for err in found[:6]:
        where = "/".join(str(item) for item in err.path) or "(root)"
        parts.append(f"{where}: {err.message}")
    return "; ".join(parts)


def validate_profile(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise ContractError("profile must be an object")
    message = _errors(_validator("master-profile.schema.json"), payload)
    if message:
        raise ContractError(message)
    return payload


def validate_job(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise ContractError("job must be an object")
    message = _errors(_validator("job-posting.schema.json"), payload)
    if message:
        raise ContractError(message)
    if len(payload.get("description") or "") > 20000:
        raise ContractError("description is longer than 20000 characters")
    return payload


def check_contract_files() -> None:
    for name in (
        "master-profile.schema.json",
        "job-posting.schema.json",
        "generate-request.schema.json",
        "generate-response.schema.json",
        "application-record.schema.json",
    ):
        schema = json.loads((CONTRACTS / name).read_text(encoding="utf-8"))
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            raise ContractError(f"{name}: {exc.message}") from exc


def example_profile() -> dict:
    return validate_profile(json.loads((FIXTURES / "example-profile.json").read_text(encoding="utf-8")))


def sample_jobs() -> list[dict]:
    raw = json.loads((FIXTURES / "sample-jobs.json").read_text(encoding="utf-8"))
    jobs = []
    for item in raw:
        item = dict(item)
        item.pop("id", None)
        jobs.append(validate_job(item))
    return jobs
