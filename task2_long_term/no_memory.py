"""M0: instrumented baseline that never stores or returns memory facts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mini_agent.memory import MEMORIES
from task2_long_term.memory_base import InstrumentedMemoryBackend


class NoPersistentMemory(InstrumentedMemoryBackend):
    """A zero-persistence backend; its counters are run-local instrumentation only."""

    name = "m0"

    def __init__(self, store_dir: Path, llm=None, **options: Any) -> None:
        super().__init__(store_dir=store_dir, llm=llm, **options)

    def start_task(self, task: dict) -> str | None:
        self.record_context(task, None)
        return None

    def finish_task(self, task: dict, transcript: list[dict], result: dict) -> None:
        self.record_write(task, changed=False, detail="M0 does not persist task data")
        result["memory_stats"] = self.stats()

    def dump(self) -> dict:
        return {
            "backend": self.name,
            "persistent_entries": [],
            "instrumentation": self.stats(),
        }


MEMORIES[NoPersistentMemory.name] = NoPersistentMemory
MEMORIES["none"] = NoPersistentMemory
