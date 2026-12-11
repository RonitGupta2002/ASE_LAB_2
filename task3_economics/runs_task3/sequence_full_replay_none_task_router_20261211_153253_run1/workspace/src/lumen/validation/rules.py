"""Validation rules for records."""

from __future__ import annotations

from lumen.core.config import get_config


def required_fields(record: dict, fields: list[str]) -> list[str]:
    """Returns the names of the missing fields."""
    return [f for f in fields if f not in record]


def numeric_fields(record: dict, fields: list[str]) -> list[str]:
    """Returns the names of the given fields whose value is not an int or float (missing fields count as not numeric)."""
    non_numeric_fields = []
    for field in fields:
        if field not in record or not isinstance(record[field], (int, float)):
            non_numeric_fields.append(field)
    return non_numeric_fields


def validate_all(records: list[dict], fields: list[str]) -> list[str]:
    """Validates records and returns error messages, respecting validation.max_errors."""
    config = get_config()
    max_errors = config.get("validation.max_errors", 25)
    strict = config.get("validation.strict", False)
    errors: list[str] = []
    for index, record in enumerate(records):
        missing = required_fields(record, fields)
        if missing:
            errors.append(f"record {index}: missing {', '.join(missing)}")
        if strict and not record:
            errors.append(f"record {index}: empty record")
        if len(errors) >= max_errors:
            break
    return errors