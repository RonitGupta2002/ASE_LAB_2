# Task 4 session notes

All code in this folder was written by OpenCode (v1.19.6) through the UPB AI Gateway, driven step by step with fixed prompts. Every step was checked by hand afterwards (code read, fake-model run, git status). Fake-model runs are checks, not measurements.

## 2026-12-06 - first interactive session (OpenCode, openai.gpt-4o-mini) - failed, undone
- One large prompt for the whole task. It ran scripts with python instead of uv run python, hit an import error, then rewrote mini_agent/tools.py (292 lines deleted), added five files to mini_agent/ and created a second venv.
- Everything was undone with git (tools.py restored, stray files and venv deleted). A fake run worked again afterwards.
- Found on the way: on native Windows every bench task is graded FAIL, because the project test test_check_runner_is_executable needs the Unix executable bit. Measured bench runs therefore have to run in WSL Ubuntu.

## Guardrails added to opencode.json
- Edits allowed only in task4_agent_types/, commands only uv run, git status and git diff, other directories denied. Steps were run with opencode run --auto.

## Step 1 - react_thought (OpenCode, openai.gpt-4o-mini) - OK, about 1 min
- ReActThought adds a required thought argument to every tool schema and strips it before the real tool runs (instance-level wrap of tools.schemas and tools.execute, no proxy). loop_stats counts thoughts.
- Fake run: bench01_to_str_none, stop=submitted, steps=5 (FAIL only because of the Windows test).

## Step 2 - reflexion attempts and grounded evaluator (OpenCode, openai.gpt-4o-mini) - failed, undone
- Same prompt as below. After about 20 min it had deleted the working ReActThought, based Reflexion on Agent, left evaluator bugs and asked to change mini_agent/. loops.py was reset to the step-1 version.

## Step 2 again (OpenCode, openai.gpt-6-luna) - OK, 83 s
- Reflexion(ReActThought): 3 attempts share the 30-step budget (10 each), workspace snapshot restored before each retry, grounded evaluator = project tests plus the agent-written repro_check.py (hidden tests never used). Steps, tool calls and wall-clock summed over attempts; per-attempt info in loop_stats.
- Fake run: steps=15 (3 attempts x 5), attempts_used=3, every attempt failed the evaluator because of the Windows test, as expected.

## Step 3 - reflexion critique (OpenCode, openai.gpt-6-luna) - OK, 94 s
- After a failed attempt one critique call (tag reflection, no tools) with thoughts and tool names only, no observations; the critique is added to the next attempt prompt.
- Fake run: 2 reflection calls logged, critique_chars 169 for attempts 1 and 2.

## Step 4 - aggregate.py (OpenCode, openai.gpt-6-luna) - OK, 115 s
- Per loop and model: pass@1, pass@k, success per feedback type, tokens, steps, wall-clock, cost (usage.cost_usd of all calls incl. reflection), cost per successful task, Reflexion attempt analysis. Self-test passed.
- Review found two gaps (crashed rows without wall_clock_s, silent cost 0 for missing logs); fixed in step 5.

## Documentation edits (OpenCode, openai.gpt-4o-mini)
- Adding the luna runs to opencode_prompt.md and a Models compared section to README.md took 4 runs: 3 runs introduced errors (duplicated section, deleted bullet, wrong sentence moved), twice while reporting success.

## 2026-12-08 - WSL setup (Claude Code)
- Every bench task FAILs on native Windows (project test needs the Unix exec bit), so the runs moved to WSL Ubuntu 26.04.
- The repo was cloned into the Linux home folder (the Windows checkout has CRLF, which breaks run_checks.sh), the task4 code and .env were copied in and `uv sync` was run. A fake bench run printed OK there.
- The gateway is reachable from WSL when the Windows VPN is on.

## 2026-12-08 - measured runs (Claude Code, in WSL) - OK, 77 min, about $0.49
- 3 loops (react_thought, react, reflexion) x 2 models, 10 tasks, 2 runs, --cache-mode off; 3 runs in parallel per model, no errors.
- Results and logs copied to results/ and logs/ (without workspace copies); aggregate.py wrote results/task4_summary.csv/json.
- pass@1: luna 100 / 100 / 95 %, gpt-4o-mini 55 / 50 / 40 % (act-only / react_thought / reflexion).
- Finding: Reflexion's 10-step attempts often ended before submit with a correct fix (7 luna rows); the evaluator requires submit, so it reset and redid the work.

## 2026-12-08 - results and analysis (Claude Code)
- Results tables, analysis (two axes, feedback types, ablation, model comparison, caveats) and reproduce commands written into README.md; short Task 4 section added to the root README.md.

## Next
- Fill in the 8 Dec lecture claim in the ablation paragraph of README.md.
- Optional: rerun reflexion with an evaluator that accepts a passing workspace without submit.
- Video: name OpenCode (gpt-4o-mini, gpt-6-luna) and Claude Code in the AI usage statement.
