# Task 4 – Agent types (optional)

Three agent loops on the `bench` suite (10 bug-fix tasks), each with `openai.gpt-6-luna` and `openai.gpt-4o-mini`, 2 runs per configuration:

| Loop | File | What it is |
|---|---|---|
| `react_thought` (A) | `loops.py` | ReAct with an explicit thought: every tool schema gets a required `thought` argument, which is removed (and counted) before the tool runs |
| `react` (ablation) | provided | the same loop without the thought argument: act-only |
| `reflexion` (B) | `loops.py` | up to 3 attempts on top of `react_thought`; after each failed attempt a grounded evaluator runs, the model writes a short critique, the workspace is reset and the next attempt gets the critiques as lessons |

**Same tools, same budget.** All loops use the provided tools and the 30-step budget. Reflexion splits it: 3 attempts of 10 steps; its token usage, the evaluator and the critique calls count against the same run. The Reflexion prompt additionally asks the agent to write `repro_check.py` (exit 1 while the bug is present, 0 once fixed), so B differs from A in the loop *and* in that hint.

**Grounded evaluator (B).** Passes when the agent submitted, the project tests pass (`pytest -m "not slow"`) and the agent's `repro_check.py` exits 0. For issue-only tasks a repro script is required. It never reads the hidden tests, `task["bug"]` or `tasks.json`.

## Models compared

Following the lab sheet, every configuration (`react_thought`, `react` as the act-only ablation, `reflexion`) is run on the `bench` suite with both models, at least 2 runs each:

- `openai.gpt-6-luna`, the default model. The sheet expects all loops to solve almost every bench task with it, so the loops differ mainly in cost and steps.
- `openai.gpt-4o-mini`, the weak model: the sheet says to run the comparison (also) with it. It fails about half of the bench, so the loops have failures to differ on.

The bench runs are made in WSL Ubuntu: on native Windows the project test `test_check_runner_is_executable` fails on every task (no Unix executable bit), so every task would be graded FAIL.

## Results

Measured on 2026-12-08, `--cache-mode off`, 2 runs × 10 tasks = 20 rows per configuration. Three configurations of one model ran in parallel, so wall-clock includes some gateway contention. Cost includes all calls of a row (for Reflexion also the critique calls), at the gateway prices. Source: `results/task4_summary.csv` (made by `aggregate.py`), raw results in `results/bench_*.json`, logs in `logs/`.

| Loop | Model | Success (pass@1) | pass@2 | Prompt tok. | Compl. tok. | Steps | Wall-clock | Total cost | Cost / success |
|---|---|---|---|---|---|---|---|---|---|
| act-only (`react`) | gpt-4o-mini | 55 % | 60 % | 39.9k | 622 | 11.8 | 62 s | $0.076 | $0.0069 |
| A `react_thought` | gpt-4o-mini | 50 % | 70 % | 52.6k | 981 | 10.3 | 70 s | $0.101 | $0.0101 |
| B `reflexion` | gpt-4o-mini | 40 % | 50 % | 78.8k | 2535 | 27.8 | 155 s | $0.170 | $0.0213 |
| act-only (`react`) | gpt-6-luna | 100 % | 100 % | 30.9k | 903 | 7.3 | 35 s | $0.030 | $0.0015 |
| A `react_thought` | gpt-6-luna | 100 % | 100 % | 30.8k | 1150 | 7.3 | 27 s | $0.032 | $0.0016 |
| B `reflexion` | gpt-6-luna | 95 % | 100 % | 82.2k | 3332 | 19.3 | 72 s | $0.079 | $0.0041 |

Token and step columns are means per row. pass@2 = the task was solved in at least one of the 2 runs.

**Success rate by feedback type** (failing-test: 2 tasks, issue-only: 6, misleading: 2; × 2 runs):

| Loop | Model | failing-test | issue-only | misleading |
|---|---|---|---|---|
| act-only | gpt-4o-mini | 100 % | 42 % | 50 % |
| A | gpt-4o-mini | 75 % | 33 % | 75 % |
| B | gpt-4o-mini | 50 % | 42 % | 25 % |
| act-only | gpt-6-luna | 100 % | 100 % | 100 % |
| A | gpt-6-luna | 100 % | 100 % | 100 % |
| B | gpt-6-luna | 100 % | 92 % | 100 % |

**Solved runs per task** (out of 2):

| Task | Feedback | mini act | mini A | mini B | luna act | luna A | luna B |
|---|---|---|---|---|---|---|---|
| bench01_to_str_none | failing-test | 2 | 2 | 2 | 2 | 2 | 2 |
| bench02_validation_index | failing-test | 2 | 1 | 0 | 2 | 2 | 2 |
| bench03_negative_amounts | issue-only | 0 | 0 | 0 | 2 | 2 | 2 |
| bench04_thousands_sep | issue-only | 0 | 0 | 0 | 2 | 2 | 2 |
| bench05_shared_errors | issue-only | 0 | 0 | 0 | 2 | 2 | 2 |
| bench06_csv_delimiter | issue-only | 2 | 2 | 2 | 2 | 2 | 2 |
| bench07_parse_loose | issue-only | 2 | 1 | 2 | 2 | 2 | 2 |
| bench08_default_stages | issue-only | 1 | 1 | 1 | 2 | 2 | 1 |
| bench09_project_root | misleading | 2 | 2 | 1 | 2 | 2 | 2 |
| bench10_deprecated_decorator | misleading | 0 | 1 | 0 | 2 | 2 | 2 |

