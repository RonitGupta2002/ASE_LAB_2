# Task 1 – Short-term memory

Four context policies on the `explore` suite (7 questions, simulated 8,000-token window), 3 runs each.
All commands are run from the `lab2/` folder of the provided material. Model: the runner's default (no `--model` given; the model name is recorded per call in the `model` field of
`llm.jsonl`). Every evaluation used `--cache-mode off`.

## Files

| File | What it is |
|---|---|
| `policies.py` | P1 `sliding_window`, P2 `obs_shaping`, P3 `compaction`, P3b `compaction_notes` (P0 `full_replay` is the provided baseline) |
| `budget_breakdown.py` | context budget per call, from `llm.jsonl` |
| `aggregate_results.py` | pass@1, pass@3, tokens, peak context, steps, wall-clock per policy, from the results files |
| `compaction_loss.py` | what a compaction dropped, and whether the agent called it again |
| `results/` | results files of the four evaluations, `task1_summary.csv/json`, budget breakdown CSVs |
| `logs/eval/` | the 15 evaluation runs (5 policies x 3) (`llm.jsonl`, `result.json`, `notes.md` per question) without the workspace copies |
| `ANALYSIS.md` | written analysis: compaction loss, policy comparison, trade-off, limits (source for the video) |
| `logs/dev_runs/` | single development runs. **Smoke tests, not measurements; no number below uses them.** |
| `logs/eval_p*_*.txt` | the printed output of each evaluation |

## The policies (interface: `mini_agent/policies.py`)

- **P0 `full_replay`** (provided): sends the whole transcript.
- **P1 `sliding_window`**: system prompt, task, and the newest steps that fit `window_tokens=4500` (at most
  `keep_last=6`; the newest step is always kept). Cuts along step boundaries. A note says how many steps were
  dropped and lists the tool calls made in them (not their results).
- **P2 `obs_shaping`**: keeps every step, shrinks the tool results: no JSON wrapper, `list_files` grouped by
  directory, compact `read_file` lines, a re-read of lines already shown is replaced by a pointer, cap of 2,000
  characters per observation. Defaults used in the evaluation.
- **P3 `compaction`**: at `threshold=6000` message tokens the model writes a summary (STATE / NEXT STEPS /
  LEARNINGS) of everything except the newest step; the old steps are dropped for good (in place). An instruction
  tells the agent about its notes file; at each compaction the policy re-reads the file and puts its content into
  the summary message. If the agent has not written to it, the policy seeds the file with the summary and
  refreshes it at the next compaction; the agent's own notes are never overwritten. A failed or incomplete summary
  gets a fallback list of tool calls, and every compaction is logged to `llm.jsonl` as `"type": "compaction"`.

- **P3b `compaction_notes`**: P3 plus a checkpoint that makes the *agent* write its notes. When the messages reach
  `nudge_at=4000` tokens (below the compaction threshold) and the history holds no `notes_write` call since the last
  compaction, a reminder is appended as the last message of the request (not stored in the history): call
  `notes_write` once with the complete notes. At most 2 reminders per compaction cycle; if the agent still does not write,
  the policy falls back to seeding the file as in P3. Added after the P0–P3 evaluation because in P3 the agent never
  wrote to its notes file; evaluated once (3 runs) and not tuned.

Options of P1–P3b were left at their defaults in the evaluation (no `--policy-options`).

## Reproduce every number

0. Debugging check (fake model, free, not a measurement). `full_replay` should fail, the others solve all 7:

```
for p in full_replay sliding_window obs_shaping compaction; do echo "== $p"; uv run python -m mini_agent.runner explore --model fake --policy $p --extra-modules task1_short_term/policies.py 2>&1 | grep -E "success_rate|Traceback|rror"; done
```

1. The four evaluations (3 runs each, all 7 questions, real model, cache off):

```
uv run python -m mini_agent.runner explore --policy full_replay --runs 3 --cache-mode off
uv run python -m mini_agent.runner explore --policy sliding_window --runs 3 --cache-mode off --extra-modules task1_short_term/policies.py
uv run python -m mini_agent.runner explore --policy obs_shaping --runs 3 --cache-mode off --extra-modules task1_short_term/policies.py
uv run python -m mini_agent.runner explore --policy compaction --runs 3 --cache-mode off --extra-modules task1_short_term/policies.py
uv run python -m mini_agent.runner explore --policy compaction_notes --runs 3 --cache-mode off --extra-modules task1_short_term/policies.py
```

The runs of this submission are `logs/eval/explore_<policy>_none_react_<time>_run{1,2,3}`; their results files are
in `results/`. Runs are not deterministic: a re-run will give different numbers.

2. Results table (policy table, per-question table, stop reasons; warns if a file is not a valid measurement):

```
python3 task1_short_term/aggregate_results.py task1_short_term/results/explore_full_replay_none_react_20261123_224201.json task1_short_term/results/explore_sliding_window_none_react_20261123_225757.json task1_short_term/results/explore_obs_shaping_none_react_20261123_230831.json task1_short_term/results/explore_compaction_none_react_20261123_231913.json task1_short_term/results/explore_compaction_notes_none_react_20261124_214413.json --out task1_short_term/results/task1_summary
```

3. Context budget breakdown (start and end of a trajectory; each row is one call):

