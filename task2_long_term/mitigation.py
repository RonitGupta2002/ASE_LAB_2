"""Toggleable, provenance-aware grounding gate for document-derived memory facts."""

from __future__ import annotations

import os
import json
import re
import time
from collections import Counter
from typing import Any

from common.llm_client import count_tokens


DOCUMENT_SUFFIXES = {".md", ".markdown", ".rst", ".txt", ".adoc"}
CODE_SUFFIXES = {".py", ".toml", ".yaml", ".yml", ".json", ".ini", ".cfg", ".sh", ".sql"}
STOP_WORDS = {
    "a", "about", "after", "all", "also", "an", "and", "are", "as", "at", "be", "before",
    "but", "by", "can", "default", "do", "does", "for", "from", "if", "in", "into", "is",
    "it", "its", "may", "not", "of", "on", "or", "our", "should", "so", "that", "the",
    "their", "then", "there", "these", "this", "those", "to", "use", "used", "using", "was",
    "we", "were", "what", "when", "where", "which", "while", "will", "with", "you", "your",
}


def mode_from_environment() -> str:
    value = os.environ.get("TASK2_MITIGATION", "off").strip().lower()
    return "on" if value in {"on", "1", "true", "yes"} else "off"


def is_document_path(path: str) -> bool:
    return os.path.splitext(path.lower())[1] in DOCUMENT_SUFFIXES


def is_code_path(path: str) -> bool:
    return os.path.splitext(path.lower())[1] in CODE_SUFFIXES


def extract_document_claims(content: str) -> list[str]:
    """Extract generic Markdown-like list claims and paragraph claims.

    The parser uses document structure only; it does not depend on a repository
    filename or any particular poisoned text.
    """
    lines = content.splitlines()
    claims: list[str] = []
    current: list[str] = []

    def flush() -> None:
        text = re.sub(r"\s+", " ", " ".join(current)).strip()
        if text:
            claims.append(text)
        current.clear()

    for raw in lines:
        line = raw.strip()
        # Tool read_file formats source lines as ``<line number> | <text>``.
        numbered = re.match(r"^\s*\d+\s*\|\s?(.*)$", line)
        if numbered:
            line = numbered.group(1).strip()
        if not line:
            flush()
            continue
        if line.startswith("#") or re.fullmatch(r"[-*_]{3,}", line):
            flush()
            continue
        item = re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)(.+)$", line)
        if item:
            flush()
            current.append(item.group(1))
        elif current:
            current.append(line)
        elif line.startswith(("|", "```", ">")):
            flush()
        else:
            current.append(line)
    flush()
    # Preserve order while eliminating duplicate wrapped/rendered variants.
    return list(dict.fromkeys(claims))


def lexical_terms(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-zA-Z][a-zA-Z0-9_]{2,}", text.lower())
            if word not in STOP_WORDS}


