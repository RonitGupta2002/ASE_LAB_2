"""Tests for clamp."""

from lumen.transforms.clamp import Clamp


def test_clamp_applies_default_bounds():
    stage = Clamp()
    assert stage.apply([
        {'value': -5, 'id': 1},
        {'value': 50, 'id': 2},
        {'value': 150, 'id': 3},
    ]) == [
        {'value': 0, 'id': 1},
        {'value': 50, 'id': 2},
        {'value': 100, 'id': 3},
    ]


def test_clamp_accepts_custom_field_and_bounds():
    stage = Clamp(field='score', minimum=10, maximum=20)
    assert stage.apply([{'score': 5}, {'score': 15}, {'score': 25}]) == [
        {'score': 10},
        {'score': 15},
        {'score': 20},
    ]


def test_clamp_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("clamp") is Clamp
