# Prompt for OpenCode – Lab 2, Task 4 (agent types)

Paste everything below the line into OpenCode. Start a NEW OpenCode session for each phase and begin it with:
"Continue Task 4. Read task4_agent_types/opencode_prompt.md and task4_agent_types/SESSION_NOTES.md, then do the next phase."

---

You are helping me with Task 4 (optional, bonus) of Lab 2 "Agentic Software Engineering". Work in the repository root.
Be cost-efficient: read only the files named here, keep tool output short, never paste big files or logs into the
chat, and do not explore the repo on your own.

## Goal
Build two control loops for the provided mini agent, plus an act-only ablation, and compare them on the `bench` suite
(10 bug-fixing tasks with hidden tests). Lab sheet requirements:
- **A – ReAct with an explicit thought.** `gpt-6-luna` hides its reasoning and writes no text next to tool calls, so
  the provided loop `react` is really act-only. Make the thought visible: a required `thought` argument on every tool call.
- **B – Reflexion.** After a failed attempt the agent writes a verbal self-critique that is kept for the next attempt.
  The evaluator must be GROUNDED: a test result decides, never the model's opinion. Only use what an agent may see: the
  project's own tests, or a reproduction script the agent wrote itself. The hidden tests are off limits.
- **Ablation – act-only:** A with the visible thought removed, on at least 5 bench tasks.
- **Same budget for every configuration:** same step and token budget per task. A loop with several attempts SPLITS the
  budget (30 steps, 3 attempts → 10 steps each); it does not get it once per attempt.
- At least 2 runs per configuration, with BOTH models: `openai.gpt-6-luna` (the default model) and the weak model `openai.gpt-4o-mini`. The lab sheet: with luna all loops solve almost every bench task, so run the comparison (also) with gpt-4o-mini, where the loops have failures to differ on.
- Measure: success rate, tokens, steps, wall-clock, cost per successful task; for B: how many tasks were solved only
  on attempt 2 or 3, and whether that was self-correction or just attempt 1 running out of steps.

## Hard rules
- Do NOT edit anything in `mini_agent/`, `common/` or `environment/`. All code goes into `task4_agent_types/`.
- No agent frameworks (LangChain, LlamaIndex, agent SDKs). Plain Python plus what is in the repo.
- The loop must NEVER read `task["bug"]`, `environment/suites/bench/hidden/` or `tasks.json`. Reading `task["feedback"]`
  is allowed (the agent is told the feedback type in its prompt anyway).
