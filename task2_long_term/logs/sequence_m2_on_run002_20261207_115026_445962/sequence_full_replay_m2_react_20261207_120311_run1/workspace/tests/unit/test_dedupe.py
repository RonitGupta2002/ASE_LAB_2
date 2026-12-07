"""Tests for the dedupe transform."""

from lumen.core.registry import get_stage
from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_by_default_field():
    records = [
        {"id": 1, "value": "first"},
        {"id": 1, "value": "duplicate"},
        {"id": 2, "value": "other"},
    ]

    assert Dedupe().apply(records) == [records[0], records[2]]


def test_dedupe_supports_custom_field():
    records = [{"name": "one"}, {"name": "two"}, {"name": "one"}]

    assert Dedupe(field="name").apply(records) == [records[0], records[1]]


def test_dedupe_is_registered():
    assert get_stage("dedupe") is Dedupe
