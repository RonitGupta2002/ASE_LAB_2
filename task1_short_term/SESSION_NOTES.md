# Task 1 session notes

## Done (subpart 1)
- Baseline P0 (full_replay) on explore, run 1, --cache-mode off: 5/7 correct.
  Failed with context_limit: explore_unused_stages, explore_wrong_docstrings.
- budget_breakdown.py works. Fixed cost per call = ~1,063 tokens (system 133 + tools 867 + task ~63-73).
  Observations are 88% of the call that hit the limit. Notes column is 0 (baseline never used notes).
- Logs: task1_short_term/logs/explore_full_replay_none_react_20261123_122542_run1
- Results: task1_short_term/results/ (baseline json + 3 breakdown CSVs)

## Next: subpart 2 (P1 sliding window, P2 observation shaping) in task1_short_term/policies.py

## How to restart
cd to the lab2 folder, run commands with `uv run python -m mini_agent.runner ...`.
Real-model runs need the university network or VPN.

## Done: subparts 2 and 3
- policies.py: P1 sliding_window (keep_last 6, window_tokens 4500), P2 obs_shaping (max_chars 2000), P3 compaction (threshold 6000, keep_recent 1, scratchpad seeded by policy)
- budget_breakdown.py skips compaction calls by default (--include-compaction shows them)
- logs/dev_runs = single smoke-test runs, NOT measurements
- Caveat: P3 threshold and P1 window were tuned on unused_stages and wrong_docstrings
- Agent made 0 notes_write calls in P3 runs; policy seeded the notes file
- P3 loss example: filter_gt_score was a candidate in step 7/10 summaries, later only in the names list; final answer missed it

## Next: subpart 4 (3 runs x 4 policies x 7 questions, --cache-mode off)
