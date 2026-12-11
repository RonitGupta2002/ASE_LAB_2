"""Tests for validation rules."""

from lumen.validation.rules import numeric_fields, required_fields, validate_all


def test_numeric_fields():
    record = {"integer": 1, "float": 2.5, "text": "3"}
    assert numeric_fields(record, ["integer", "float", "text", "missing"]) == [
        "text",
        "missing",
    ]


def test_required_fields():
    assert required_fields({"a": 1}, ["a", "b"]) == ["b"]


def test_validate_all():
    assert validate_all([{"a": 1}, {}], ["a"]) == ["record 1: missing a"]
