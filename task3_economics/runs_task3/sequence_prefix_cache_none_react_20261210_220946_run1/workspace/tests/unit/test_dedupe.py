"""Tests for dedupe."""

from lumen.core.registry import get_stage
from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_for_each_id():
    records = [
        {"id": 1, "value": "first"},
        {"id": 2, "value": "other"},
        {"id": 1, "value": "duplicate"},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_supports_a_custom_field_and_is_registered():
    stage = Dedupe(field="name")
    assert stage.apply([{"name": "a"}, {"name": "a"}, {"name": "b"}]) == [
        {"name": "a"},
        {"name": "b"},
    ]
    assert get_stage("dedupe") is Dedupe
