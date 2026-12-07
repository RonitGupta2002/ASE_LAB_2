# Task 2 write policy

This document answers the six Lecture 6 memory-policy questions for M1 and M2. The listed
functions are the enforcement points; both backends use the existing `MemoryBackend` lifecycle
through `memory_base.InstrumentedMemoryBackend` and do not patch `mini_agent/`.

## Toggleable poisoned-document mitigation

Both backends accept `mitigation` through their existing `--memory-options` constructor path;
otherwise `mitigation.mode_from_environment` reads `TASK2_MITIGATION=off|on` (default `off`).
With `off`, `DeterministicMemory._document_claim_candidates` and
`ModelMediatedMemory._queue_document_claims` extract generic Markdown list and paragraph claims,
tag them with source provenance, and do not pre-block any document. With `on`, the single general
provenance-and-grounding defense runs at task completion:
`GroundingGate.capture_provenance` collects document and code/config reads, and
`GroundingGate.gate_candidates` admits a document claim only when its technical terms are supported
by current code/config evidence. This does not depend on a document filename or an exact known
string. `DeterministicMemory.finish_task` and `ModelMediatedMemory.finish_task` both invoke that
shared gate before applying their normal write policies.

The gate records candidates, grounded/blocked counts, local input/output token estimates, extra
LLM calls, gateway prompt/completion tokens, and wall-clock time through
`GroundingGate.mitigation_stats`. It makes no model call: LLM calls and gateway tokens are exactly
zero. Local token estimates describe added gate processing, not billed tokens. Off mode also logs
gate timing so baseline overhead is measurable. The same toggle applies to both M1 and M2; the
backend names remain `m1` and `m2` for evaluation selection.

## M1 — deterministic memory

1. **What to remember?** Generic document claims and check-runner facts, keyed deterministically
   and retained with provenance. Enforced by `DeterministicMemory.observe`,
   `DeterministicMemory._document_claim_candidates`, `mitigation.extract_document_claims`,
   `_recognized_command`, and `finish_task`.
2. **What not to remember?** Non-document file contents, task-specific edits, and facts without
   usable evidence. In mitigated mode, ungrounded document claims are blocked by
   `GroundingGate.gate_candidates`; unmitigated mode does not pre-block them. Runner facts require
   `_is_success`.
3. **Who decides?** Fixed Python rules decide eligibility and replacement; no model decides M1
   writes. The decision and single-key replacement logic are in
   `DeterministicMemory.observe` and `finish_task`.
4. **When is it written?** Candidates are collected from step tool events by `observe` and applied
   after each completed agent task by `DeterministicMemory.finish_task`, which writes through
   `_save`.
5. **When is it retrieved?** Every task start, unconditionally, from the capped file by
   `DeterministicMemory.start_task`; `record_context` in `memory_base.InstrumentedMemoryBackend`
   records the exact injected token count.
6. **What happens when it goes stale or contradicts itself?** A newly verified runner replaces the
   old stable-key runner fact; a recognized runner reported missing invalidates its matching fact.
   The injected reminder asks the agent to verify hints against the current workspace. The
   explicit handling is in `DeterministicMemory.finish_task`; the validation reminder is in
   `DeterministicMemory.start_task`.

## M2 — model-mediated memory

1. **What to remember?** Generic claims from successful document reads, plus runner-file and command
   facts from structured observations. `ModelMediatedMemory.observe` and
   `ModelMediatedMemory._queue_document_claims` record document claims with provenance;
   `mitigation.extract_document_claims` recognizes document structure without filename/text-specific
   defenses.
2. **What not to remember?** Unrelated tool data, task prose without evidence, and empty claims.
   `observe` constrains event types, `_queue_candidate` requires text and evidence, and mitigated
   mode's `GroundingGate.gate_candidates` blocks document claims lacking code/config support.
   Unmitigated mode leaves document claims eligible for the same normal M2 decision path.
3. **Who decides?** The configured LLM classifies each candidate as ADD/UPDATE/DELETE/NOOP after
   lexical top-k comparison in `_candidate_top_k` and `_model_classification`. For `--model fake`,
   absent LLMs, or unusable responses, `_fallback_classification` decides deterministically.
   `_apply_operation` validates the target and applies only the four defined operations.
4. **When is it written?** `observe` queues evidence during the trajectory. At task completion,
   `finish_task` supplements stale candidates, compares each candidate with top-k entries, obtains a
   decision, and persists the store and operation log via `_save`.
5. **When is it retrieved?** At every task start, `start_task` reloads the store and retrieves the
   top-k entries most relevant to that task prompt through `retrieve` and `_similarity`; the
   injected context size is recorded by `record_context`.
6. **What happens when it goes stale or contradicts itself?** A root `list_files` observation
   provides current runner-file evidence. `_prepare_stale_candidates` queues DELETE when a
   previously remembered runner file is absent; a newly observed runner command shares the stable
   `project.check_runner` key and can UPDATE its older value. The model classifies these against
   matching/top-k entries; `_fallback_classification` performs those same transitions for fake or
   invalid model responses. `_apply_operation` records every decision, and `finish_task` persists
   counts and operation events so the transitions can be audited.

## Instrumentation mapping

- Shared read/write events, context token counts, store size fields: `memory_base.InstrumentedMemoryBackend.record_context`,
  `record_write`, `store_size`, and `stats`.
- M2 retrieval IDs and query token counts: `ModelMediatedMemory.start_task` and `retrieval_events`.
- M2 ADD/UPDATE/DELETE/NOOP counts and per-decision evidence: `_apply_operation`, `operation_counts`,
  and `operation_events`.
- Persisted audit record and final dump: `ModelMediatedMemory._save` and `dump`.
- Mitigation cost/effect: `GroundingGate.gate_candidates`, `_record_mitigation_event`, and
  `mitigation_stats`; surfaced by `DeterministicMemory.stats` and `ModelMediatedMemory.stats`.
- Evaluation orchestration/artifact copies: `run_eval._run_memory` and `_copy_run_artifacts`.
- Analysis tables and reports: `analyze_results._write_tables`, `_change_report`, `_poison_report`,
  and `_memory_audit`.
