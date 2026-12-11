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
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS_DIR = ROOT / "results"
DEFAULT_RUNS_DIR = ROOT / "runs"
RESULTS_DIR = DEFAULT_RESULTS_DIR
RUNS_DIR = DEFAULT_RUNS_DIR
RUNS_DIR_OVERRIDE = False
REVIEW_POLICY = "all"
COMPONENTS = (
    "system_prompt",
    "task_prompt",
    "tool_schemas",
    "memory_notes",
    "tool_observations",
    "replayed_history",
    "other_prompt",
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
    "suite_id",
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
    "suite_id",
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


def extract_suites() -> dict[str, dict[str, Any]]:
    """Load each result manifest into a suite-scoped working structure."""
    manifests = sorted(RESULTS_DIR.glob("*.json"))
    if not manifests:
        raise ValueError(f"No suite result JSON files found in {RESULTS_DIR}")

    suites: dict[str, dict[str, Any]] = {}
    for manifest_path in manifests:
        manifest = read_json(manifest_path)
        config = manifest.get("config")
        rows = manifest.get("rows")
        if not isinstance(config, dict) or not isinstance(rows, list):
            raise ValueError(f"{manifest_path}: expected config object and rows array")

        configured_runs_dir = (
            RUNS_DIR
            if RUNS_DIR_OVERRIDE
            else Path(str(config.get("run_dir") or RUNS_DIR))
        )
        if not configured_runs_dir.is_absolute():
            configured_runs_dir = ROOT / configured_runs_dir
        suite_id = manifest_path.stem
        if suite_id in suites:
            raise ValueError(f"Duplicate suite ID {suite_id!r}")
        suites[suite_id] = {
            "suite_id": suite_id,
            "manifest_path": manifest_path,
            "config": config,
            "configured_runs_dir": configured_runs_dir,
            "result_rows": rows,
            "trajectories": [],
            "memory_costs": {},
            "run_directories": {},
        }

    for suite_id, suite in suites.items():
        config = suite["config"]
        manifest_path = suite["manifest_path"]
        for result_row in suite["result_rows"]:
            if not isinstance(result_row, dict):
                raise ValueError(f"{manifest_path}: each rows entry must be an object")
            task_id = result_row.get("task_id")
            if not task_id:
                raise ValueError(f"{manifest_path}: a result row has no task_id")
            run_number = int(result_row.get("run", 1))
            run_root = suite["run_directories"].get(run_number)
            if run_root is None:
                run_root = find_run_directory(suite, run_number)
                suite["run_directories"][run_number] = run_root
            result_path = run_root / task_id / "result.json"
            if not result_path.is_file():
                raise FileNotFoundError(f"Missing per-task result file: {result_path}")
            result = read_json(result_path)

            config_values = {
                name: result_row.get(name, config.get(name, "unknown"))
                for name in CONFIG_FIELDS
            }
            policy_stats = result.get("policy_stats")
            routed_model = policy_stats.get("routed_model") if isinstance(policy_stats, dict) else None
            if isinstance(routed_model, str) and routed_model:
                config_values["model"] = routed_model

            trajectory = {
                "suite_id": suite_id,
                **config_values,
                "task_id": task_id,
                "run": run_number,
                "run_id": f"{run_root.name}/{task_id}",
                "run_directory": run_root,
                "log_path": run_root / task_id / "llm.jsonl",
                "success": bool(result.get("success", False)),
                "stop_reason": result.get("stop_reason", ""),
                "steps": result.get("steps", 0),
                "wall_clock_s": result.get("wall_clock_s"),
            }
            suite["trajectories"].append(trajectory)

    validate_discovered_logs(
        [
            trajectory
            for suite in suites.values()
            for trajectory in suite["trajectories"]
        ]
    )
    return suites


def find_run_directory(
    suite: dict[str, Any],
    run_number: int,
) -> Path:
    manifest_path: Path = suite["manifest_path"]
    configured_runs_dir: Path = suite["configured_runs_dir"]
    prefix = f"{manifest_path.stem}_run"
    matches = [
        path.resolve()
        for path in configured_runs_dir.glob(f"{prefix}*")
        if path.is_dir()
        and path.name.startswith(prefix)
        and path.name[len(prefix):].isdigit()
        and int(path.name[len(prefix):]) == run_number
    ]
    if not matches:
        raise FileNotFoundError(
            f"No run directory matching {prefix}* for run {run_number} "
            f"in {configured_runs_dir}"
        )
    if len(matches) > 1:
        paths = ", ".join(str(path) for path in sorted(matches))
        raise ValueError(
            f"Multiple run directories match {manifest_path.name}, "
            f"run {run_number}: {paths}"
        )
    return matches[0]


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


def build_report() -> dict[str, Any]:
    infra = PRICING["infrastructure"]
    engineer_rate = float(infra["engineer_per_hour"])
    compute_rate = float(infra["compute_per_hour"])
    review_minutes = float(infra["review_minutes_per_attempt"])
    rework_minutes = float(infra["rework_minutes_per_failed_task"])

    suites_by_id = extract_suites()
    all_trajectories: list[dict[str, Any]] = []
    suite_tasks = []
    suites = []
    rework_cost = rework_minutes * engineer_rate / 60

    for suite_id, suite_data in suites_by_id.items():
        config: dict[str, Any] = suite_data["config"]
        trajectories: list[dict[str, Any]] = suite_data["trajectories"]
        all_trajectories.extend(trajectories)
        run_trajectory_counts = Counter(
            trajectory["run"] for trajectory in trajectories
        )

        for trajectory in trajectories:
            trajectory.update(analyze_log(trajectory["log_path"], PRICING))
            wall_clock = trajectory["wall_clock_s"]
            if wall_clock is None:
                raise ValueError(f"{trajectory['run_id']}: missing wall_clock_s")
            trajectory["infrastructure_cost_usd"] = (
                float(wall_clock) * compute_rate / 3600
            )
            trajectory["review_cost_usd"] = (
                review_minutes * engineer_rate / 60
                if REVIEW_POLICY == "all"
                or (REVIEW_POLICY == "successful" and trajectory["success"])
                else 0.0
            )
            trajectory["run_overhead_cost_usd"] = 0.0

        for trajectory in trajectories:
            run_root = trajectory["run_directory"]
            memory_log = run_root / "memory_llm.jsonl"
            if run_root not in suite_data["memory_costs"]:
                if not memory_log.is_file():
                    continue
                suite_data["memory_costs"][run_root] = analyze_log(
                    memory_log, PRICING
                )
            memory_cost = suite_data["memory_costs"][run_root]
            share = 1 / run_trajectory_counts[trajectory["run"]]
            trajectory["run_overhead_cost_usd"] = (
                memory_cost["model_call_cost_usd"] * share
            )
            for name in (
                "prompt_tokens",
                "completion_tokens",
                "cached_prompt_tokens",
                "billed_prompt_tokens",
                "billed_completion_tokens",
                "model_call_cost_usd",
                "gateway_reported_cost_usd",
            ):
                trajectory[name] += memory_cost[name] * share
            for name in COMPONENTS:
                token_share = memory_cost["components"][name] * share
                cost_share = memory_cost["component_costs"][name] * share
                trajectory["components"][name] += token_share
                trajectory["component_costs"][name] += cost_share
                trajectory[f"{name}_tokens"] += token_share
                trajectory[f"{name}_cost_usd"] += cost_share
            output_tokens = memory_cost["completion_tokens"] * share
            output_cost = memory_cost["component_costs"]["output"] * share
            trajectory["output_tokens"] += output_tokens
            trajectory["output_cost_usd"] += output_cost
            trajectory["component_costs"]["output"] += output_cost
            trajectory["run_overhead_calls_in_run"] = memory_cost["call_count"]

        task_attempts: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for trajectory in trajectories:
            task_attempts[str(trajectory["task_id"])].append(trajectory)

        suite_task_rows = []
        for task_id, attempts in sorted(task_attempts.items()):
            if attempts and not any(row["success"] for row in attempts):
                last_attempt = max(attempts, key=lambda row: int(row["run"]))
                last_attempt["rework_cost_usd"] = rework_cost

            for trajectory in attempts:
                trajectory.setdefault("run_overhead_calls_in_run", 0)
                trajectory.setdefault("rework_cost_usd", 0.0)
                trajectory["tool_and_infrastructure_cost_usd"] = (
                    trajectory["infrastructure_cost_usd"]
                )
                trajectory["failed_attempt_cost_usd"] = (
                    trajectory["model_call_cost_usd"]
                    + trajectory["infrastructure_cost_usd"]
                    + trajectory["review_cost_usd"]
                    if not trajectory["success"]
                    else 0.0
                )
                trajectory["retry_amplified_cost_usd"] = (
                    trajectory["failed_attempt_cost_usd"]
                )
                trajectory["estimated_total_cost_usd"] = (
                    trajectory["model_call_cost_usd"]
                    + trajectory["infrastructure_cost_usd"]
                    + trajectory["review_cost_usd"]
                    + trajectory["retry_amplified_cost_usd"]
                    + trajectory["rework_cost_usd"]
                )

            model_cost = sum(row["model_call_cost_usd"] for row in attempts)
            infra_cost = sum(row["infrastructure_cost_usd"] for row in attempts)
            review_cost = sum(row["review_cost_usd"] for row in attempts)
            task_rework = sum(row["rework_cost_usd"] for row in attempts)
            retry_amplified_cost = sum(
                row["retry_amplified_cost_usd"] for row in attempts
            )
            total_cost = (
                model_cost
                + infra_cost
                + review_cost
                + retry_amplified_cost
                + task_rework
            )
            solved = any(row["success"] for row in attempts)
            suite_task_rows.append(
                {
                    "suite_id": suite_id,
                    **{name: attempts[0][name] for name in CONFIG_FIELDS},
                    "task_id": task_id,
                    "attempt_count": len(attempts),
                    "successful_attempt_count": sum(
                        bool(row["success"]) for row in attempts
                    ),
                    "failed_attempt_count": sum(
                        not bool(row["success"]) for row in attempts
                    ),
                    "model_call_cost_usd": model_cost,
                    "infrastructure_cost_usd": infra_cost,
                    "review_cost_usd": review_cost,
                    "retry_amplified_cost_usd": retry_amplified_cost,
                    "rework_cost_usd": task_rework,
                    "cost_per_completed_task_usd": total_cost,
                    "cost_per_successful_task_usd": total_cost if solved else None,
                    "task_solved": solved,
                }
            )
            for trajectory in attempts:
                trajectory["task_solved"] = solved
                trajectory["cost_per_completed_task_usd"] = total_cost
                trajectory["cost_per_successful_task_usd"] = (
                    total_cost if solved else None
                )

        suite_tasks.extend(suite_task_rows)
        completed = len(trajectories)
        successful = sum(bool(row["success"]) for row in trajectories)
        model_cost = sum(row["model_call_cost_usd"] for row in trajectories)
        infra_cost = sum(row["infrastructure_cost_usd"] for row in trajectories)
        review_cost = sum(row["review_cost_usd"] for row in trajectories)
        total_cost = sum(row["estimated_total_cost_usd"] for row in trajectories)
        solved_tasks = sum(bool(task["task_solved"]) for task in suite_task_rows)
        config_values = {
            name: (
                trajectories[0][name]
                if trajectories
                else config.get(name, "unknown")
            )
            for name in CONFIG_FIELDS
        }
        models_used = {str(trajectory["model"]) for trajectory in trajectories}
        if len(models_used) > 1:
            config_values["model"] = "mixed"
        suite_summary = {
            "suite_id": suite_id,
            **config_values,
            "completed_attempt_count": completed,
            "successful_attempt_count": successful,
            "failed_attempt_count": completed - successful,
            "unique_suite_task_count": len(suite_task_rows),
            "unique_suite_tasks_solved": solved_tasks,
            **{
                f"{name}_tokens": sum(
                    row[f"{name}_tokens"] for row in trajectories
                )
                for name in (*COMPONENTS, "output")
            },
            **{
                f"{name}_cost_usd": sum(
                    row[f"{name}_cost_usd"] for row in trajectories
                )
                for name in (*COMPONENTS, "output")
            },
            "model_call_cost_usd": model_cost,
            "failed_attempt_cost_usd": sum(
                row["failed_attempt_cost_usd"] for row in trajectories
            ),
            "tool_and_infrastructure_cost_usd": infra_cost,
            "retry_amplified_cost_usd": sum(
                row["retry_amplified_cost_usd"] for row in trajectories
            ),
            "review_cost_usd": review_cost,
            "rework_cost_usd": sum(
                row["rework_cost_usd"] for row in trajectories
            ),
            "estimated_total_cost_usd": total_cost,
            "cost_per_completed_task_usd": (
                total_cost / len(suite_task_rows) if suite_task_rows else None
            ),
            "cost_per_successful_task_usd": (
                total_cost / solved_tasks if solved_tasks else None
            ),
            "local_cache_hits": sum(
                row["local_cache_hits"] for row in trajectories
            ) + sum(
                memory["local_cache_hits"]
                for memory in suite_data["memory_costs"].values()
            ),
            "local_cache_misses": sum(
                row["local_cache_misses"] for row in trajectories
            ) + sum(
                memory["local_cache_misses"]
                for memory in suite_data["memory_costs"].values()
            ),
            "gateway_cache_hits": sum(
                row["gateway_cache_hits"] for row in trajectories
            ) + sum(
                memory["gateway_cache_hits"]
                for memory in suite_data["memory_costs"].values()
            ),
            "gateway_cache_misses": sum(
                row["gateway_cache_misses"] for row in trajectories
            ) + sum(
                memory["gateway_cache_misses"]
                for memory in suite_data["memory_costs"].values()
            ),
        }
        suites.append(suite_summary)

    all_trajectories.sort(
        key=lambda row: (
            row["suite_id"],
            str(row["task_id"]),
            int(row["run"]),
        )
    )
    return {
        "currency": PRICING["currency"],
        "pricing_file": str(PRICING_JSON),
        "review_policy": REVIEW_POLICY,
        "trajectories": [
            {
                key: (str(value) if isinstance(value, Path) else value)
                for key, value in row.items()
            }
            for row in all_trajectories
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
    parser.add_argument(
        "--results",
        type=Path,
        help=f"directory containing suite result JSON files (default: {DEFAULT_RESULTS_DIR})",
    )
    parser.add_argument(
        "--runs",
        type=Path,
        help=f"directory containing task run logs (default: {DEFAULT_RUNS_DIR})",
    )
    parser.add_argument(
        "--output-suffix",
        default="",
        help="suffix appended as _<suffix> to output CSV filenames (default: none)",
    )
    args = parser.parse_args()
    if args.output_suffix and (
        Path(args.output_suffix).name != args.output_suffix
        or "\\" in args.output_suffix
    ):
        parser.error("--output-suffix must not contain path separators")

    global RESULTS_DIR, RUNS_DIR, RUNS_DIR_OVERRIDE
    RESULTS_DIR = args.results if args.results is not None else DEFAULT_RESULTS_DIR
    RUNS_DIR = args.runs if args.runs is not None else DEFAULT_RUNS_DIR
    RUNS_DIR_OVERRIDE = args.runs is not None
    suffix = f"_{args.output_suffix}" if args.output_suffix else ""
    trajectory_csv = TRAJECTORIES_CSV.with_name(
        f"{TRAJECTORIES_CSV.stem}{suffix}{TRAJECTORIES_CSV.suffix}"
    )
    suites_csv = SUITES_CSV.with_name(
        f"{SUITES_CSV.stem}{suffix}{SUITES_CSV.suffix}"
    )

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
        write_csv(trajectory_csv, trajectory_rows)
        write_csv(suites_csv, suite_rows)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        parser.exit(2, f"{parser.prog}: error: {exc}\n")

    print(
        "Suite | policy | memory | model | attempts | successes | model cost | estimated total "
        "| retry-amplified cost | per completed task | per successful task"
    )
    for row in report["suites"]:
        cost_per_success = row["cost_per_successful_task_usd"]
        success_text = f"{cost_per_success:.4f}" if cost_per_success is not None else "n/a"
        print(
            f"{row['suite']} | {row['policy']} | {row['memory']} | {row['model']} | "
            f"{row['completed_attempt_count']} | {row['successful_attempt_count']} | "
            f"{row['model_call_cost_usd']:.6f} {report['currency']} | "
            f"{row['estimated_total_cost_usd']:.4f} {report['currency']} | "
            f"{row['retry_amplified_cost_usd']:.4f} {report['currency']} | "
            f"{row['cost_per_completed_task_usd']:.4f} | "
            f"{success_text}"
        )
    print(f"Trajectory CSV: {trajectory_csv}")
    print(f"Suites CSV: {suites_csv}")


if __name__ == "__main__":
    main()