**Thought argument (A).** gpt-4o-mini wrote a thought on 210 of 212 tool calls (2 missing, about 120 characters each); luna on all 246 (about 95 characters each).

**Reflexion attempts (B).** Rows by the attempt on which the agent's own evaluator passed:

| Model | Attempt 1 | Attempt 2 | Attempt 3 | Never | Hidden-check successes |
|---|---|---|---|---|---|
| gpt-4o-mini | 1 | 2 | 3 | 14 | 8 |
| gpt-6-luna | 10 | 1 | 1 | 8 | 19 |

Successes on attempt 2 or 3 (also passing the hidden check), split by why attempt 1 ended:

- gpt-4o-mini, 4 rows. **Self-correction: 3.** Attempt 1 submitted, the evaluator rejected it (the repro script still failed), and a later attempt passed (bench06 twice, bench07). Act-only solves the same tasks, so these corrections did not add a new solved task. **Out of budget: 1.** Attempt 1 hit its 10 steps (bench09).
- gpt-6-luna, 2 rows (bench09, bench10). **Out of budget: 2, self-correction: 0.**

**The evaluator disagrees with the hidden check in both directions:**

- **False negatives (luna 7 rows, gpt-4o-mini 3).** The fix was in place and the project tests passed, but the agent used up its 10 steps before calling `submit`. The evaluator requires a submit, so it rejected the attempt. The workspace was then reset, and the next attempt redid the work, which explains luna's 19.3 mean steps against 7.3 for act-only. The hidden check grades the final workspace, so these rows still count as successes.
- **False positive (gpt-4o-mini, bench05 run 2).** The agent's own repro script passed on attempt 3, but the hidden check failed: the script did not test the real bug.

## Analysis

**Eager ↔ deliberate.** Act-only is the eager end. A forces a stated reason before each action, and B adds whole extra attempts with reflection (the most deliberate).

- With luna, more deliberation bought nothing: all three loops reach 95–100 %. A and act-only cost the same (the thought adds about 250 completion tokens per row and no steps). B costs 2.7× as much per success.
- With gpt-4o-mini, A cost 32 % more prompt tokens than act-only (the thoughts stay in the history) and was not better at pass@1 (50 % vs 55 %). It was better at pass@2 (70 % vs 60 %), solving bench10 once, which act-only never did. With 20 rows per cell, ±10 percentage points is two rows, so this is within noise.

**Commit ↔ self-correcting.** Act-only and A commit to their first attempt; B self-corrects.

- With the same 30-step total, B was the worst loop for both models. gpt-4o-mini already needs 11.8 steps on average in act-only, so 10 steps per attempt is too little for it to finish a fix.
- Most of B's later-attempt successes were continuation after the budget ran out, not correction from feedback. Luna had 0 real self-corrections.
- Every reset after a false negative threw away a correct fix.
- Self-correction only pays off when (1) one attempt's budget is enough to finish a fix and (2) the evaluator's signal is more reliable than the agent's own judgment. Here neither held: luna's evaluator passed 12 of the 19 rows that the hidden check counts as solved.

**Which pattern for which feedback type:**

- *Failing test.* The task already brings a grounded signal (the failing test), so commit/act-only is enough: gpt-4o-mini 100 %, luna 100 %. Reflexion only lost budget here (gpt-4o-mini 50 %, bench02 0/2).
- *Issue-only.* No test, so the agent must write its own check. This is where B's repro script is meant to help. It did not help gpt-4o-mini, which fails bench03/04/05 in every loop: it cannot locate those bugs, and its repro scripts were sometimes wrong (the bench05 false positive). Luna needs no help. For a model in between, B with a larger per-attempt budget is the fitting pattern, but our data does not show a gain.
- *Misleading.* The issue points to the wrong place, so deliberating about evidence before acting should help. A did best with gpt-4o-mini (75 % vs 50 % act-only, 25 % B), but that is 4 rows per cell, a difference of one task-run, so it is a hint, not a result.

**Ablation (A vs act-only) and the lecture claim.** TODO: state the claim from the 8 Dec lecture here. Measured:

- The explicit thought did not raise the success rate with either model (luna 100 % vs 100 %, gpt-4o-mini 50 % vs 55 %).
- With gpt-4o-mini it costs about 45 % more per solved task. With luna it costs about the same.
- Whatever reasoning the thought adds, luna already does without it (it is a reasoning model). gpt-4o-mini's thoughts are short (about 120 characters) and do not make it find the bugs it misses anyway.

