"""Shared instrumented base for Task 2 memory backends.

Load with ``--extra-modules task2_long_term/memory_base.py`` before loading a
concrete backend. The interface deliberately subclasses the mini-agent seam;
the agent and runner themselves remain untouched.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from common.llm_client import count_tokens
from mini_agent.memory import MemoryBackend


class InstrumentedMemoryBackend(MemoryBackend):
    """Adds common read/write and context-size instrumentation."""

    def __init__(self, store_dir: Path, llm=None, **options: Any) -> None:
        super().__init__(store_dir=store_dir, llm=llm, **options)
        self.context_tokens_by_task: dict[str, int] = {}
        self.events: list[dict[str, Any]] = []
        self._current_task_id: str | None = None
        self._read_count = 0
        self._write_count = 0
        self._stats_view: dict[str, Any] = {}

    @staticmethod
    def _task_id(task: dict) -> str:
        return str(task.get("id", "unknown"))

    def record_context(self, task: dict, text: str | None) -> str | None:
        """Record the memory payload size and its read event; return it unchanged."""
        task_id = self._task_id(task)
        payload = text or ""
        tokens = count_tokens(payload) if payload else 0
        self._current_task_id = task_id
        self.context_tokens_by_task[task_id] = tokens
        self._read_count += 1
        self.events.append({
            "event": "read",
            "task_id": task_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "context_tokens": tokens,
            "characters": len(payload),
            "returned_memory": bool(payload),
        })
        return text

    def record_write(self, task: dict, *, changed: bool, detail: str = "") -> None:
        """Record one task-end write decision, including deterministic no-op decisions."""
        self._write_count += 1
        size = self.store_size()
        self.events.append({
            "event": "write",
            "task_id": self._task_id(task),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "changed": changed,
            "detail": detail,
            "store_size_bytes": size["bytes"],
            "store_size_tokens": size["tokens"],
        })
        # Agent.run snapshots stats immediately before finish_task. Refreshing
        # this shared view makes that result include the corresponding write.
        self.stats()

    def store_size(self) -> dict[str, int]:
        """Current persistent store size in bytes and approximate tokens."""
        return {"bytes": 0, "tokens": 0}

    def stats(self) -> dict:
        size = self.store_size()
        current = {
            "backend": self.name,
            "context_tokens_by_task": self.context_tokens_by_task,
            "context_tokens_total": sum(self.context_tokens_by_task.values()),
            "store_size_bytes": size["bytes"],
            "store_size_tokens": size["tokens"],
            "read_events": self._read_count,
            "write_events": self._write_count,
            "events": self.events,
        }
        self._stats_view.clear()
        self._stats_view.update(current)
        return self._stats_view

    def dump(self) -> dict:
        return {"backend": self.name, "instrumentation": self.stats()}
