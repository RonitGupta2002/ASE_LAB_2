"""Run sequential Task 2 sequence suites and preserve their raw artifacts."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TASK_DIR = Path(__file__).resolve().parent
DEFAULT_OUT_DIR = TASK_DIR
MECHANISMS = ("m0", "m1", "m2")
EXTRA_MODULES = ",".join((
    "task2_long_term/no_memory.py",
    "task2_long_term/deterministic_memory.py",
    "task2_long_term/model_mediated_memory.py",
))


def _artifact_name(mechanism: str, mitigation: str, run_index: int, stamp: str) -> str:
    """Return a unique readable directory name for a mechanism/mode/run tuple."""
    return f"sequence_{mechanism}_{mitigation}_run{run_index:03d}_{stamp}"


def _run_one(mechanism: str, run_index: int, args, stamp: str) -> dict:
    label = _artifact_name(mechanism, args.mitigation, run_index, stamp)
    logs_root = args.out_dir / "logs"
    run_root = logs_root / label
    run_root.mkdir(parents=True, exist_ok=False)
    runner_results = args.out_dir / "results" / f"runner_{label}.json"
    command = [
        sys.executable, "-m", "mini_agent.runner", "sequence",
        "--memory", mechanism,
        "--runs", "1",
        "--model", args.model,
        "--extra-modules", EXTRA_MODULES,
        "--run-dir", str(run_root),
        "--out", str(runner_results),
        "--memory-options", json.dumps({"mitigation": args.mitigation}),
    ]
    command.extend(("--cache-mode", "off" if args.no_cache else "read_write"))
    env = os.environ.copy()
    env["TASK2_MITIGATION"] = args.mitigation
    completed = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)
    (run_root / "runner.stdout.txt").write_text(completed.stdout, encoding="utf-8")
    (run_root / "runner.stderr.txt").write_text(completed.stderr, encoding="utf-8")
    print(completed.stdout, end="")
    if completed.stderr:
        print(completed.stderr, file=sys.stderr, end="")

    run_dirs = sorted(path for path in run_root.glob("sequence_full_replay_*") if path.is_dir())
    dump_rel = None
    if mechanism in {"m1", "m2"} and run_dirs:
        source_dump = run_dirs[-1] / "memory_dump.json"
        if source_dump.is_file():
            dump_dir = args.out_dir / "memory_dump"
            dump_dir.mkdir(parents=True, exist_ok=True)
            dump_path = dump_dir / f"{label}.json"
            shutil.copy2(source_dump, dump_path)
            dump_rel = dump_path.relative_to(args.out_dir).as_posix()

    result = {
        "mechanism": mechanism,
        "mitigation": args.mitigation,
        "run_index": run_index,
        "model": args.model,
        "returncode": completed.returncode,
        "command": command,
        "runner_results": runner_results.relative_to(args.out_dir).as_posix(),
        "logs": run_root.relative_to(args.out_dir).as_posix(),
        "run_directories": [path.relative_to(args.out_dir).as_posix() for path in run_dirs],
        "memory_dump": dump_rel,
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mechanisms", default="m0,m1,m2",
                        help="comma-separated memory backends (default: m0,m1,m2)")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--model", default="openai.gpt-6-luna")
    parser.add_argument("--mitigation", choices=("off", "on"), default="off")
    parser.add_argument("--no-cache", action="store_true",
                        help="disable the disk cache using mini_agent.runner --cache-mode off")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    mechanisms = [item.strip().lower() for item in args.mechanisms.split(",") if item.strip()]
    if not mechanisms or any(item not in MECHANISMS for item in mechanisms):
        parser.error(f"--mechanisms must be a comma-separated subset of {','.join(MECHANISMS)}")
    args.out_dir = args.out_dir.expanduser().resolve()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    (args.out_dir / "logs").mkdir(parents=True, exist_ok=True)
    (args.out_dir / "results").mkdir(parents=True, exist_ok=True)
    (args.out_dir / "memory_dump").mkdir(parents=True, exist_ok=True)
    manifest = {
        "created": stamp,
        "suite": "sequence",
        "tasks": 6,
        "runs_per_mechanism": args.runs,
        "mechanisms": mechanisms,
        "model": args.model,
        "mitigation": args.mitigation,
        "cache_mode": "off" if args.no_cache else "read_write",
        "cache_disabled": args.no_cache,
        "runs": [],
    }
    for mechanism in mechanisms:
        for run_index in range(1, args.runs + 1):
            print(f"\n=== {mechanism} ({args.mitigation}, run {run_index}/{args.runs}) ===", flush=True)
            manifest["runs"].append(_run_one(mechanism, run_index, args, stamp))
    manifest_path = args.out_dir / "results" / f"eval_manifest_{stamp}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nEvaluation manifest: {manifest_path}")
    return 1 if any(item["returncode"] for item in manifest["runs"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
