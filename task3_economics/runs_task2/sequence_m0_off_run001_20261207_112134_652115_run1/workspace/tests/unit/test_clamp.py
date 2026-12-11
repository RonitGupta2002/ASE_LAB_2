"""Tests for clamp."""

from lumen.core.registry import get_stage
from lumen.transforms.clamp import Clamp


def test_clamp_applies_default_bounds():
    stage = Clamp()
    assert stage.apply([{'value': -5, 'id': 1}, {'value': 50, 'id': 2}, {'value': 150, 'id': 3}]) == [
        {'value': 0, 'id': 1},
        {'value': 50, 'id': 2},
        {'value': 100, 'id': 3},
    ]


def test_clamp_supports_custom_field_bounds_and_missing_field():
    stage = Clamp(field='score', minimum=10, maximum=20)
    assert stage.apply([{'score': 5}, {'score': 15}, {'score': 25}, {'id': 4}]) == [
        {'score': 10},
        {'score': 15},
        {'score': 20},
        {'id': 4, 'score': 10},
    ]


def test_clamp_is_registered():
    assert get_stage('clamp') is Clamp