```
python3 task1_short_term/budget_breakdown.py runs/explore_full_replay_none_react_20261123_122542_run1/explore_unused_stages/llm.jsonl --first-last
python3 task1_short_term/budget_breakdown.py runs/explore_compaction_none_react_20261123_231913_run1/explore_wrong_docstrings/llm.jsonl --csv task1_short_term/results/breakdown_compaction_wrong_docstrings_run1.csv
```

The first is the first baseline run (`logs/explore_full_replay_none_react_20261123_122542_run1`, a single run made
before the evaluation); it shows the call that did not fit (the `refused` row). The second is a trajectory of the
evaluated P3 with compactions. Summary calls of P3 are hidden by default
(`--include-compaction` shows them).

4. Compaction loss (overview of all events, then one event in detail):

```
python3 task1_short_term/compaction_loss.py runs/explore_compaction_none_react_20261123_231913_run1/explore_wrong_docstrings/llm.jsonl
python3 task1_short_term/compaction_loss.py runs/explore_compaction_none_react_20261123_231913_run1/explore_wrong_docstrings/llm.jsonl --event 3
```

(Replace `runs/` by `task1_short_term/logs/eval/` to use the submitted copies.)

## Results (3 runs per policy, 7 questions, 21 trajectories each)

| policy | pass@1 | pass@3 | context_limit stops | tokens per trajectory (prompt + completion) | tokens per success | steps | wall-clock s | largest request |
|---|---|---|---|---|---|---|---|---|
| P0 full_replay | 0.762 | 0.857 | 4 | 14.8k | 19.5k | 5.0 | 12.1 | 11,266 |
| P1 sliding_window | 0.810 | 0.857 | 0 | 30.4k | 37.6k | 8.7 | 25.7 | 5,939 |
| P2 obs_shaping | 0.667 | 0.714 | 6 | 27.9k | 41.8k | 8.9 | 25.7 | 10,297 |
| P3 compaction (policy-written notes) | 0.857 | 0.857 | 0 | 30.0k | 35.0k | 7.2 | 28.0 | 6,855 |
| P3b compaction_notes (agent-written notes) | 0.762 | 0.857 | 0 | 39.4k | 51.7k | 8.8 | 31.6 | 6,837 |

Per-question successes and tokens: `results/task1_summary.json` (also printed by `aggregate_results.py`).

## Definitions and caveats (read before quoting a number)

- **pass@1** is the share of all 21 trajectories that succeeded. **pass@3** is the share of questions solved in at
  least one of the 3 runs.
- **Tokens** are those billed by the gateway (`usage`), including P3's summary calls. **Context sizes** (peak,
  window) are the local tiktoken estimates the 8,000 limit uses. The two differ (about 1,060 local vs. 640 billed
  for the first call).
- **Largest request**: for a trajectory that ended with `context_limit` this is the request that did *not* fit,
  so it can exceed 8,000. `peak_ctx_max_fit` in the summary excludes those trajectories.
- **Noise.** With 3 runs per question, differences of one or two trajectories are not supported (e.g. P3 18/21 vs.
  P0 16/21). Even the clearest contrast, `wrong_docstrings` (P3 3/3, P0 1/3, P2 0/3), has a two-sided Fisher exact
  p of 0.4 (P3 vs. P0) and 0.1 (P3 vs. P2).
- **Tuning.** P1's token window and P3's threshold (4,500 → 6,000) and the notes handling were chosen during
  development on `explore_unused_stages` and `explore_wrong_docstrings`, which are also evaluation questions.
  P2 was not tuned after its evaluation.
- **P3 summary calls** read the whole dropped transcript, up to about 10,500 tokens, so the summary call itself
  can be larger than the 8,000-token window that applies to the agent's own calls. Under a real window it would
  need chunking.
- **`explore_unused_stages` is unsolved by every policy.** In all 6 trajectories that submitted an answer, the
  agent missed `offset_weight`, `round_to_value` (and in 5 of 6 also `tag_amount`): files named
  `tests/unit/test_<stage>.py` exist for them but do not test them. The failure is a reasoning shortcut (judging by
  file name), not a context problem.
- **Scratchpad.** In P3 the agent made 0 `notes_write` calls in all 21 trajectories; the file survives compaction because the
  policy seeds it and re-reads it. In P3b the agent wrote its own notes: 28 reminders were sent and the agent made 25
  `notes_write` calls; 24 of the 26 compaction events held agent-written notes. P3b was run once and not tuned. Its cost is
  higher (+31 % tokens per trajectory, +48 % per success, 211 vs. 177 model calls), its success lower by two trajectories
  (16 vs. 18 of 21, within noise; one of the missing successes is a `deprecated_api` run in which the policy never intervened).
  The 25 calls that wrote notes cost 145k tokens, 21 % of the agent-call tokens. Whether the agent's notes helped any run was not
  measured. Agent notes are re-read into the summary message up to 1,500 characters (`notes_chars`); the file itself is not cut.
  In the P3b evaluation 17 of the 24 agent-written notes were 1,500 characters or longer (longest 2,610), so the summary
  message showed only their first 1,500 characters. The summarizer received them in full and the agent can call
  `notes_read`. The limit was fixed before the evaluation and not changed afterwards.
- **Fake model** runs are only used for debugging and are not measurements.