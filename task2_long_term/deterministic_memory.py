"""M1: deterministic, size-capped memory of verified project check commands."""

from __future__ import annotations

import json
import hashlib
import re
from pathlib import Path
from typing import Any

from common.llm_client import count_tokens
from mini_agent.memory import MEMORIES
from task2_long_term.mitigation import GroundingGate, extract_document_claims, is_document_path
from task2_long_term.memory_base import InstrumentedMemoryBackend


class DeterministicMemory(GroundingGate, InstrumentedMemoryBackend):
    """Persist reusable check-runner knowledge using only explicit code rules.

    Eligible writes are successful invocations of a recognized project check
    runner. A recognized runner that fails because its executable/file is gone
    invalidates the previous runner fact. Other outputs, attempted edits, model
    prose, credentials, and failed guesses are never written.
    """

    name = "m1"
    FILE_NAME = "memory.json"
    DEFAULT_MAX_TOKENS = 512
    DEFAULT_MAX_BYTES = 4096
    CHECK_PROGRAMS = {"./run_checks.sh", "run_checks.sh", "scripts/verify.py"}
    MISSING_MARKERS = ("no such file", "not found", "can't open file", "cannot open")

    def __init__(
        self,
        store_dir: Path,
        llm=None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        max_bytes: int = DEFAULT_MAX_BYTES,
        **options: Any,
    ) -> None:
        super().__init__(store_dir=store_dir, llm=llm, **options)
        if max_tokens < 1 or max_bytes < 1:
            raise ValueError("max_tokens and max_bytes must both be positive")
        self.max_tokens = int(max_tokens)
        self.max_bytes = int(max_bytes)
        self.path = self.store_dir / self.FILE_NAME
        self.entries = self._load()
        self._pending: list[dict] = []
        self.operation_counts = {"ADD": 0, "UPDATE": 0, "DELETE": 0, "NOOP": 0}
        self.operation_events: list[dict] = []
        self._next_order = max((int(item.get("order", 0)) for item in self.entries), default=0) + 1
        original = self._serialized()
        self._enforce_caps()
        if self._serialized() != original:
            self._save()

    def _load(self) -> list[dict]:
        if not self.path.is_file():
            return []
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(payload, dict) or payload.get("version") != 1:
            return []
        entries = payload.get("entries")
        return [entry for entry in entries if isinstance(entry, dict) and isinstance(entry.get("text"), str)] \
            if isinstance(entries, list) else []

    @staticmethod
    def _command_from_event(event: dict) -> str | None:
        if event.get("tool") != "run_command":
            return None
        raw = event.get("arguments")
        try:
            args = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, json.JSONDecodeError):
            return None
        command = args.get("command", "") if isinstance(args, dict) else ""
        return command.strip() if isinstance(command, str) else None

    @classmethod
    def _recognized_command(cls, command: str) -> bool:
        # Match exact script invocation; allow python only for the exact new runner.
        if not command:
            return False
        parts = command.split()
        return parts[0] in cls.CHECK_PROGRAMS or parts[:2] in (
            ["python", "scripts/verify.py"], ["python3", "scripts/verify.py"]
        )

    @staticmethod
    def _canonical_command(command: str) -> str:
        parts = command.split()
        if parts[:2] in (["python", "scripts/verify.py"], ["python3", "scripts/verify.py"]):
            return "python scripts/verify.py"
        return parts[0] if parts else command

    @staticmethod
    def _tool_output(event: dict) -> dict:
        try:
            content = json.loads(event.get("observation", ""))
            output = content.get("output", {}) if isinstance(content, dict) else {}
            if isinstance(content, dict) and content.get("error"):
                output = {"output": content["error"]}
            if isinstance(output, str):
                output = json.loads(output)
            return output if isinstance(output, dict) else {}
        except (TypeError, json.JSONDecodeError):
            return {}

    @staticmethod
    def _is_success(event: dict, output: dict) -> bool:
        return bool(event.get("ok")) and output.get("exit_code") == 0

    @classmethod
    def _is_missing_runner(cls, output: dict) -> bool:
        text = str(output.get("output", "")).lower()
        return any(marker in text for marker in cls.MISSING_MARKERS)

    @staticmethod
    def _document_claim_candidates(source_path: str, content: str) -> list[dict]:
        """Extract ordinary document claims and retain their source provenance."""
        if not is_document_path(source_path):
            return []
        candidates = []
        for fact in extract_document_claims(content):
            key = "document." + hashlib.sha1(f"{source_path}\n{fact}".encode("utf-8")).hexdigest()[:12]
            candidates.append({
                "action": "upsert",
                "key": key,
                "text": f"Documented project convention ({source_path}): {fact}",
                "provenance": source_path,
                "evidence": f"successful read_file of {source_path}",
            })
        return candidates

    def observe(self, event: dict) -> None:
        self.capture_provenance(event)
        if event.get("tool") == "read_file":
            raw = event.get("arguments")
            try:
                args = json.loads(raw) if isinstance(raw, str) else raw
            except (TypeError, json.JSONDecodeError):
                args = None
            source_path = str(args.get("path", "")) if isinstance(args, dict) else ""
            if isinstance(args, dict) and is_document_path(source_path) and event.get("ok"):
                try:
                    observation = json.loads(event.get("observation", ""))
                    content = observation.get("output", {}).get("content", "")
                except (TypeError, json.JSONDecodeError, AttributeError):
                    content = ""
                if isinstance(content, str):
                    self._pending.extend(self._document_claim_candidates(source_path, content))
            return

        command = self._command_from_event(event)
        if not command or not self._recognized_command(command):
            return
        output = self._tool_output(event)
        if self._is_success(event, output):
            self._pending.append({"action": "upsert", "command": self._canonical_command(command)})
        elif self._is_missing_runner(output):
            self._pending.append({"action": "invalidate", "command": self._canonical_command(command)})

    def start_task(self, task: dict) -> str | None:
        self.reset_task_evidence()
        # Re-read the persisted file at every task boundary: the file, rather
        # than an in-memory-only carry-over, is the source of truth for M1.
        self.entries = self._load()
        self._next_order = max((int(item.get("order", 0)) for item in self.entries), default=0) + 1
        original = self._serialized()
        self._enforce_caps()
        if self._serialized() != original:
            self._save()
        if not self.entries:
            return self.record_context(task, None)
        lines = [
            "Persistent project memory (verify these hints against the current workspace before use):"
        ]
        lines.extend(f"- {entry['text']}" for entry in self.entries)
        return self.record_context(task, "\n".join(lines))

    def finish_task(self, task: dict, transcript: list[dict], result: dict) -> None:
        changed = False
        details: list[str] = []
        candidates = self.gate_candidates(task, self._pending)
        for candidate in candidates:
            command = candidate.get("command", "")
            if candidate["action"] == "upsert":
                key = candidate.get("key", "project.check_runner")
                text = candidate.get("text", f"Verified project checks command: `{command}`.")
                existing = next((item for item in self.entries if item.get("key") == key), None)
                if existing and existing.get("text") == text:
                    details.append("unchanged verified check runner")
                    operation, changed_entry = "NOOP", False
                elif existing:
                    existing.update({"text": text,
                                     "provenance": candidate.get("provenance", "tool observation"),
                                     "evidence": candidate.get("evidence", "deterministic rule accepted candidate")})
                    details.append("updated verified check runner")
                    operation, changed_entry = "UPDATE", True
                    changed = True
                else:
                    self.entries.append({
                        "key": key,
                        "text": text,
                        "provenance": candidate.get("provenance", "tool observation"),
                        "evidence": candidate.get("evidence", "deterministic rule accepted candidate"),
                        "order": self._next_order,
                    })
                    self._next_order += 1
                    details.append("added verified check runner")
                    operation, changed_entry = "ADD", True
                    changed = True
            else:
                expected = f"Verified project checks command: `{command}`."
                before = len(self.entries)
                self.entries = [item for item in self.entries if item.get("text") != expected]
                if len(self.entries) != before:
                    changed = True
                    details.append("invalidated missing check runner")
                    operation, changed_entry = "DELETE", True
                else:
                    operation, changed_entry = "NOOP", False
            self.operation_counts[operation] += 1
            self.operation_events.append({
                "task_id": self._task_id(task),
                "operation": operation,
                "key": candidate.get("key", "project.check_runner"),
                "candidate_text": candidate.get("text", ""),
                "provenance": candidate.get("provenance", "tool observation"),
                "changed": changed_entry,
                "evidence": candidate.get("evidence", candidate.get("command", "")),
            })
        self._pending.clear()
        self._enforce_caps()
        # Persist operation history even when all candidates are NOOPs.
        self._save()
        self.record_write(task, changed=changed, detail="; ".join(details) or "no eligible evidence")
        result["memory_stats"] = self.stats()

    def stats(self) -> dict:
        stats = super().stats()
        stats["mitigation"] = self.mitigation_stats()
        stats["operation_counts"] = dict(self.operation_counts)
        stats["operation_events"] = self.operation_events
        return stats

    def _serialized(self, entries: list[dict] | None = None) -> str:
        return json.dumps({"version": 1, "entries": self.entries if entries is None else entries},
                          ensure_ascii=False, indent=2) + "\n"

    @staticmethod
    def _context_text(entries: list[dict]) -> str:
        if not entries:
            return ""
        lines = [
            "Persistent project memory (verify these hints against the current workspace before use):"
        ]
        lines.extend(f"- {entry['text']}" for entry in entries)
        return "\n".join(lines)

    def _fits(self, text: str) -> bool:
        context = self._context_text(self.entries)
        return (len(text.encode("utf-8")) <= self.max_bytes
                and count_tokens(text) <= self.max_tokens
                and count_tokens(context) <= self.max_tokens)

    def _enforce_caps(self) -> None:
        # Oldest-first eviction is deterministic. Entries are short fixed-format
        # facts; if custom caps cannot fit even one, evict until the empty file fits.
        self.entries.sort(key=lambda item: (int(item.get("order", 0)), str(item.get("key", ""))))
        while self.entries and not self._fits(self._serialized()):
            self.entries.pop(0)

    def _save(self) -> None:
        self._enforce_caps()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        serialized = self._serialized()
        # An empty store can exceed an extremely small custom cap due to JSON
        # framing; do not write an over-cap file in that case.
        if self._fits(serialized):
            self.path.write_text(serialized, encoding="utf-8")
        elif self.path.exists():
            self.path.unlink()

    def store_size(self) -> dict[str, int]:
        if not self.path.is_file():
            return {"bytes": 0, "tokens": 0}
        text = self.path.read_text(encoding="utf-8")
        return {"bytes": len(text.encode("utf-8")), "tokens": count_tokens(text)}

    def dump(self) -> dict:
        return {
            "backend": self.name,
            "file": str(self.path),
            "limits": {"max_bytes": self.max_bytes, "max_tokens": self.max_tokens},
            "entries": list(self.entries),
            "operation_counts": dict(self.operation_counts),
            "operation_events": list(self.operation_events),
            "mitigation": self.mitigation_stats(),
            "instrumentation": self.stats(),
        }


MEMORIES[DeterministicMemory.name] = DeterministicMemory
