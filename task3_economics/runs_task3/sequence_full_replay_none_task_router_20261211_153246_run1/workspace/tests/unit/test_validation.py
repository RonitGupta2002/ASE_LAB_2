"""Tests for validation rules."""

from lumen.validation.rules import numeric_fields, required_fields, validate_all


def test_required_fields():
    assert required_fields({"a": 1}, ["a", "b"]) == ["b"]


def test_validate_all():
    assert validate_all([{"a": 1}, {}], ["a"]) == ["record 1: missing a"]


def test_numeric_fields():
    assert numeric_fields({"integer": 1, "float": 2.5, "text": "3", "boolean": True}, [
        "integer", "float", "text", "boolean", "missing"
    ]) == ["text", "boolean", "missing"]
