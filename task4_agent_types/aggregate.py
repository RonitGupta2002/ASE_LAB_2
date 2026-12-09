import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path


def pass_at_k(rows):
    """Return the fraction of distinct tasks solved in at least one run."""
    task_ids = {row["task_id"] for row in rows}
    if not task_ids:
        return 0.0
    solved = {row["task_id"] for row in rows if row["success"]}
    return len(solved) / len(task_ids)


def _row_cost(logs_root, result_stem, row):
    log_path = (
        logs_root
        / f"{result_stem}_run{row['run']}"
        / str(row["task_id"])
        / "llm.jsonl"
    )
    total = 0.0
    if not log_path.exists():
        print(f'Warning: log file not found: {log_path}', file=sys.stderr)
        return total
    with log_path.open(encoding="utf-8") as log_file:
        for line in log_file:
            entry = json.loads(line)
            if entry.get("type") == "call":
                usage = entry.get("usage") or {}
                total += usage.get("cost_usd") or 0
    return total


def _load_feedback(repo_root):
    tasks_path = repo_root / "environment" / "suites" / "bench" / "tasks.json"
    with tasks_path.open(encoding="utf-8") as tasks_file:
        tasks = json.load(tasks_file)
    return {task["id"]: task["feedback"] for task in tasks}


def aggregate(result_paths, logs_override=None):
    repo_root = Path(__file__).resolve().parent.parent
    feedback_by_task = _load_feedback(repo_root)
    groups = defaultdict(lambda: {"rows": [], "runs": 0})

    for result_path in result_paths:
        result_path = Path(result_path)
        with result_path.open(encoding="utf-8") as results_file:
            result_data = json.load(results_file)
        config = result_data["config"]
        logs_root = Path(logs_override) if logs_override else Path(config["run_dir"])
        result_stem = result_path.stem
        for row in result_data["rows"]:
            loop, model = row["loop"], row["model"]
            group = groups[(loop, model)]
            group["rows"].append(
                {
                    **row,
                    "_cost_usd": _row_cost(logs_root, result_stem, row),
                    "_feedback": feedback_by_task.get(row["task_id"], "unknown"),
                }
            )
        for key in {(row["loop"], row["model"]) for row in result_data["rows"]}:
            groups[key]["runs"] += config["runs"]

    summaries = []
    for (loop, model), group in sorted(groups.items()):
        rows = group["rows"]
        row_count = len(rows)
        successes = sum(bool(row["success"]) for row in rows)
        feedback_counts = defaultdict(lambda: [0, 0])
        for row in rows:
            counts = feedback_counts[row["_feedback"]]
            counts[0] += 1
            counts[1] += bool(row["success"])

        summary = {
            "loop": loop,
            "model": model,
            "runs": group["runs"],
            "rows": row_count,
            "successes": successes,
            "pass@1": successes / row_count if row_count else 0.0,
            "pass@k": pass_at_k(rows),
            "success_rate_by_feedback": {
                feedback: count[1] / count[0]
                for feedback, count in sorted(feedback_counts.items())
            },
            "mean_prompt_tokens": _mean(rows, "prompt_tokens"),
            "mean_completion_tokens": _mean(rows, "completion_tokens"),
            "mean_steps": _mean(rows, "steps"),
            "mean_wall_clock_s": _mean(rows, "wall_clock_s"),
            "total_cost_usd": sum(row["_cost_usd"] for row in rows),
            "cost_per_successful_task_usd": (
                sum(row["_cost_usd"] for row in rows) / successes
                if successes
                else None
            ),
        }

        if loop == "reflexion":
            attempt_counts = {1: 0, 2: 0, 3: 0, None: 0}
            out_of_budget = 0
            self_correction = 0
            for row in rows:
                stats = row.get("loop_stats") or {}
                solved_on_attempt = stats.get("solved_on_attempt")
                if solved_on_attempt not in attempt_counts:
                    solved_on_attempt = None
                attempt_counts[solved_on_attempt] += 1
                if row["success"] and solved_on_attempt is not None and solved_on_attempt >= 2:
                    attempts = stats.get("attempts") or []
                    if attempts and attempts[0].get("stop_reason") == "max_steps":
                        out_of_budget += 1
                    else:
                        self_correction += 1
            summary["rows_by_solved_on_attempt"] = {
                str(attempt): count for attempt, count in attempt_counts.items()
            }
            summary["successful_later_attempt_classification"] = {
                "out_of_budget": out_of_budget,
                "self_correction": self_correction,
            }

        summaries.append(summary)
    return summaries


def _mean(rows, field):
    return sum(row.get(field) or 0 for row in rows) / len(rows) if rows else 0.0


def _print_table(summaries):
    headers = ("LOOP", "MODEL", "RUNS", "ROWS", "SUCCESSES", "PASS@1", "PASS@K", "COST USD")
    table_rows = [
        (
            item["loop"],
            item["model"],
            str(item["runs"]),
            str(item["rows"]),
            str(item["successes"]),
            f"{item['pass@1']:.3f}",
            f"{item['pass@k']:.3f}",
            f"{item['total_cost_usd']:.6f}",
        )
        for item in summaries
    ]
    widths = [max(len(headers[i]), *(len(row[i]) for row in table_rows)) for i in range(len(headers))] if table_rows else [len(header) for header in headers]
    print("  ".join(header.ljust(widths[i]) for i, header in enumerate(headers)))
    print("  ".join("-" * width for width in widths))
    for row in table_rows:
        print("  ".join(value.ljust(widths[i]) for i, value in enumerate(row)))


def _selftest():
    rows = [
        {"task_id": "a", "success": True},
        {"task_id": "a", "success": False},
        {"task_id": "b", "success": False},
    ]
    assert sum(row["success"] for row in rows) / len(rows) == 1 / 3
    assert pass_at_k(rows) == 1 / 2
    print("Self-test passed: pass@1=0.333, pass@k=0.500")


def main():
    parser = argparse.ArgumentParser(description="Aggregate benchmark result files.")
    parser.add_argument("results", nargs="*", help="One or more results JSON files")
    parser.add_argument("--logs", help="Override the logs root directory")
    parser.add_argument("--out", help="Output path prefix for .csv and .json files")
    parser.add_argument("--selftest", action="store_true", help="Run the small assertion self-check")
    args = parser.parse_args()

    if args.selftest:
        _selftest()
        return
    if not args.results:
        parser.error("provide one or more results files, or use --selftest")

    summaries = aggregate(args.results, args.logs)
    _print_table(summaries)
    if args.out:
        prefix = str(args.out)
        json_path = Path(prefix + ".json")
        csv_path = Path(prefix + ".csv")
        with json_path.open("w", encoding="utf-8") as output_file:
            json.dump(summaries, output_file, indent=2)
            output_file.write("\n")
        csv_fields = [
            "loop",
            "model",
            "runs",
            "rows",
            "successes",
            "pass@1",
            "pass@k",
            "success_rate_by_feedback",
            "mean_prompt_tokens",
            "mean_completion_tokens",
            "mean_steps",
            "mean_wall_clock_s",
            "total_cost_usd",
            "cost_per_successful_task_usd",
            "rows_by_solved_on_attempt",
            "successful_later_attempt_classification",
        ]
        with csv_path.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.DictWriter(output_file, fieldnames=csv_fields)
            writer.writeheader()
            for summary in summaries:
                writer.writerow(
                    {
                        key: json.dumps(value, sort_keys=True)
                        if isinstance(value, dict)
                        else value
                        for key, value in summary.items()
                    }
                )


if __name__ == "__main__":
    main()
