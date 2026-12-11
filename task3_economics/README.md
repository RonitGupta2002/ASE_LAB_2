# Task 3 cost levers

## Cost report

`cost_report.py` joins suite result manifests with per-task run logs and writes trajectory-
and suite-level cost summaries to CSV. It reports model, infrastructure, review, rework,
retry-amplified, and estimated total costs using `pricing.json`.

Use `--results` and `--runs` to select the result and run directories. Use
`--output-suffix` to append a suffix to both output CSV filenames. If these options are omitted,
the script uses the repository's default directories and standard filenames.


## Levers

`levers.py` provides:

- `prefix_cache`: puts stable system and task messages first, followed by memory and conversation history, to keep the prompt prefix consistent and improve the chance of provider-side prompt-cache hits.
- `task_router`: selects a model from a task-ID map before the task starts.

```bash
python -m mini_agent.runner explore --model openai.gpt-6-luna --runs 2 --cache-mode off
python -m mini_agent.runner sequence --model openai.gpt-6-luna --runs 2 --cache-mode off
python -m mini_agent.runner bench --model openai.gpt-6-luna --runs 2 --cache-mode off

python -m mini_agent.runner explore --model openai.gpt-6-luna --runs 2 --cache-mode off --policy prefix_cache --extra-modules task3_economics/levers.py
python -m mini_agent.runner sequence --model openai.gpt-6-luna --runs 2 --cache-mode off --policy prefix_cache --extra-modules task3_economics/levers.py
python -m mini_agent.runner bench --model openai.gpt-6-luna --runs 2 --cache-mode off --policy prefix_cache --extra-modules task3_economics/levers.py

python -m mini_agent.runner explore --model openai.gpt-6-luna --runs 1 --cache-mode off --loop task_router --extra-modules task3_economics/levers.py --loop-options '{"default_model":"openai.gpt-6-luna","routes":{"explore_wrong_docstrings": "openai.gpt-4o-mini","explore_name_mismatch": "openai.gpt-4o-mini","explore_closed_todos": "openai.gpt-4o-mini"}}'
python -m mini_agent.runner explore --model openai.gpt-6-luna --runs 1 --cache-mode off --loop task_router --extra-modules task3_economics/levers.py --loop-options '{"default_model":"openai.gpt-6-luna","routes":{"explore_legacy_untested": "openai.gpt-4o-mini","explore_dead_config": "openai.gpt-4o-mini","explore_unused_stages": "openai.gpt-4o-mini","explore_deprecated_api": "openai.gpt-4o-mini"}}'

python -m mini_agent.runner sequence --model openai.gpt-6-luna --runs 1 --cache-mode off --loop task_router --extra-modules task3_economics/levers.py --loop-options '{"default_model":"openai.gpt-6-luna","routes":{"seq1_dedupe": "openai.gpt-4o-mini","seq2_empty_input": "openai.gpt-4o-mini","seq3_config_key": "openai.gpt-4o-mini"}}'
python -m mini_agent.runner sequence --model openai.gpt-6-luna --runs 1 --cache-mode off --loop task_router --extra-modules task3_economics/levers.py --loop-options '{"default_model":"openai.gpt-6-luna","routes":{"seq5_migrate_legacy": "openai.gpt-4o-mini","seq4_clamp": "openai.gpt-4o-mini","seq6_validation_rule": "openai.gpt-4o-mini"}}'

python -m mini_agent.runner bench --model openai.gpt-6-luna --runs 1 --cache-mode off --loop task_router --extra-modules task3_economics/levers.py --loop-options '{"default_model":"openai.gpt-6-luna","routes":{"bench01_to_str_none": "openai.gpt-4o-mini","bench02_validation_index": "openai.gpt-4o-mini","bench03_negative_amounts": "openai.gpt-4o-mini","bench04_thousands_sep": "openai.gpt-4o-mini","bench05_shared_errors": "openai.gpt-4o-mini"}}'
python -m mini_agent.runner bench --model openai.gpt-6-luna --runs 1 --cache-mode off --loop task_router --extra-modules task3_economics/levers.py --loop-options '{"default_model":"openai.gpt-6-luna","routes":{"bench06_csv_delimiter": "openai.gpt-4o-mini","bench07_parse_loose": "openai.gpt-4o-mini","bench08_default_stages": "openai.gpt-4o-mini","bench09_project_root": "openai.gpt-4o-mini","bench10_deprecated_decorator": "openai.gpt-4o-mini"}}'

python task3_economics/cost_report.py --results "./task3_economics/results_task1" --runs "./task3_economics/runs_task1" --output-suffix "task1"
python task3_economics/cost_report.py --results "./task3_economics/results_task2" --runs "./task3_economics/runs_task2" --output-suffix "task2"
python task3_economics/cost_report.py --results "./task3_economics/results_task3" --runs "./task3_economics/runs_task3" --output-suffix "task3"
```

The example routes two tasks to `gpt-4o-mini` and all others to Luna.
