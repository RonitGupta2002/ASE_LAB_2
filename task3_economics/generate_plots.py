"""Generate Task 3 PNG charts from the exported reports and trajectory logs.

Run from the repository root:
    python task3_economics/generate_plots.py
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "task3_economics" / "results"
RUNS = ROOT / "task3_economics" / "runs_task3"
MANIFESTS = ROOT / "task3_economics" / "results_task3"
LONG_TRAJECTORY_SUITE_ID = "bench_full_replay_none_task_router_20261211_001004"
LONG_TRAJECTORY_TASK_ID = "bench10_deprecated_decorator"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value


def task_result_path(suite_id: str, run_number: int, task_id: str) -> Path:
    return RUNS / f"{suite_id}_run{run_number}" / task_id / "result.json"


def component_tokens(call: dict[str, Any]) -> dict[str, int]:
    components = {
        "system_prompt": 0,
        "tool_schemas": int(call.get("tools_tokens") or 0),
        "memory_notes": 0,
        "tool_observations": 0,
        "replayed_history": 0,
        "output": int((call.get("usage") or {}).get("completion_tokens") or 0),
    }
    messages = call.get("messages") or []
    note_call_ids = {
        str(tool_call["id"])
        for message in messages
        for tool_call in message.get("tool_calls") or []
        if (tool_call.get("function") or {}).get("name") in {"notes_read", "notes_write"}
        and tool_call.get("id") is not None
    }
    for index, item in enumerate(call.get("message_tokens") or []):
        if not isinstance(item, dict):
            continue
        kind = item.get("kind", "")
        amount = int(item.get("tokens") or 0)
        message = messages[index] if index < len(messages) else {}
        tool_call_id = message.get("tool_call_id")
        if kind == "system":
            component = "system_prompt"
        elif kind in {"memory", "summary"}:
            component = "memory_notes"
        elif kind == "observation":
            component = (
                "memory_notes"
                if str(tool_call_id) in note_call_ids
                else "tool_observations"
            )
        elif kind == "assistant":
            component = "replayed_history"
        else:
            continue
        components[component] += amount
    return components


def generate_trajectory_charts(trajectory_rows: list[dict[str, str]]) -> None:
    matching = [
        row
        for row in trajectory_rows
        if row["suite_id"] == LONG_TRAJECTORY_SUITE_ID
        and row["task_id"] == LONG_TRAJECTORY_TASK_ID
    ]
    if len(matching) != 1:
        raise ValueError(
            "Expected exactly one exported row for the report's selected long trajectory"
        )
    row = matching[0]
    result_path = task_result_path(row["suite_id"], int(row["run"]), row["task_id"])
    log_path = result_path.with_name("llm.jsonl")
    calls = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    steps = list(range(1, len(calls) + 1))
    per_step = [component_tokens(call) for call in calls]

    component_names = (
        ("System prompt", "system_prompt", "#1565c0"),
        ("Tool schemas", "tool_schemas", "#1976d2"),
        ("Memory/notes", "memory_notes", "#8e24aa"),
        ("Tool observations", "tool_observations", "#e53935"),
        ("Replayed history", "replayed_history", "#fb8c00"),
        ("Output", "output", "#43a047"),
    )
    fig, ax = plt.subplots(figsize=(11, 6))
    for label, key, color in component_names:
        values = [item[key] for item in per_step]
        ax.plot(
            steps,
            values,
            marker="o",
            markersize=3,
            color=color,
            linewidth=1.5,
            label=f"{label} ({sum(values):,} total)",
        )
    ax.set_yscale("symlog", linthresh=10)
    ax.set_xlabel("Step")
    ax.set_ylabel("Tokens per call")
    ax.set_title(f"{row['task_id']}: token components by step")
    ax.grid(True, alpha=0.25, which="both")
    ax.legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(RESULTS / "long_trajectory_components_over_time.png", dpi=160)
    plt.close(fig)

    totals = {
        key: sum(item[key] for item in per_step)
        for _, key, _ in component_names
    }
    labels = [name for name, _, _ in component_names]
    values = [totals[key] for _, key, _ in component_names]
    colors = [color for _, _, color in component_names]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.bar(labels, values, color=colors)
    ax.set_ylabel("Tokens")
    ax.set_title(f"{row['task_id']}: token totals by component")
    ax.tick_params(axis="x", rotation=25)
    ax.grid(axis="y", alpha=0.25)
    for index, value in enumerate(values):
        ax.text(
            index,
            value + max(values) * 0.012,
            f"{value:,}",
            ha="center",
            fontsize=8,
        )
    fig.tight_layout()
    fig.savefig(RESULTS / "long_trajectory_components.png", dpi=160)
    plt.close(fig)


def mean_latency(suite_id: str, manifest: dict[str, Any]) -> float:
    rows = manifest.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{suite_id}: expected non-empty rows in manifest")
    elapsed = 0.0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{suite_id}: invalid result row")
        result = read_json(
            task_result_path(suite_id, int(row.get("run", 1)), str(row["task_id"]))
        )
        elapsed += float(result.get("wall_clock_s") or 0)
    return elapsed / len(rows)


def generate_comparison_chart(suite_rows: list[dict[str, str]]) -> None:
    groups = {
        "Full replay\n(baseline)": lambda row: row["loop"] == "react"
        and row["policy"] == "full_replay",
        "Prefix cache": lambda row: row["loop"] == "react"
        and row["policy"] == "prefix_cache",
        "Task router": lambda row: row["loop"] == "task_router",
    }
    metrics: dict[str, tuple[float, float, float]] = {}
    for label, predicate in groups.items():
        matching = [
            row
            for row in suite_rows
            if row["suite"] == "bench" and predicate(row)
        ]
        if not matching:
            raise ValueError(f"No bench suite rows found for {label}")

        attempts = sum(int(row["completed_attempt_count"]) for row in matching)
        successes = sum(int(row["successful_attempt_count"]) for row in matching)
        solved_task_runs = sum(int(row["unique_suite_tasks_solved"]) for row in matching)
        total_cost = sum(float(row["estimated_total_cost_usd"]) for row in matching)
        latency_total = 0.0
        latency_count = 0
        for row in matching:
            manifest_path = MANIFESTS / f"{row['suite_id']}.json"
            manifest = read_json(manifest_path)
            count = len(manifest["rows"])
            latency_total += mean_latency(row["suite_id"], manifest) * count
            latency_count += count
        metrics[label] = (
            100 * successes / attempts,
            latency_total / latency_count,
            total_cost / solved_task_runs if solved_task_runs else 0.0,
        )

    labels = list(metrics)
    success_rates = [metrics[label][0] for label in labels]
    latencies = [metrics[label][1] for label in labels]
    costs = [metrics[label][2] for label in labels]
    colors = ["#6b7280", "#1976d2", "#d97706"]
    fig, (cost_ax, success_ax, latency_ax) = plt.subplots(
        1, 3, figsize=(10.5, 3.8)
    )

    success_ax.bar(labels, success_rates, color=colors)
    success_ax.set_ylim(0, 105)
    success_ax.set_ylabel("Success rate (%)")
    success_ax.set_title("Success")
    for index, value in enumerate(success_rates):
        success_ax.text(index, value - 3, f"{value:.0f}%", ha="center", fontweight="bold")

    latency_ax.bar(labels, latencies, color=colors)
    latency_ax.set_ylabel("Mean latency (s)")
    latency_ax.set_title("Latency")
    for index, value in enumerate(latencies):
        latency_ax.text(index, value + 0.25, f"{value:.1f}", ha="center")

    cost_ax.bar(labels, costs, color=colors)
    cost_ax.set_ylabel("USD / successful task")
    cost_ax.set_title("Cost per successful task")
    for index, value in enumerate(costs):
        cost_ax.text(index, value + 0.25, f"${value:.2f}", ha="center")

    for ax in (success_ax, latency_ax, cost_ax):
        ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(RESULTS / "lever_comparison.png", dpi=160)
    plt.close(fig)


def main() -> None:
    trajectory_rows = read_csv(RESULTS / "cost_report_trajectories_task3.csv")
    suite_rows = read_csv(RESULTS / "cost_report_suites_task3.csv")
    generate_trajectory_charts(trajectory_rows)
    generate_comparison_chart(suite_rows)
    print(f"Generated PNG charts in {RESULTS}")


if __name__ == "__main__":
    main()
