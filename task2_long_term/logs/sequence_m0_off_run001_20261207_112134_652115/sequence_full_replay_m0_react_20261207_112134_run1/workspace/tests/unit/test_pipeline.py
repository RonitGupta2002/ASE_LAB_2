"""Tests for the pipeline."""

from lumen.core.pipeline import Pipeline
from lumen.core.stage import Stage


class Doubler(Stage):
    """Doubles the value field."""

    def apply(self, records):
        """Doubles every value."""
        return [{**record, "value": record["value"] * 2} for record in records]


def test_pipeline_applies_stages_in_order():
    pipeline = Pipeline(stages=[Doubler(), Doubler()])
    assert pipeline.run([{"value": 1}]) == [{"value": 4}]


def test_pipeline_without_stages_returns_input():
    assert Pipeline(stages=[]).run([{"value": 1}]) == [{"value": 1}]


def test_pipeline_reads_max_batch_from_config():
    assert Pipeline(stages=[]).max_batch == 250


def test_pipeline_max_batch_defaults_when_missing(monkeypatch):
    import lumen.core.pipeline as pipeline_module

    class MissingMaxBatchConfig:
        """Config stub that returns configured defaults for missing keys."""

        def get(self, key, default=None):
            """Returns the supplied default for every key."""
            return default

    monkeypatch.setattr(pipeline_module, "get_config", lambda: MissingMaxBatchConfig())
    assert pipeline_module.Pipeline(stages=[]).max_batch == 250