**Weak vs strong model.** The model mattered far more than the loop: the best gpt-4o-mini loop (55 %) is 45 points below the worst luna loop (95 %). Luna is also 4–6× cheaper per solved task, because it needs fewer steps and has a lower token price.

**Caveats.**

- 2 runs × 10 tasks per configuration; only the differences between models are clearly beyond noise.
- B also differs from A by the repro-script hint.
- B's evaluator requires `submit`. Accepting a passing workspace without submit would remove the false negatives. We did not rerun that variant.
- Wall-clock was measured with 3 runs in parallel.

## Reproduce

In Linux or WSL (see above), from the repository root:

```bash
EXTRA="--extra-modules task4_agent_types/loops.py"
for m in openai.gpt-4o-mini openai.gpt-6-luna; do
  uv run python -m mini_agent.runner bench --loop react_thought --model $m --runs 2 --cache-mode off --run-dir runs/t4_a_$m $EXTRA
  uv run python -m mini_agent.runner bench --loop react         --model $m --runs 2 --cache-mode off --run-dir runs/t4_act_$m
  uv run python -m mini_agent.runner bench --loop reflexion     --model $m --runs 2 --cache-mode off --run-dir runs/t4_b_$m $EXTRA
done
# Logs go under each --run-dir; collect the <results-stem>_run<i> folders into one root for --logs.
uv run python task4_agent_types/aggregate.py results/bench_full_replay_none_{react,react_thought,reflexion}_*.json --logs <logs-root> --out task4_agent_types/results/task4_summary
```

The full measurement cost about $0.49 (gpt-4o-mini $0.35, luna $0.14) and took 77 minutes.

## AI usage: OpenCode with a weak model as the coding assistant

The code in this folder was written with OpenCode (v1.19.6). Its model was `openai.gpt-4o-mini` through the UPB AI Gateway. This section records how that went (2026-12-06), for the AI usage statement in the video.

**What the lab sheet says.** The sheet does not say which model a coding assistant must use, and it does not say that Task 4 can't be done with a weak one. Its model rules only cover the agent being measured: the comparison runs on the
`bench` suite use `openai.gpt-6-luna` and also `openai.gpt-4o-mini`, because with luna every loop solves almost every task. Any AI assistant may be used, as long as we can explain every part and name the tools in the video. 

**What happened:**

| Attempt | Prompt | Result |
|---|---|---|
| First session (interactive, one large prompt) | the whole task at once | Failed. It rewrote `mini_agent/tools.py` (292 lines deleted), added five files to `mini_agent/` and created a second virtual environment. That broke the lab rules (no edits to `mini_agent/`), and all of it was undone with git. Root cause: it ran scripts with `python` instead of `uv run python`, hit an import error, and "fixed" that by changing the provided code. |
| Step 1 (`react_thought`, non-interactive, `opencode run --auto`) | one small, exactly specified step | Worked in about a minute. The code matches the specification and the fake-model test ran (`stop=submitted`). |
| Step 2 (`reflexion` attempts and evaluator), gpt-4o-mini | one step, specified almost line by line | Failed after about 20 minutes. It deleted the working step-1 class, based `Reflexion` on the wrong parent class, left bugs in the evaluator and finally asked to change `mini_agent/`. The file was reset to the step-1 version. |
| Step 2 again, same prompt, `gpt-6-luna` | identical prompt | Worked in 83 s. Code correct on review; fake run shows 3 attempts of 5 steps each. |
| Steps 3 and 4 (critique, `aggregate.py`), `gpt-6-luna` | one step each | Worked in 94 s and 115 s. Code correct on review; two small gaps in `aggregate.py` found by review and fixed. |
| Documentation edits, gpt-4o-mini | small exact text edits | Needed 4 runs; 3 introduced errors, twice while reporting success. |

**Guardrails that worked.** `opencode.json` only allows edits in `task4_agent_types/` and only the commands `uv run`, `git status` and `git diff`. Everything else is denied, including other directories. The model still produced wrong code, but it could no longer break the provided code or the environment.

**Conclusion.** With the same prompts, the strong model completed what the weak one could not: `gpt-6-luna` wrote the Reflexion loop, the critique and the aggregation script in under two minutes per step, while `gpt-4o-mini` only managed a single-class change and failed the multi-part one. Luna is also cheaper per token on the gateway (0.125 vs 0.15 USD per 1M input tokens). This is our own observation from one session, not a statement of the lab sheet; in Task 4 itself, gpt-4o-mini is the model of the measured agent, not of the coding assistant.

**Claude Code.** We also used Claude Code (Claude Opus 5.5) for these tasks:

- planning and writing the OpenCode prompts
- reviewing OpenCode's code
- setting up WSL
- running the measured bench runs and collecting the logs
- running `aggregate.py`
- drafting the Results and Analysis sections above, which we checked against `results/task4_summary.csv` and the per-row results.
