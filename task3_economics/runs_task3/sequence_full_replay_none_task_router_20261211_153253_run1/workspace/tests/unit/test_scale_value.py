"""Tests for scale_value."""

from lumen.transforms.scale_value import ScaleValue


def test_scale_value_applies():
    stage = ScaleValue()
    assert stage.apply([{'value': 4, 'id': 1}, {'value': 12, 'id': 2}]) == [{'value': 8.0, 'id': 1}, {'value': 24.0, 'id': 2}]


def test_scale_value_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("scale_value") is ScaleValue


def test_scale_value_skips_records_with_missing_field():
    records = [
        {"value": 4, "id": 1},
        {"other": 2, "id": 2},
        {"value": 12, "id": 3},
    ]

    assert ScaleValue().apply(records) == [
        {"value": 8.0, "id": 1},
        {"value": 24.0, "id": 3},
    ]
