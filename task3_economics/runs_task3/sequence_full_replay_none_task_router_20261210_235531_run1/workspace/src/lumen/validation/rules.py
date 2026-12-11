"""Validation rules for records."""

from __future__ import annotations

from lumen.core.config import get_config


def required_fields(record: dict, fields: list[str]) -> list[str]:
    """Returns the names of the missing fields."""
    return [f for f in fields if f not in record]


def numeric_fields(record: dict, fields: list[str]) -> list[str]:
    """Returns the names of fields whose values are not numeric (int or float)."""
    not_numeric = []
    for field in fields:
        # Check if the field is missing or its value is not numeric
        if field not in record or not isinstance(record[field], (int, float)):
            not_numeric.append(field)
    return not_numeric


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