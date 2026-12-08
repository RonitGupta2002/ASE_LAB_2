"""Reproducibly report Task 3 model and estimated trajectory costs.

Run from the repository root with:
    python task3_economics/cost_report.py

The script joins results/*.json configuration metadata to runs/<run>/<task> logs.
Prompt component token counts use the local tokenizer counts written in llm.jsonl;
the actual prompt cost is allocated over components proportionally because the
gateway does not report cached tokens by prompt component.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
RUNS_DIR = ROOT / "runs"
REVIEW_POLICY = "all"
COMPONENTS = (
    "system_prompt",
    "task_prompt",
    "tool_schemas",
    "memory_notes",
    "tool_observations",
    "replayed_history",
)
REPORTED_COMPONENTS = (
    "system_prompt",
    "tool_schemas",
    "memory_notes",
    "tool_observations",
    "replayed_history",
    "output",
)
CONFIG_FIELDS = ("suite", "policy", "memory", "loop", "model")
PRICING_JSON = ROOT / "pricing.json"
TRAJECTORIES_CSV = ROOT / "task3_economics" / "results" / "cost_report_trajectories.csv"
SUITES_CSV = ROOT / "task3_economics" / "results" / "cost_report_suites.csv"
COMPONENT_CSV_COLUMNS = tuple(
    field
    for component in REPORTED_COMPONENTS
    for field in (f"{component}_tokens", f"{component}_cost_usd")
)
CACHE_CSV_COLUMNS = (
    "local_cache_hits",
    "local_cache_misses",
    "gateway_cache_hits",
    "gateway_cache_misses",
)
COST_CSV_COLUMNS = (
    "model_call_cost_usd",
    "failed_attempt_cost_usd",
    "tool_and_infrastructure_cost_usd",
    "retry_amplified_cost_usd",
    "review_cost_usd",
    "rework_cost_usd",
    "estimated_total_cost_usd",
    "cost_per_completed_task_usd",
    "cost_per_successful_task_usd",
)
TRAJECTORY_CSV_COLUMNS = (
    *CONFIG_FIELDS,
    "task_id",
    "run",
    "success",
    "task_solved",
    *COMPONENT_CSV_COLUMNS,
    *CACHE_CSV_COLUMNS,
    *COST_CSV_COLUMNS,
)
SUITE_CSV_COLUMNS = (
    *CONFIG_FIELDS,
    "completed_attempt_count",
    "successful_attempt_count",
    "failed_attempt_count",
    "unique_suite_task_count",
    "unique_suite_tasks_solved",
    *COMPONENT_CSV_COLUMNS,
    *CACHE_CSV_COLUMNS,
    *COST_CSV_COLUMNS,
)


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: could not read JSON ({exc})") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value


PRICING = read_json(PRICING_JSON)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    entries = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON ({exc.msg})") from exc
            if not isinstance(entry, dict):
                raise ValueError(f"{path}:{line_number}: expected a JSON object")
            entries.append(entry)
    return entries


def validate_discovered_logs(trajectories: list[dict[str, Any]]) -> None:
    discovered_logs = {
        path.resolve()
        for path in RUNS_DIR.rglob("llm.jsonl")
        if path.is_file()
    }
    known_logs = {item["log_path"].resolve() for item in trajectories}
    unknown_logs = sorted(discovered_logs - known_logs)

    if unknown_logs:
        paths = ", ".join(str(path) for path in unknown_logs[:3])
        extra = " ..." if len(unknown_logs) > 3 else ""
        raise ValueError(f"Found task logs without matching results metadata: {paths}{extra}")


def discover_trajectories() -> tuple[list[dict[str, Any]], dict[Path, dict[str, Any]]]:
    """Join suite result manifests to the per-task run directories."""
    manifests = sorted(RESULTS_DIR.glob("*.json"))
    if not manifests:
        raise ValueError(f"No suite result JSON files found in {RESULTS_DIR}")

    trajectories: list[dict[str, Any]] = []
    run_configs: dict[Path, dict[str, Any]] = {}
    for manifest_path in manifests:
        manifest = read_json(manifest_path)
        config = manifest.get("config")
        rows = manifest.get("rows")
        if not isinstance(config, dict) or not isinstance(rows, list):
            raise ValueError(f"{manifest_path}: expected config object and rows array")

        configured_runs_dir = Path(str(config.get("run_dir") or RUNS_DIR))
        if not configured_runs_dir.is_absolute():
            configured_runs_dir = ROOT / configured_runs_dir

        for row in rows:
            if not isinstance(row, dict):
                raise ValueError(f"{manifest_path}: each rows entry must be an object")
            task_id = str(row.get("task_id") or "")
            if not task_id:
                raise ValueError(f"{manifest_path}: a result row has no task_id")
            run_number = int(row.get("run", 1))
            run_root = (configured_runs_dir / f"{manifest_path.stem}_run{run_number}").resolve()
            task_dir = run_root / task_id
            result_path = task_dir / "result.json"
            log_path = task_dir / "llm.jsonl"
            if not result_path.is_file():
                raise FileNotFoundError(f"Missing per-task result file: {result_path}")
            result = read_json(result_path)

            metadata = {
                name: row.get(name, config.get(name, "unknown"))
                for name in CONFIG_FIELDS
            }
            metadata.update(
                task_id=task_id,
                run=run_number,
                run_id=f"{run_root.name}/{task_id}",
                run_directory=run_root,
                log_path=log_path,
                success=bool(result.get("success", False)),
                stop_reason=result.get("stop_reason", ""),
                steps=result.get("steps", 0),
                wall_clock_s=result.get("wall_clock_s"),
            )
            trajectories.append(metadata)
            run_configs[run_root] = {
                name: row.get(name, config.get(name, "unknown"))
                for name in CONFIG_FIELDS
            }

    trajectories.sort(key=lambda item: (
        str(item["suite"]), str(item["policy"]), str(item["memory"]),
        str(item["loop"]), str(item["model"]), str(item["task_id"]),
        int(item["run"]),
    ))

    validate_discovered_logs(trajectories)

    return trajectories, run_configs


def _notes_call_ids(messages: list[dict[str, Any]]) -> set[str]:
    ids = set()
    for message in messages:
        for tool_call in message.get("tool_calls") or []:
            function = tool_call.get("function") or {}
            if function.get("name") in {"notes_read", "notes_write"} and tool_call.get("id") is not None:
                ids.add(str(tool_call["id"]))
    return ids


def component_tokens(entry: dict[str, Any]) -> dict[str, int]:
    components = dict.fromkeys(COMPONENTS, 0)
    messages = entry.get("messages") or []
    note_ids = _notes_call_ids(messages)
    message_tokens = entry.get("message_tokens") or []
    for index, item in enumerate(message_tokens):
        if not isinstance(item, dict):
            continue
        kind = item.get("kind", "")
        amount = int(item.get("tokens") or 0)
        message = messages[index] if index < len(messages) else {}
        tool_call_id = message.get("tool_call_id")
        if kind == "system":
            component = "system_prompt"
        elif kind == "task":
            component = "task_prompt"
        elif kind in {"memory", "summary"}:
            component = "memory_notes"
        elif kind == "observation":
            component = "memory_notes" if str(tool_call_id) in note_ids else "tool_observations"
        elif kind == "assistant":
            component = "replayed_history"
        else:
            component = "other_prompt"
        components[component] += amount
    components["tool_schemas"] = int(entry.get("tools_tokens") or 0)
    return components


def zero_metrics() -> dict[str, Any]:
    return {
        "call_count": 0,
        "local_cache_hits": 0,
        "local_cache_misses": 0,
        "gateway_cache_hits": 0,
        "gateway_cache_misses": 0,
        "gateway_cache_unreported": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "cached_prompt_tokens": 0,
        "billed_prompt_tokens": 0,
        "billed_completion_tokens": 0,
        "components": dict.fromkeys(COMPONENTS, 0),
        "component_costs": dict.fromkeys((*COMPONENTS, "output"), 0.0),
        "model_call_cost_usd": 0.0,
        "gateway_reported_cost_usd": 0.0,
        "gateway_reported_cost_calls": 0,
    }


def analyze_log(path: Path | None, pricing: dict[str, Any]) -> dict[str, Any]:
    metrics = zero_metrics()
    if path is None or not path.is_file():
        return metrics

    models = pricing["models"]
    for entry in read_jsonl(path):
        if entry.get("type") != "call":
            continue
        model = entry.get("model")
        if not model or model not in models:
            raise ValueError(f"{path}: no pricing entry for logged model {model!r}")

        usage = entry.get("usage") or {}
        prompt = int(usage.get("prompt_tokens") or 0)
        completion = int(usage.get("completion_tokens") or 0)
        cached = min(prompt, int(usage.get("cached_prompt_tokens") or 0))
        local_hit = bool(entry.get("from_cache", False))
        gateway_hit = usage.get("gateway_cache_hit")
        metrics["call_count"] += 1
        metrics["local_cache_hits" if local_hit else "local_cache_misses"] += 1
        if gateway_hit is True:
            metrics["gateway_cache_hits"] += 1
        elif gateway_hit is False:
            metrics["gateway_cache_misses"] += 1
        else:
            metrics["gateway_cache_unreported"] += 1

        metrics["prompt_tokens"] += prompt
        metrics["completion_tokens"] += completion
        if not local_hit:
            metrics["cached_prompt_tokens"] += cached
            metrics["billed_prompt_tokens"] += prompt
            metrics["billed_completion_tokens"] += completion

        parts = component_tokens(entry)
        for name, count in parts.items():
            metrics["components"][name] += count

        rates = models[model]
        if local_hit:
            input_cost = output_cost = 0.0
        else:
            input_cost = (
                (prompt - cached) * float(rates["input_per_1m"])
                + cached * float(rates["cached_input_per_1m"])
            ) / 1_000_000
            output_cost = completion * float(rates["output_per_1m"]) / 1_000_000

        metrics["model_call_cost_usd"] += input_cost + output_cost
        metrics["component_costs"]["output"] += output_cost
        local_component_tokens = sum(parts.values())
        if local_component_tokens:
            for name, count in parts.items():
                metrics["component_costs"][name] += input_cost * count / local_component_tokens
        else:
            metrics["component_costs"]["other_prompt"] += input_cost

        reported_cost = usage.get("cost_usd")
        if reported_cost is not None and not local_hit:
            metrics["gateway_reported_cost_usd"] += float(reported_cost)
            metrics["gateway_reported_cost_calls"] += 1

    for name in (*COMPONENTS, "output"):
        metrics[f"{name}_tokens"] = (
            metrics["completion_tokens"] if name == "output" else metrics["components"][name]
        )
        metrics[f"{name}_cost_usd"] = metrics["component_costs"][name]
    return metrics


def _group_key(row: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(row[name]) for name in CONFIG_FIELDS)


def _task_group_key(row: dict[str, Any]) -> tuple[str, ...]:
    return (*_group_key(row), str(row["task_id"]))


def build_report() -> dict[str, Any]:
    infra = PRICING["infrastructure"]
    engineer_rate = float(infra["engineer_per_hour"])
    compute_rate = float(infra["compute_per_hour"])
    review_minutes = float(infra["review_minutes_per_attempt"])
    rework_minutes = float(infra["rework_minutes_per_failed_task"])

    trajectories, run_configs = discover_trajectories()
    per_run: dict[Path, list[dict[str, Any]]] = defaultdict(list)
    for row in trajectories:
        per_run[row["run_directory"]].append(row)

    for row in trajectories:
        own_metrics = analyze_log(row["log_path"], PRICING)
        row.update(own_metrics)
        wall_clock = row["wall_clock_s"]
        if wall_clock is None:
            raise ValueError(f"{row['run_id']}: missing wall_clock_s")
        row["infrastructure_cost_usd"] = float(wall_clock) * compute_rate / 3600
        row["review_cost_usd"] = (
            review_minutes * engineer_rate / 60
            if REVIEW_POLICY == "all" or (REVIEW_POLICY == "successful" and row["success"])
            else 0.0
        )
        row["run_overhead_cost_usd"] = 0.0
        for name in ("model_call_cost_usd", "infrastructure_cost_usd", "review_cost_usd"):
            row[name] = float(row[name])

    # Memory backends may make model calls outside a task's llm.jsonl. Count these
    # at suite level, and allocate their costs evenly over tasks in that same run.
    run_overhead: dict[Path, dict[str, Any]] = {}
    for run_root, run_rows in per_run.items():
        overhead_path = run_root / "memory_llm.jsonl"
        if not overhead_path.is_file():
            continue
        overhead = analyze_log(overhead_path, PRICING)
        run_overhead[run_root] = overhead
        fraction = 1 / len(run_rows)
        for row in run_rows:
            row["run_overhead_cost_usd"] = overhead["model_call_cost_usd"] * fraction
            for name in (
                "prompt_tokens", "completion_tokens", "cached_prompt_tokens",
                "billed_prompt_tokens", "billed_completion_tokens", "model_call_cost_usd",
                "gateway_reported_cost_usd",
            ):
                row[name] += overhead[name] * fraction
            for name in COMPONENTS:
                token_share = overhead["components"][name] * fraction
                cost_share = overhead["component_costs"][name] * fraction
                row["components"][name] += token_share
                row["component_costs"][name] += cost_share
                row[f"{name}_tokens"] += token_share
                row[f"{name}_cost_usd"] += cost_share
            output_tokens = overhead["completion_tokens"] * fraction
            output_cost = overhead["component_costs"]["output"] * fraction
            row["output_tokens"] += output_tokens
            row["output_cost_usd"] += output_cost
            row["component_costs"]["output"] += output_cost
            row["run_overhead_calls_in_run"] = overhead["call_count"]
    for row in trajectories:
        row.setdefault("run_overhead_calls_in_run", 0)
        row["failed_attempt_cost_usd"] = (
            row["model_call_cost_usd"]
            + row["infrastructure_cost_usd"]
            + row["review_cost_usd"]
            if not row["success"]
            else 0.0
        )
        row["tool_and_infrastructure_cost_usd"] = row["infrastructure_cost_usd"]
        row["retry_amplified_cost_usd"] = None

    grouped_tasks: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in trajectories:
        grouped_tasks[_task_group_key(row)].append(row)

    rework_cost = rework_minutes * engineer_rate / 60
    for attempts in grouped_tasks.values():
        if attempts and not any(row["success"] for row in attempts):
            # Rework is charged once when all observed attempts for this configured
            # suite-task fail; assign it to the last attempt for sum-friendly CSVs.
            last_attempt = max(attempts, key=lambda row: int(row["run"]))
            last_attempt["rework_cost_usd"] = rework_cost
        for row in attempts:
            row.setdefault("rework_cost_usd", 0.0)
            row["estimated_total_cost_usd"] = (
                row["model_call_cost_usd"]
                + row["infrastructure_cost_usd"]
                + row["review_cost_usd"]
                + row["rework_cost_usd"]
            )

    suite_tasks = []
    for key, attempts in sorted(grouped_tasks.items()):
        model_cost = sum(row["model_call_cost_usd"] for row in attempts)
        infra_cost = sum(row["infrastructure_cost_usd"] for row in attempts)
        review_cost = sum(row["review_cost_usd"] for row in attempts)
        task_rework = sum(row["rework_cost_usd"] for row in attempts)
        successes = sum(bool(row["success"]) for row in attempts)
        total_cost = model_cost + infra_cost + review_cost + task_rework
        task = {name: key[index] for index, name in enumerate(CONFIG_FIELDS)}
        task.update(
            task_id=key[-1],
            attempt_count=len(attempts),
            successful_attempt_count=successes,
            failed_attempt_count=len(attempts) - successes,
            success_rate=successes / len(attempts),
            prompt_tokens=sum(row["prompt_tokens"] for row in attempts),
            completion_tokens=sum(row["completion_tokens"] for row in attempts),
            cached_prompt_tokens=sum(row["cached_prompt_tokens"] for row in attempts),
            **{f"{name}_tokens": sum(row[f"{name}_tokens"] for row in attempts)
               for name in (*COMPONENTS, "output")},
            **{f"{name}_cost_usd": sum(row[f"{name}_cost_usd"] for row in attempts)
               for name in (*COMPONENTS, "output")},
            model_call_cost_usd=model_cost,
            failed_attempt_model_cost_usd=sum(
                row["model_call_cost_usd"] for row in attempts if not row["success"]
            ),
            infrastructure_cost_usd=infra_cost,
            retry_amplified_cost_usd=None,
            review_cost_usd=review_cost,
            rework_cost_usd=task_rework,
            estimated_total_excluding_unmeasurable_retry_usd=total_cost,
            cost_per_completed_attempt_usd=total_cost / len(attempts) if attempts else None,
            cost_per_successful_attempt_usd=total_cost / successes if successes else None,
            cost_per_completed_task_usd=total_cost,
            cost_per_successful_task_usd=total_cost if successes else None,
            cost_per_unique_task_solved_usd=total_cost if successes else None,
            task_solved=bool(successes),
            local_cache_hits=sum(row["local_cache_hits"] for row in attempts),
            local_cache_misses=sum(row["local_cache_misses"] for row in attempts),
            gateway_cache_hits=sum(row["gateway_cache_hits"] for row in attempts),
            gateway_cache_misses=sum(row["gateway_cache_misses"] for row in attempts),
        )
        suite_tasks.append(task)

    task_costs = {
        _task_group_key(task): {
            "cost_per_completed_task_usd": task["cost_per_completed_task_usd"],
            "cost_per_successful_task_usd": task["cost_per_successful_task_usd"],
            "task_solved": task["task_solved"],
        }
        for task in suite_tasks
    }
    for row in trajectories:
        row.update(task_costs[_task_group_key(row)])

    grouped_suites: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for task in suite_tasks:
        grouped_suites[tuple(str(task[name]) for name in CONFIG_FIELDS)].append(task)

    suites = []
    for key, tasks in sorted(grouped_suites.items()):
        trajectories_for_group = [
            row for row in trajectories if _group_key(row) == key
        ]
        completed = len(trajectories_for_group)
        successes = sum(bool(row["success"]) for row in trajectories_for_group)
        model_cost = sum(row["model_call_cost_usd"] for row in trajectories_for_group)
        infra_cost = sum(row["infrastructure_cost_usd"] for row in trajectories_for_group)
        review_cost = sum(row["review_cost_usd"] for row in trajectories_for_group)
        rework = sum(row["rework_cost_usd"] for row in trajectories_for_group)
        total = model_cost + infra_cost + review_cost + rework
        overheads_for_group = [
            value for run_root, value in run_overhead.items()
            if run_configs.get(run_root, {}).get("suite") == key[0]
            and run_configs.get(run_root, {}).get("policy") == key[1]
            and run_configs.get(run_root, {}).get("memory") == key[2]
            and run_configs.get(run_root, {}).get("loop") == key[3]
            and run_configs.get(run_root, {}).get("model") == key[4]
        ]
        suite = {name: key[index] for index, name in enumerate(CONFIG_FIELDS)}
        suite.update(
            completed_attempt_count=completed,
            successful_attempt_count=successes,
            failed_attempt_count=completed - successes,
            unique_suite_task_count=len(tasks),
            unique_suite_tasks_solved=sum(bool(task["task_solved"]) for task in tasks),
            attempt_success_rate=successes / completed if completed else None,
            prompt_tokens=sum(row["prompt_tokens"] for row in trajectories_for_group),
            completion_tokens=sum(row["completion_tokens"] for row in trajectories_for_group),
            cached_prompt_tokens=sum(row["cached_prompt_tokens"] for row in trajectories_for_group),
            **{f"{name}_tokens": sum(row[f"{name}_tokens"] for row in trajectories_for_group)
               for name in (*COMPONENTS, "output")},
            **{f"{name}_cost_usd": sum(row[f"{name}_cost_usd"] for row in trajectories_for_group)
               for name in (*COMPONENTS, "output")},
            model_call_cost_usd=model_cost,
            failed_attempt_model_cost_usd=sum(
                row["model_call_cost_usd"] for row in trajectories_for_group if not row["success"]
            ),
            infrastructure_cost_usd=infra_cost,
            tool_and_infrastructure_cost_usd=infra_cost,
            failed_attempt_cost_usd=sum(
                row["failed_attempt_cost_usd"] for row in trajectories_for_group
            ),
            retry_amplified_cost_usd=None,
            review_cost_usd=review_cost,
            rework_cost_usd=rework,
            estimated_total_cost_usd=total,
            estimated_total_excluding_unmeasurable_retry_usd=total,
            cost_per_completed_attempt_usd=total / completed if completed else None,
            cost_per_successful_attempt_usd=total / successes if successes else None,
            cost_per_completed_task_usd=total / len(tasks) if tasks else None,
            cost_per_successful_task_usd=(
                total / sum(bool(task["task_solved"]) for task in tasks)
                if any(task["task_solved"] for task in tasks) else None
            ),
            cost_per_unique_task_solved_usd=(
                total / sum(bool(task["task_solved"]) for task in tasks)
                if any(task["task_solved"] for task in tasks) else None
            ),
            local_cache_hits=sum(row["local_cache_hits"] for row in trajectories_for_group),
            local_cache_misses=sum(row["local_cache_misses"] for row in trajectories_for_group),
            gateway_cache_hits=sum(row["gateway_cache_hits"] for row in trajectories_for_group),
            gateway_cache_misses=sum(row["gateway_cache_misses"] for row in trajectories_for_group),
            gateway_cache_unreported=sum(row["gateway_cache_unreported"] for row in trajectories_for_group),
            run_overhead_call_count=sum(value["call_count"] for value in overheads_for_group),
            run_overhead_prompt_tokens=sum(value["prompt_tokens"] for value in overheads_for_group),
            run_overhead_completion_tokens=sum(value["completion_tokens"] for value in overheads_for_group),
            run_overhead_local_cache_hits=sum(value["local_cache_hits"] for value in overheads_for_group),
            run_overhead_local_cache_misses=sum(value["local_cache_misses"] for value in overheads_for_group),
            run_overhead_gateway_cache_hits=sum(value["gateway_cache_hits"] for value in overheads_for_group),
            run_overhead_gateway_cache_misses=sum(value["gateway_cache_misses"] for value in overheads_for_group),
            gateway_reported_cost_usd=sum(
                row["gateway_reported_cost_usd"] for row in trajectories_for_group
            ),
            gateway_reported_cost_calls=sum(
                row["gateway_reported_cost_calls"] for row in trajectories_for_group
            ) + sum(value["gateway_reported_cost_calls"] for value in overheads_for_group),
        )
        suite["gateway_reported_cost_usd"] += sum(
            value["gateway_reported_cost_usd"] for value in overheads_for_group
        )
        suites.append(suite)

    return {
        "currency": PRICING["currency"],
        "pricing_file": str(PRICING_JSON),
        "review_policy": REVIEW_POLICY,
        "trajectories": [
            {
                key: (str(value) if isinstance(value, Path) else value)
                for key, value in row.items()
            }
            for row in trajectories
        ],
        "suite_tasks": suite_tasks,
        "suites": suites,
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                for key, value in row.items()
            })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()

    try:
        report = build_report()
        trajectory_rows = [
            {key: row.get(key) for key in TRAJECTORY_CSV_COLUMNS}
            for row in report["trajectories"]
        ]
        suite_rows = [
            {key: row.get(key) for key in SUITE_CSV_COLUMNS}
            for row in report["suites"]
        ]
        write_csv(TRAJECTORIES_CSV, trajectory_rows)
        write_csv(SUITES_CSV, suite_rows)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        parser.exit(2, f"{parser.prog}: error: {exc}\n")

    print(
        "Suite | policy | memory | model | attempts | successes | model cost | estimated total "
        "| per completed task | per successful task"
    )
    for row in report["suites"]:
        cost_per_success = row["cost_per_successful_task_usd"]
        success_text = f"{cost_per_success:.4f}" if cost_per_success is not None else "n/a"
        print(
            f"{row['suite']} | {row['policy']} | {row['memory']} | {row['model']} | "
            f"{row['completed_attempt_count']} | {row['successful_attempt_count']} | "
            f"{row['model_call_cost_usd']:.6f} {report['currency']} | "
            f"{row['estimated_total_excluding_unmeasurable_retry_usd']:.4f} {report['currency']} | "
            f"{row['cost_per_completed_task_usd']:.4f} | "
            f"{success_text}"
        )
    print(
        "Retry-amplified cost is not separately identifiable from these logs; failed-attempt "
        "costs remain included in the totals."
    )
    print(f"Trajectory CSV: {TRAJECTORIES_CSV}")
    print(f"Suites CSV: {SUITES_CSV}")


if __name__ == "__main__":
    main()