- Never print, read aloud or commit `.env` or any API key. Do not run `git commit`; I commit myself.
- Do not change `task1_short_term/` (a teammate's work) or this prompt file.
- Ask before any command that takes longer than ~2 minutes or costs money (anything without `--model fake`).

## Read these files first, and nothing else unless needed
1. `mini_agent/README.md` (sections "The seams" → Loop, "Budgets")
2. `mini_agent/agent.py` (the whole file, ~180 lines: `Agent.run`, `prepare_step`, `LOOPS`)
3. `mini_agent/tools.py` lines 57–130 (`TOOL_SPECS`, `Tools.schemas`, `Tools.execute`)
4. `mini_agent/checks.py` lines 33–52 (`snapshot_workspace`, `restore_workspace`) and 129–147 (`check_bench`, `bench_prompt`)
5. `mini_agent/runner.py` lines 98–127 (`run_task`) and the `write_results` function
6. `common/llm_client.py` lines 168–180 (`LLMClient.chat` signature)

Facts you can rely on (already verified):
- `Agent.run(task)` resets `self.messages`, calls `self.tools.schemas()` once, then `self.tools.execute(name, arguments)`
  per tool call, and returns a `RunResult`. `self.tools.submitted` is reset at the start of every `run`.
- `self.llm.usage` is CUMULATIVE over all calls of the task (all attempts and any extra calls such as a critique), and
  `run` compares it with `self.max_prompt_tokens`. So the token budget is shared across attempts automatically.
- `RunResult.steps`, `wall_clock_s`, `tool_calls`, `tool_errors` and `peak_context_tokens` are only for ONE `run` call. A
  multi-attempt loop must sum steps/tool_calls/tool_errors/wall-clock and take the max of the peak itself.
- `RunResult.as_dict()` returns `__dict__`, so an extra attribute such as `result.loop_stats = {...}` ends up in
  `result.json` and the results file.
- `Tools.execute` calls `handler(**args)`: an unknown `thought` argument would raise a TypeError, so it must be removed first.
- `self.llm.chat(messages, tools=None, tag="reflection")` makes a call without tools; it is logged in `llm.jsonl` and counted in `usage`.
- pytest in lumen only collects `tests/` (`pytest.ini: testpaths = tests`), so a script `repro_check.py` in the workspace
  root is not collected by the project tests or the grading check. The bench prompt says "Do not change tests".
- The fake model answers a no-tools prompt that contains the word `critique` with a canned self-critique, and restarts
  its scripted solution when a request has no history (a new attempt).

## Design (follow it; keep the code small and readable — I must be able to explain every line)
One module `task4_agent_types/loops.py`, registered at the end with `LOOPS["react_thought"] = ...` and
`LOOPS["reflexion"] = ...` (`from mini_agent.agent import LOOPS, Agent`).

**`ReActThought(Agent)`, name `react_thought`:**
- In `__init__`, after `super().__init__(...)`, wrap the tools of THIS instance by assigning instance attributes
  `self.tools.schemas` and `self.tools.execute` (keep the originals in local variables). Do NOT use a proxy object: `run`
  sets `self.tools.submitted = None` and `_submit` sets `submitted` on the real `Tools` object, so a proxy breaks `submit`.
- Wrapped `schemas()`: a deep copy of the original schemas with a `thought` property added to every tool
  (`{"type": "string", "description": "Your reasoning for this call: what you know, what you expect to see."}`) and
  `"thought"` added to `required`.
- Wrapped `execute(name, arguments)`: parse the JSON, pop `thought`, count calls with and without a thought and the
  thought characters, then call the original `execute` with the remaining arguments as JSON. A malformed JSON string is
  passed through unchanged, so the original error message reaches the model.
- Add `result.loop_stats = {"thought_calls": ..., "missing_thought": ..., "thought_chars": ...}` in `run`.
- Leave the system prompt unchanged. Then the provided `react` loop is exactly A without the visible thought, and IS the
  act-only ablation: run it with `--loop react`. Write that argument down in the README. Say what the ablation removes
  (the visible thought argument, and its tokens in the replayed history) and what it cannot remove (the model's hidden reasoning).

**`Reflexion(ReActThought)`, name `reflexion`, options `attempts=3`, `critique_chars=4000` (from `**options`):**
- `run(task)`: `total = self.max_steps`, `per = total // attempts`, `snapshot = checks.snapshot_workspace(self.tools.root)`.
- For each attempt: restore the snapshot before every attempt after the first (`checks.restore_workspace`), set
  `self.max_steps = per`, and call `super().run(attempt_task)`, where `attempt_task` is a copy of `task` whose `prompt`
  gets the reflexion instructions plus all critiques so far appended. Restore `self.max_steps = total` at the end.
- Reflexion instructions appended to the prompt: "Before fixing, write `repro_check.py` in the repository root: it must
  exit with code 1 while the bug is present and 0 once it is fixed. Run it with `python repro_check.py`. Do not put it in tests/."
- Grounded evaluator after each attempt, run in `self.tools.root` with `subprocess` and `sys.executable`, timeout 300 s:
  1. the project tests: `[sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", "not slow"]`
  2. `[sys.executable, "repro_check.py"]` if the file exists.
  An attempt passes if the agent submitted AND the tests pass AND (the repro script exists and exits 0). If
  `task["feedback"] != "issue-only"` and there is no repro script, passing tests are enough. Stop at the first pass.
- After a failed attempt (if attempts remain): one `self.llm.chat(..., tools=None, tag="reflection")` call. Its prompt
  contains the word "critique", the evaluator output (last 1500 characters), the attempt's stop reason, and a COMPACT
  trajectory: per step only the tool name, the thought and the first 200 characters of the arguments — no observations
  (cost). Cut the whole prompt to `critique_chars` characters. Ask for: what went wrong, the likely cause, what to do
  differently, in at most 8 lines. Keep the critique text (cut to 1000 characters) for the next attempts.
- Return one `RunResult`: the last attempt's result with steps, tool_calls, tool_errors and wall-clock summed over all
  attempts (wall-clock from the start of the first attempt, including evaluator and critique time), peak = max, token
  fields from `self.llm.usage`, and `loop_stats` with `attempts_used`, `solved_on_attempt` (or `None`), and per attempt:
  `steps`, `stop_reason`, `submitted`, `tests_ok`, `repro_exists`, `repro_ok`, `passed`, `critique_chars`.
- The final workspace is what the last attempt left (the runner's hidden check grades it).

**`task4_agent_types/aggregate.py`:** reads results files (paths as arguments) plus the matching `llm.jsonl` files
(results file `results/<label>_<stamp>.json` ↔ run dirs `<logs root>/<label>_<stamp>_run<i>/<task_id>/llm.jsonl`;
`--logs` argument, default `runs/`). Cost = sum of `usage.cost_usd` over all logged calls, including `reflection` calls;
say in the README which calls are included. Prints and writes CSV/JSON per configuration: runs, success rate (pass@1),
pass@2 (share of tasks solved in at least one run), success per feedback type (failing-test / issue-only / misleading),
prompt and completion tokens, steps, wall-clock, total cost, cost per successful task; for `reflexion` also: successes
by attempt and, for each task solved only on attempt ≥2, whether attempt 1 stopped with `max_steps` (ran out of
budget) or submitted and failed the evaluator (self-correction). If `task3_economics/cost_report.py` exists, reuse its
cost function instead of writing a new one. Add a small `assert`-based self-check for the pass@k computation.

## Phases — at the END of every phase, update `task4_agent_types/SESSION_NOTES.md` and STOP and wait for me
SESSION_NOTES.md is the record of our session (same style as `task1_short_term/SESSION_NOTES.md`). Append, never
rewrite earlier entries. Each entry: date, phase, what was done, files changed, exact commands run and their one-line
results, decisions and why, problems found, what is next. Also log which AI tool and model did the work
(OpenCode, model `openai.gpt-4o-mini`) – I need it for the AI usage statement in the video.

**Phase 1 – code.** Read the files above, write `loops.py`, then test it with the fake model (free):
```
uv run python -m mini_agent.runner bench --loop react_thought --model fake --limit 2 --extra-modules task4_agent_types/loops.py
uv run python -m mini_agent.runner bench --loop reflexion --model fake --limit 2 --extra-modules task4_agent_types/loops.py
```
Then check one `result.json` of each run for `loop_stats` and the summed steps. Fake-model numbers are NOT measurements.

**Phase 2 – one real smoke test** (costs about 1 cent; ask me first):
```
uv run python -m mini_agent.runner bench --loop reflexion --model openai.gpt-4o-mini --tasks bench06_csv_delimiter --extra-modules task4_agent_types/loops.py
```
Look only at the printed summary line and `loop_stats`. Fix bugs, then write the measurement commands below into the
notes. Do NOT run them yourself: they take about an hour and I run them in my own terminal. Each in its own terminal
with its own run dir, so they can run in parallel:
```
uv run python -m mini_agent.runner bench --loop react_thought --model openai.gpt-4o-mini --runs 2 --cache-mode off --run-dir runs/t4_a --extra-modules task4_agent_types/loops.py
uv run python -m mini_agent.runner bench --loop react --model openai.gpt-4o-mini --runs 2 --cache-mode off --run-dir runs/t4_act
uv run python -m mini_agent.runner bench --loop reflexion --model openai.gpt-4o-mini --runs 2 --cache-mode off --run-dir runs/t4_b --extra-modules task4_agent_types/loops.py
uv run python -m mini_agent.runner bench --loop react_thought --model openai.gpt-6-luna --runs 2 --cache-mode off --run-dir runs/t4_a_luna --extra-modules task4_agent_types/loops.py
uv run python -m mini_agent.runner bench --loop react --model openai.gpt-6-luna --runs 2 --cache-mode off --run-dir runs/t4_act_luna
uv run python -m mini_agent.runner bench --loop reflexion --model openai.gpt-6-luna --runs 2 --cache-mode off --run-dir runs/t4_b_luna --extra-modules task4_agent_types/loops.py
```
(Run all six in WSL Ubuntu, not in Windows: on Windows every bench task is graded FAIL because the project test test_check_runner_is_executable needs the Unix executable bit. gpt-4o-mini part about $0.40–0.60, luna part about $0.10. Do not use `--loop-options` in PowerShell: it mangles JSON quotes; the defaults are what we measure.)

**Phase 3 – results** (after I tell you the runs are done):
1. Copy the three run dirs into `task4_agent_types/logs/` WITHOUT the `workspace*` folders, and the three results files
   into `task4_agent_types/results/`.
2. Run `aggregate.py` on them and save the output as `task4_agent_types/results/task4_summary.csv` and `.json`.
3. Write `task4_agent_types/README.md` in the style of `task1_short_term/README.md`: files table, the three
   configurations, exact commands to reproduce every number, results table (number of runs stated), definitions and
   caveats (2 runs per configuration → small differences are noise; say which differences are within noise), the
   Reflexion attempt analysis, and an analysis section with:
   - the two axes eager ↔ deliberate and commit ↔ self-correcting, with each configuration placed and justified;
   - which pattern for which kind of task, argued by feedback type (failing-test / issue-only / misleading) and error
     tolerance, not by the overall average;
   - the act-only ablation: what it shows; leave `TODO: compare with the claim from the Dec 8 lecture` for me;
   - limits of the measurement.
4. Add a short "Task 4 – Agent types (optional)" section at the end of the ROOT `README.md`: one paragraph on what
   was built, the measurement commands, and a link to `task4_agent_types/README.md`. Change nothing else in it.
5. Final SESSION_NOTES.md entry with a checklist against the lab sheet grading: two loops comparable (same tools, same
   budget) · act-only ablation · results table with runs and cost per successful task · analysis (axes + selection).

Never invent numbers: every number in the README must come from `aggregate.py` output on the submitted logs.
