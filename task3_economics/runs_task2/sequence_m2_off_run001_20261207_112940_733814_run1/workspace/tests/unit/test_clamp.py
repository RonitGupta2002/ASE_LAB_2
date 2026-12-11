"""Tests for clamp."""

from lumen.core.registry import get_stage
from lumen.transforms.clamp import Clamp


def test_clamp_applies_default_bounds():
    stage = Clamp()
    records = [{"value": -5}, {"value": 50}, {"value": 150}]

    assert stage.apply(records) == [{"value": 0}, {"value": 50}, {"value": 100}]


def test_clamp_supports_custom_field_and_bounds():
    stage = Clamp(field="score", minimum=10, maximum=20)
    records = [{"score": 0}, {"score": 15}, {"score": 25}]

    assert stage.apply(records) == [{"score": 10}, {"score": 15}, {"score": 20}]


def test_clamp_is_registered():
    assert get_stage("clamp") is Clamp