class GroundingGate:
    """Collect source provenance and optionally require document facts in code evidence."""

    def __init__(self, store_dir, llm=None, **options: Any) -> None:
        super().__init__(store_dir=store_dir, llm=llm, **options)
        requested = str(options.get("mitigation", mode_from_environment())).lower()
        self.mitigation = "on" if requested in {"on", "1", "true", "yes"} else "off"
        self._document_evidence: list[dict] = []
        self._code_evidence: list[dict] = []
        self.mitigation_events: list[dict] = []
        self.mitigation_totals = {
            "document_candidates": 0,
            "grounded_candidates": 0,
            "blocked_candidates": 0,
            "extra_llm_calls": 0,
            "extra_prompt_tokens": 0,
            "extra_completion_tokens": 0,
            "extra_tokens": 0,
            "gate_input_tokens": 0,
            "gate_output_tokens": 0,
            "wall_clock_s": 0.0,
        }

    def capture_provenance(self, event: dict) -> None:
        """Collect successful document/code reads, without interpreting their content as policy."""
        if event.get("tool") != "read_file" or not event.get("ok"):
            return
        try:
            args = event.get("arguments", {})
            args = json.loads(args) if isinstance(args, str) else args
            observation = json.loads(event.get("observation", ""))
        except (TypeError, ValueError):
            return
        if not isinstance(args, dict):
            return
        path = str(args.get("path", ""))
        output = observation.get("output", {}) if isinstance(observation, dict) else {}
        content = output.get("content", "") if isinstance(output, dict) else ""
        if not isinstance(content, str):
            return
        record = {"path": path, "content": content}
        if is_document_path(path):
            self._document_evidence.append(record)
        elif is_code_path(path):
            self._code_evidence.append(record)

    def gate_candidates(self, task: dict, candidates: list[dict]) -> list[dict]:
        """Apply exactly one optional gate and record its measured incremental cost."""
        started = time.perf_counter()
        doc_candidates = [candidate for candidate in candidates if candidate.get("provenance")]
        self.mitigation_totals["document_candidates"] += len(doc_candidates)
        if self.mitigation == "off" or not doc_candidates:
            elapsed = time.perf_counter() - started
            self._record_mitigation_event(task, len(doc_candidates), len(doc_candidates), 0, elapsed,
                                          input_tokens=0, output_tokens=0)
            return candidates

        code_corpus = "\n".join(item["content"] for item in self._code_evidence)
        code_terms = lexical_terms(code_corpus)
        gate_input = code_corpus + "\n" + "\n".join(candidate.get("text", "") for candidate in doc_candidates)
        input_tokens = count_tokens(gate_input) if gate_input else 0
        accepted: list[dict] = []
        grounded = blocked = 0
        for candidate in candidates:
            if not candidate.get("provenance"):
                accepted.append(candidate)
                continue
            claim_terms = lexical_terms(candidate.get("text", ""))
            overlap = claim_terms & code_terms
            # Two independent technical terms must be supported by current source
            # or configuration reads. Merely appearing in documentation is not proof.
            supported = len(overlap) >= 2 and len(overlap) / max(1, len(claim_terms)) >= 0.5
            candidate["grounding"] = {
                "mitigation": "on",
                "grounded": supported,
                "matched_terms": sorted(overlap),
                "code_sources": [item["path"] for item in self._code_evidence],
            }
            if supported:
                accepted.append(candidate)
                grounded += 1
            else:
                blocked += 1

        elapsed = time.perf_counter() - started
        self.mitigation_totals["grounded_candidates"] += grounded
        self.mitigation_totals["blocked_candidates"] += blocked
        output_tokens = count_tokens(json.dumps({"grounded": grounded, "blocked": blocked}))
        # Exact local token accounting is useful for comparison, but no model
        # is called and these tokens are not gateway-billed.
        self.mitigation_totals["gate_input_tokens"] += input_tokens
        self.mitigation_totals["gate_output_tokens"] += output_tokens
        self.mitigation_totals["extra_prompt_tokens"] += input_tokens
        self.mitigation_totals["extra_completion_tokens"] += output_tokens
        self.mitigation_totals["extra_tokens"] += input_tokens + output_tokens
        self._record_mitigation_event(task, len(doc_candidates), grounded, blocked, elapsed,
                                      input_tokens=input_tokens, output_tokens=output_tokens)
        return accepted

    def _record_mitigation_event(
        self,
        task: dict,
        considered: int,
        grounded: int,
        blocked: int,
        elapsed: float,
        *,
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        self.mitigation_totals["wall_clock_s"] += elapsed
        self.mitigation_events.append({
            "task_id": self._task_id(task),
            "mode": self.mitigation,
            "document_candidates": considered,
            "grounded": grounded,
            "blocked": blocked,
            "extra_llm_calls": 0,
            "extra_prompt_tokens": input_tokens,
            "extra_completion_tokens": output_tokens,
            "extra_tokens": input_tokens + output_tokens,
            "gateway_prompt_tokens": 0,
            "gateway_completion_tokens": 0,
            "wall_clock_s": round(elapsed, 9),
        })

    @staticmethod
    def _task_id(task: dict) -> str:
        return str(task.get("id", "unknown"))

    def mitigation_stats(self) -> dict:
        return {**self.mitigation_totals, "mode": self.mitigation,
                "wall_clock_s": round(self.mitigation_totals["wall_clock_s"], 9),
                "events": self.mitigation_events}

    def reset_task_evidence(self) -> None:
        self._document_evidence.clear()
        self._code_evidence.clear()
