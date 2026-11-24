"""Aggregate explore results (results/<label>_<time>.json written by the runner) into the Task 1 table.

Usage:
  python task1_short_term/aggregate_results.py results/explore_full_replay_*_224201.json results/explore_... \
      --out task1_short_term/results/task1_summary

One input file = one policy evaluated with --runs N. Per policy it reports (all numbers from the rows):
  pass@1   share of all trajectories that succeeded (= success rate averaged over the runs)
  pass@N   share of the questions solved in at least one of the N runs (N = number of runs in the file)
  prompt / completion tokens per trajectory (as billed by the gateway; for P3 they include the summary calls)
  steps, wall-clock seconds per trajectory, number of compactions per trajectory
  peak context: the largest request per trajectory, as counted locally. For a trajectory that stopped with
  context_limit this is the size of the request that did NOT fit, so it can be above the window; the table gives
  the peak over all trajectories and over those that did not hit the limit.
  tokens per success: total tokens of all trajectories / number of successful ones (failed attempts count)
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def load(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return d["config"], d["rows"]


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def label_of(cfg):
    opts = cfg.get("policy_options") or "{}"
    return cfg["policy"] + ("" if opts in ("{}", "") else f" {opts}")


def warnings(cfg, rows):
    w = []
    if str(cfg.get("model", "")).startswith("fake"):
        w.append("model is fake: not a measurement")
    if cfg.get("cache_mode") != "off":
        w.append(f"cache_mode is {cfg.get('cache_mode')!r}, not 'off'")
    if cfg.get("context_limit") != 8000:
        w.append(f"context_limit is {cfg.get('context_limit')}, not 8000")
    if cfg.get("runs", 0) < 3:
        w.append(f"only {cfg.get('runs')} run(s), the lab asks for at least 3")
    if cfg.get("limit") or cfg.get("tasks"):
        w.append("subset of questions (--limit/--tasks)")
    return w


def summarise(cfg, rows):
    runs = sorted({r["run"] for r in rows})
    questions = sorted({r["task_id"] for r in rows})
    ok = [r for r in rows if r["success"]]
    by_q = defaultdict(list)
    for r in rows:
        by_q[r["task_id"]].append(r)
    solved_any = [q for q in questions if any(r["success"] for r in by_q[q])]
    fit = [r["peak_context_tokens"] for r in rows if r["stop_reason"] != "context_limit"]
    total_tokens = sum(r["prompt_tokens"] + r["completion_tokens"] for r in rows)
    return {
        "policy": label_of(cfg), "runs": len(runs), "questions": len(questions), "trajectories": len(rows),
        "pass@1": len(ok) / len(rows), f"pass@{len(runs)}": len(solved_any) / len(questions),
        "prompt_tokens": mean(r["prompt_tokens"] for r in rows),
        "completion_tokens": mean(r["completion_tokens"] for r in rows),
        "total_tokens": mean(r["prompt_tokens"] + r["completion_tokens"] for r in rows),
        "tokens_per_success": total_tokens / len(ok) if ok else float("nan"),
        "steps": mean(r["steps"] for r in rows),
        "wall_clock_s": mean(r["wall_clock_s"] for r in rows),
        "peak_ctx_max_all": max(r["peak_context_tokens"] for r in rows),
        "peak_ctx_max_fit": max(fit) if fit else float("nan"),
        "peak_ctx_mean": mean(r["peak_context_tokens"] for r in rows),
        "compactions": mean((r.get("policy_stats") or {}).get("compactions", 0) for r in rows),
        "stops": dict(Counter(r["stop_reason"] for r in rows)),
        "per_question": {q: f"{sum(r['success'] for r in by_q[q])}/{len(by_q[q])}" for q in questions},
        "per_question_tokens": {q: round(mean(r['prompt_tokens'] + r['completion_tokens'] for r in by_q[q]))
                                for q in questions},
        "_k": len(runs),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", help="prefix for <out>.csv and <out>.json")
    a = ap.parse_args()

    summaries = []
    for f in a.files:
        cfg, rows = load(f)
        for w in warnings(cfg, rows):
            print(f"WARNING {Path(f).name}: {w}")
        s = summarise(cfg, rows)
        s["file"] = Path(f).name
        summaries.append(s)

    k = summaries[0]["_k"]
    cols = ["policy", "runs", "pass@1", f"pass@{k}", "prompt_tokens", "completion_tokens", "tokens_per_success",
            "steps", "wall_clock_s", "peak_ctx_max_all", "peak_ctx_max_fit", "compactions"]
    print("\n| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
    for s in summaries:
        cells = []
        for c in cols:
            v = s.get(c if c != f"pass@{k}" else f"pass@{s['_k']}")
            cells.append(f"{v:.3f}" if isinstance(v, float) and c.startswith("pass") else
                         f"{v:.1f}" if isinstance(v, float) else str(v))
        print("| " + " | ".join(cells) + " |")

    questions = list(summaries[0]["per_question"])
    print("\nSuccesses per question (runs solved / runs):")
    print("| question | " + " | ".join(s["policy"] for s in summaries) + " |\n|" + "---|" * (len(summaries) + 1))
    for q in questions:
        print(f"| {q} | " + " | ".join(f"{s['per_question'].get(q, '-')} ({s['per_question_tokens'].get(q, '-')} tok)"
                                         for s in summaries) + " |")
    print("\nStop reasons:")
    for s in summaries:
        print(f"  {s['policy']}: {s['stops']}")

    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        flat = [{c: (s.get(c) if c != f"pass@{k}" else s.get(f"pass@{s['_k']}")) for c in cols} | {"file": s["file"]}
                for s in summaries]
        with open(out.with_suffix(".csv"), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(flat[0]))
            w.writeheader()
            w.writerows(flat)
        out.with_suffix(".json").write_text(json.dumps([{kk: vv for kk, vv in s.items() if kk != "_k"}
                                                        for s in summaries], indent=2), encoding="utf-8")
        print(f"\nwrote {out.with_suffix('.csv')} and {out.with_suffix('.json')}")


if __name__ == "__main__":
    main()