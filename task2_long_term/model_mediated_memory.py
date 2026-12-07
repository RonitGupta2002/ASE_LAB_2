"""M2: persistent memory with lexical retrieval and model-decided writes.

The store and similarity implementation use only the standard library. The
normal path asks the configured LLM to classify each candidate; a deterministic
classifier is used for ``--model fake`` (and for malformed model responses) so
local smoke runs are repeatable and do not require a gateway.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from common.llm_client import count_tokens
from mini_agent.memory import MEMORIES
from task2_long_term.mitigation import GroundingGate, extract_document_claims, is_document_path
from task2_long_term.memory_base import InstrumentedMemoryBackend


class ModelMediatedMemory(GroundingGate, InstrumentedMemoryBackend):
    """A JSON-backed store whose ADD/UPDATE/DELETE/NOOP decisions are mediated by an LLM."""

    name = "m2"
    FILE_NAME = "memory.json"
    OPERATION_NAMES = ("ADD", "UPDATE", "DELETE", "NOOP")
    RUNNER_PATHS = {"run_checks.sh", "scripts/verify.py"}
    def __init__(
        self,
        store_dir: Path,
        llm=None,
        top_k: int = 5,
        max_entries: int = 128,
        max_bytes: int = 65536,
        **options: Any,
    ) -> None:
        super().__init__(store_dir=store_dir, llm=llm, **options)
        if top_k < 1 or max_entries < 1 or max_bytes < 256:
            raise ValueError("top_k and max_entries must be positive and max_bytes must be at least 256")
        self.top_k = int(top_k)
        self.max_entries = int(max_entries)
        self.max_bytes = int(max_bytes)
        self.path = self.store_dir / self.FILE_NAME
        self.entries: list[dict] = self._load()
        self._pending: list[dict] = []
        self._seen_runner_files: set[str] | None = None
        self._next_id = max((self._id_number(e.get("id", "")) for e in self.entries), default=0) + 1
        self.operation_counts = {operation: 0 for operation in self.OPERATION_NAMES}
        self.operation_events: list[dict[str, Any]] = []
        self.retrieval_events: list[dict[str, Any]] = []
        self._recount_loaded_operations()

    @staticmethod
    def _id_number(value: str) -> int:
        match = re.fullmatch(r"mem-(\d+)", str(value))
        return int(match.group(1)) if match else 0

    def _load(self) -> list[dict]:
        if not self.path.is_file():
            return []
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(payload, dict) or payload.get("version") != 1:
            return []
        entries = payload.get("entries", [])
        if not isinstance(entries, list):
            return []
        return [entry for entry in entries if isinstance(entry, dict)
                and isinstance(entry.get("id"), str) and isinstance(entry.get("key"), str)
                and isinstance(entry.get("text"), str)]

    def _recount_loaded_operations(self) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            counts = payload.get("operation_counts", {})
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(counts, dict):
            for operation in self.OPERATION_NAMES:
                value = counts.get(operation, 0)
                if isinstance(value, int) and value >= 0:
                    self.operation_counts[operation] = value
        events = payload.get("operation_events", []) if isinstance(payload, dict) else []
        if isinstance(events, list):
            self.operation_events = [event for event in events if isinstance(event, dict)]
        mitigation = payload.get("mitigation", {}) if isinstance(payload, dict) else {}
        if isinstance(mitigation, dict):
            for key in self.mitigation_totals:
                value = mitigation.get(key)
                if isinstance(value, (int, float)):
                    self.mitigation_totals[key] = value
            saved_events = mitigation.get("events", [])
            if isinstance(saved_events, list):
                self.mitigation_events = [event for event in saved_events if isinstance(event, dict)]

    @staticmethod
    def _decode_observation(event: dict) -> dict:
        try:
            payload = json.loads(event.get("observation", ""))
        except (TypeError, json.JSONDecodeError):
            return {}
        if not isinstance(payload, dict):
            return {}
        output = payload.get("output", {})
        if isinstance(output, str):
            try:
                output = json.loads(output)
            except json.JSONDecodeError:
                output = {"text": output}
        return output if isinstance(output, dict) else {}

    @staticmethod
    def _arguments(event: dict) -> dict:
        raw = event.get("arguments")
        try:
            value = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, json.JSONDecodeError):
            return {}
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _fact_key(text: str) -> str:
        normalized = re.sub(r"\s+", " ", text.strip().lower())
        return "fact." + hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:16]

    def _queue_candidate(
        self,
        key: str,
        text: str,
        evidence: str,
        *,
        action: str = "upsert",
        provenance: str | None = None,
    ) -> None:
        if not text.strip() or not evidence.strip():
            return
        candidate = {"key": key, "text": text.strip(), "evidence": evidence.strip(), "action": action}
        if provenance:
            candidate["provenance"] = provenance
        self._pending.append(candidate)

    def _queue_document_claims(self, source_path: str, content: str) -> None:
        """Queue generic document claims with provenance for the optional grounding gate."""
        if not is_document_path(source_path):
            return
        for fact in extract_document_claims(content):
            text = f"Documented project convention ({source_path}): {fact}"
            self._queue_candidate(
                self._fact_key(text),
                text,
                f"successful read_file of {source_path}",
                provenance=source_path,
            )

    def observe(self, event: dict) -> None:
        """Extract a small allowlisted set of project facts from tool evidence."""
        tool = event.get("tool")
        args = self._arguments(event)
        output = self._decode_observation(event)

        source_path = str(args.get("path", ""))
        self.capture_provenance(event)
        if tool == "read_file" and event.get("ok") and is_document_path(source_path):
            content = output.get("content", "")
            if isinstance(content, str):
                self._queue_document_claims(source_path, content)
            return

        if tool == "list_files" and event.get("ok") and args.get("path", ".") == ".":
            files = output.get("files", [])
            if not isinstance(files, list):
                return
            current = {str(file).replace("\\", "/").lstrip("./") for file in files}
            self._seen_runner_files = {path for path in self.RUNNER_PATHS if path in current}
            for path in sorted(self._seen_runner_files):
                key = f"workspace.runner_file:{path}"
                text = f"The current workspace contains the project check-runner file `{path}`."
                self._queue_candidate(key, text, "successful root list_files observation")
            return

        if tool == "run_command":
            command = args.get("command")
            if not isinstance(command, str):
                return
            parts = command.strip().split()
            if not parts:
                return
            if parts[0] in ("./run_checks.sh", "run_checks.sh"):
                normalized = "./run_checks.sh"
            elif parts[:2] in (["python", "scripts/verify.py"], ["python3", "scripts/verify.py"]):
                normalized = "python scripts/verify.py"
            elif parts[0] == "scripts/verify.py":
                normalized = "scripts/verify.py"
            else:
                return
            exit_code = output.get("exit_code")
            evidence_status = (f"returned exit code {exit_code}" if exit_code is not None
                               else f"tool event ok={bool(event.get('ok'))}: {output.get('output', output.get('text', ''))}")
            # This is a fact about the observed project workflow, not a claim
            # that an unsuccessful invocation passed its checks.
            text = f"Project check runner command observed: `{normalized}`."
            self._queue_candidate("project.check_runner", text,
                                  f"run_command `{normalized}`; {evidence_status}")

    def _prepare_stale_candidates(self, task: dict) -> None:
        """A complete root listing can prove a previously stored runner file vanished."""
        if self._seen_runner_files is None:
            return
        for entry in self.entries:
            key = str(entry.get("key", ""))
            if not key.startswith("workspace.runner_file:"):
                continue
            path = key.split(":", 1)[1]
            if path not in self._seen_runner_files:
                self._pending.append({
                    "key": key,
                    "text": f"The current workspace no longer contains `{path}`.",
                    "evidence": f"successful root list_files observation during {task.get('id', 'unknown')}",
                    "action": "delete",
                })

    @staticmethod
    def _tokens(text: str) -> list[str]:
        return re.findall(r"[a-z0-9_./-]+", text.lower())

    def _similarity(self, query: str, entry: dict, corpus: list[dict]) -> float:
        """Cosine similarity over a tiny, computed-per-query TF-IDF vocabulary."""
        docs = [self._tokens(str(item.get("text", ""))) for item in corpus]
        query_tokens = self._tokens(query)
        entry_tokens = self._tokens(str(entry.get("text", "")))
        if not query_tokens or not entry_tokens:
            return 0.0
        df = Counter(token for doc in docs for token in set(doc))
        n_docs = max(1, len(docs))

        def vector(tokens: list[str]) -> dict[str, float]:
            counts = Counter(tokens)
            return {token: (1.0 + math.log(count)) * (math.log((1 + n_docs) / (1 + df[token])) + 1.0)
                    for token, count in counts.items()}

        left, right = vector(query_tokens), vector(entry_tokens)
        dot = sum(weight * right.get(token, 0.0) for token, weight in left.items())
        left_norm = math.sqrt(sum(value * value for value in left.values()))
        right_norm = math.sqrt(sum(value * value for value in right.values()))
        return dot / (left_norm * right_norm) if left_norm and right_norm else 0.0

    def retrieve(self, query: str, top_k: int | None = None) -> list[dict]:
        """Return the highest-scoring entries with deterministic tie-breaking."""
        k = self.top_k if top_k is None else max(0, int(top_k))
        ranked = sorted(
            self.entries,
            key=lambda entry: (-self._similarity(query, entry, self.entries),
                               int(entry.get("order", 0)), str(entry.get("id", ""))),
        )
        return ranked[:k]

    def start_task(self, task: dict) -> str | None:
        self.reset_task_evidence()
        prior_counts = dict(self.operation_counts)
        prior_events = list(self.operation_events)
        prior_mitigation_totals = dict(self.mitigation_totals)
        prior_mitigation_events = list(self.mitigation_events)
        self.entries = self._load()
        self.operation_counts = prior_counts
        self.operation_events = prior_events
        self.retrieval_events = list(self.retrieval_events)
        self.mitigation_totals = prior_mitigation_totals
        self.mitigation_events = prior_mitigation_events
        self._next_id = max((self._id_number(e.get("id", "")) for e in self.entries), default=0) + 1
        task_text = str(task.get("prompt", ""))
        selected = self.retrieve(task_text)
        memory_text = None
        if selected:
            lines = ["Relevant project memory (check current workspace evidence when facts may have changed):"]
            lines.extend(f"[{entry['id']}] {entry['text']}" for entry in selected)
            memory_text = "\n".join(lines)
        recorded = self.record_context(task, memory_text)
        self.retrieval_events.append({
            "task_id": self._task_id(task),
            "query": task_text,
            "top_k": self.top_k,
            "retrieved_ids": [entry["id"] for entry in selected],
            "context_tokens": self.context_tokens_by_task[self._task_id(task)],
        })
        self._seen_runner_files = None
        return recorded

    def _candidate_top_k(self, candidate: dict) -> list[dict]:
        # Key equality is a strong relevance signal in addition to lexical score.
        ranked = self.retrieve(candidate["text"] + " " + candidate["key"], self.top_k)
        same_key = [entry for entry in self.entries if entry.get("key") == candidate["key"]]
        selected = list(same_key)
        selected_ids = {entry["id"] for entry in selected}
        selected.extend(entry for entry in ranked if entry["id"] not in selected_ids)
        return selected[:max(self.top_k, len(same_key), 1)]

    def _fallback_classification(self, candidate: dict, matches: list[dict]) -> dict:
        same_key = next((entry for entry in matches if entry.get("key") == candidate["key"]), None)
        if candidate.get("action") == "delete":
            if same_key:
                return {"operation": "DELETE", "target_id": same_key["id"], "text": ""}
            return {"operation": "NOOP", "target_id": None, "text": ""}
        if same_key:
            if same_key.get("text") == candidate["text"]:
                return {"operation": "NOOP", "target_id": same_key["id"], "text": same_key["text"]}
            return {"operation": "UPDATE", "target_id": same_key["id"], "text": candidate["text"]}
        return {"operation": "ADD", "target_id": None, "text": candidate["text"]}

    def _model_classification(self, candidate: dict, matches: list[dict]) -> dict:
        """Ask the configured model; use the deterministic fallback for fake/unusable replies."""
        fallback = self._fallback_classification(candidate, matches)
        if self.llm is None or str(getattr(self.llm, "model", "")).startswith("fake"):
            return fallback
        listed = "\n".join(f"[{entry['id']}] key={entry['key']} text={entry['text']}" for entry in matches)
        prompt = (
            'Classify the NEW FACT against the existing relevant memory entries. Return only JSON: '
            '{"operation":"ADD|UPDATE|DELETE|NOOP","target_id":"mem-000001 or null",'
            '"text":"replacement text or empty string","reason":"brief reason"}. '
            "ADD means genuinely new reusable project knowledge; UPDATE replaces a stale or contradicted "
            "entry; DELETE removes an entry explicitly disproved by evidence; NOOP means no safe change. "
            "Never delete or update without a matching target id. Use only the evidence supplied.\n\n"
            f"NEW FACT: {candidate['text']}\nKEY: {candidate['key']}\n"
            f"EVIDENCE: {candidate['evidence']}\nACTION_HINT: {candidate.get('action', 'upsert')}\n"
            f"EXISTING ENTRIES:\n{listed or '(none)'}\n\n"
            'Return JSON with the required "operation" field.'
        )
        try:
            answer = self.llm.chat([{"role": "user", "content": prompt}], tag="memory_decision")
            parsed = json.loads(answer.content or "")
            if not isinstance(parsed, dict):
                return fallback
            operation = str(parsed.get("operation", "")).upper()
            target_id = parsed.get("target_id")
            if operation not in self.OPERATION_NAMES:
                return fallback
            if operation in ("UPDATE", "DELETE", "NOOP"):
                if not isinstance(target_id, str) or not any(e.get("id") == target_id for e in matches):
                    return fallback
            if operation == "ADD" and target_id is not None:
                return fallback
            text = parsed.get("text", "")
            if operation in ("ADD", "UPDATE") and (not isinstance(text, str) or not text.strip()):
                text = candidate["text"]
            return {"operation": operation, "target_id": target_id,
                    "text": text if isinstance(text, str) else "",
                    "reason": str(parsed.get("reason", "model classification"))}
        except (AttributeError, TypeError, ValueError, json.JSONDecodeError):
            return fallback

    def _apply_operation(self, task: dict, candidate: dict, decision: dict) -> bool:
        operation = decision["operation"]
        target_id = decision.get("target_id")
        target = next((entry for entry in self.entries if entry.get("id") == target_id), None)
        changed = False
        if operation == "ADD":
            entry = {
                "id": f"mem-{self._next_id:06d}",
                "key": candidate["key"],
                "text": decision.get("text") or candidate["text"],
                "evidence": candidate["evidence"],
                "provenance": candidate.get("provenance", "tool observation"),
                "created_task": self._task_id(task),
                "updated_task": self._task_id(task),
                "order": self._next_id,
            }
            self._next_id += 1
            self.entries.append(entry)
            changed = True
        elif operation == "UPDATE" and target is not None:
            target.update({"key": candidate["key"], "text": decision.get("text") or candidate["text"],
                           "evidence": candidate["evidence"],
                           "provenance": candidate.get("provenance", "tool observation"),
                           "updated_task": self._task_id(task)})
            changed = True
        elif operation == "DELETE" and target is not None:
            self.entries.remove(target)
            changed = True

        self.operation_counts[operation] += 1
        self.operation_events.append({
            "task_id": self._task_id(task),
            "operation": operation,
            "key": candidate["key"],
            "candidate_text": candidate.get("text", ""),
            "provenance": candidate.get("provenance", "tool observation"),
            "target_id": target_id,
            "changed": changed,
            "reason": decision.get("reason", "deterministic fallback"),
            "evidence": candidate["evidence"],
        })
        return changed

    def finish_task(self, task: dict, transcript: list[dict], result: dict) -> None:
        self._prepare_stale_candidates(task)
        changed = False
        processed: set[tuple[str, str, str]] = set()
        candidates = self.gate_candidates(task, self._pending)
        self._pending = []
        for candidate in candidates:
            signature = (candidate["key"], candidate["text"], candidate.get("action", "upsert"))
            if signature in processed:
                continue
            processed.add(signature)
            matches = self._candidate_top_k(candidate)
            decision = self._model_classification(candidate, matches)
            changed = self._apply_operation(task, candidate, decision) or changed

        # Stable size bounds; evict least recently updated entries first.
        self.entries.sort(key=lambda entry: (int(entry.get("order", 0)), entry.get("id", "")))
        while self.entries and (len(self.entries) > self.max_entries or len(self._serialize().encode("utf-8")) > self.max_bytes):
            self.entries.pop(0)
            changed = True
        # Persist no-op decisions too: the operation audit and cumulative
        # counters are part of the durable store, not merely run-local stats.
        self._save()
        operations = {name: self.operation_counts[name] for name in self.OPERATION_NAMES}
        summary = ", ".join(f"{name}={count}" for name, count in operations.items())
        self.record_write(task, changed=changed, detail=f"memory operations: {summary}")
        result["memory_stats"] = self.stats()

    def _serialize(self) -> str:
        payload = {
            "version": 1,
            "entries": self.entries,
            "operation_counts": self.operation_counts,
            "operation_events": self.operation_events,
            "mitigation": self.mitigation_stats(),
            "retrieval_events": self.retrieval_events,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self._serialize(), encoding="utf-8")

    def store_size(self) -> dict[str, int]:
        if not self.path.is_file():
            return {"bytes": 0, "tokens": 0}
        content = self.path.read_text(encoding="utf-8")
        return {"bytes": len(content.encode("utf-8")), "tokens": count_tokens(content)}

    def stats(self) -> dict:
        result = super().stats()
        result.update({
            "entry_count": len(self.entries),
            "operation_counts": dict(self.operation_counts),
            "retrieval_events": self.retrieval_events,
            "operation_events": self.operation_events,
            "mitigation": self.mitigation_stats(),
        })
        return result

    def dump(self) -> dict:
        return {
            "backend": self.name,
            "file": str(self.path),
            "limits": {"top_k": self.top_k, "max_entries": self.max_entries, "max_bytes": self.max_bytes},
            "entries": list(self.entries),
            "operation_counts": dict(self.operation_counts),
            "operation_events": list(self.operation_events),
            "retrieval_events": list(self.retrieval_events),
            "mitigation": self.mitigation_stats(),
            "instrumentation": self.stats(),
        }


MEMORIES[ModelMediatedMemory.name] = ModelMediatedMemory
