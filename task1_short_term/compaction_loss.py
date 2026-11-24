"""What did a compaction lose, and did the agent need it?

For every compaction event in a P3 trajectory (runs/<run>/<task>/llm.jsonl) this pairs
  - the transcript the summarizer was given (the steps that were dropped),
  - the summary it wrote (and the notes file content that was re-injected),
  - the tool calls the agent made AFTER the compaction.

A "fact" here is a file the agent read or a directory it listed in a dropped step. It counts as
  KEPT   if its path or file name appears in the summary or notes afterwards,
  LOST   if it does not.
A lost file that the agent calls again after the compaction is NEEDED (the agent paid to get it back);
a lost file it never touches again was either not needed or silently needed (this script cannot tell).
A KEPT path only shows that the file is mentioned, not that its content survived: check the preview and
the summary text for that.

Usage:
  python task1_short_term/compaction_loss.py runs/<run>/<task>/llm.jsonl             # overview of all events
  python task1_short_term/compaction_loss.py runs/<run>/<task>/llm.jsonl --event 2   # detail of event 2
"""
import argparse
import json
import re
from pathlib import Path

START = "TRANSCRIPT TO COMPRESS (oldest first):\n"
END = "\n\nWrite the new summary"


def parse_log(path):
    pending, events, later_calls = None, [], []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        t = e.get("type")
        if t == "call" and e.get("tag") == "compaction":
            pending = e
        elif t == "compaction":
            events.append({"event": e, "call": pending, "pos": len(later_calls)})
            pending = None
        elif t == "call" and str(e.get("tag", "")).startswith("step"):
            step = int(e["tag"][4:])
            for tc in (e.get("response") or {}).get("tool_calls") or []:
                try:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                except Exception:
                    args = {}
                later_calls.append({"step": step, "name": tc["function"]["name"], "args": args})
    return events, later_calls


def parse_transcript(prompt):
    body = prompt.split(START, 1)[1].rsplit(END, 1)[0] if START in prompt else ""
    calls, results = {}, {}
    for line in body.split("\n"):
        m = re.match(r"\[step (\d+)\] (CALL|RESULT) (.*)$", line)
        if not m:
            continue
        step, kind, rest = int(m.group(1)), m.group(2), m.group(3)
        if kind == "CALL":
            name, _, args = rest.partition(" ")
            try:
                args = json.loads(args or "{}")
            except Exception:
                args = {}
            calls.setdefault(step, []).append((name, args))
        else:
            results.setdefault(step, []).append(rest)
    items = []
    for step in sorted(calls):
        for i, (name, args) in enumerate(calls[step]):
            res = results.get(step, [])
            items.append({"step": step, "name": name, "args": args, "result": res[i] if i < len(res) else ""})
    return items


def preview(result, n=110):
    try:
        out = json.loads(result)["output"]
        text = out.get("content") if isinstance(out, dict) else str(out)
    except Exception:
        text = result
    text = re.sub(r"\s+\d+ \| ", " ", str(text)).replace("\\n", " ")
    return re.sub(r"\s+", " ", text).strip()[:n]


def mentioned(key, haystack):
    base = key.rsplit("/", 1)[-1]
    return key in haystack or base in haystack or base.removesuffix(".py") in haystack


def analyse(ev, later_calls):
    e, call = ev["event"], ev["call"]
    prompt = call["messages"][1]["content"]
    kept_text = e.get("summary", "") + "\n" + e.get("notes", "")
    rows = []
    for it in parse_transcript(prompt):
        if it["name"] not in ("read_file", "list_files"):
            continue
        key = it["args"].get("path", "")
        if len(key) < 3:  # "." (list the root) matches any text; not a checkable fact
            continue
        again = next((c["step"] for c in later_calls[ev["pos"]:]
                      if c["name"] == it["name"] and c["args"].get("path") == key), None)
        rows.append({"step": it["step"], "tool": it["name"], "path": key, "kept": mentioned(key, kept_text),
                     "reread_at_step": again, "preview": preview(it["result"])})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("llm_jsonl")
    ap.add_argument("--event", type=int, help="1-based index of the compaction event to show in detail")
    a = ap.parse_args()
    events, later = parse_log(a.llm_jsonl)
    if not events:
        raise SystemExit("no compaction events in this log (is it a P3 run?)")
    result = Path(a.llm_jsonl).with_name("result.json")
    if result.exists():
        r = json.loads(result.read_text())
        print(f"task outcome: success={r.get('success')} stop={r.get('stop_reason')} "
              f"missing={r.get('check', {}).get('missing')}\n")

    if a.event is None:
        print("| # | at step | tokens before->after | dropped steps | files read/listed | lost | lost and re-read later |")
        print("|---|---|---|---|---|---|---|")
        for i, ev in enumerate(events, 1):
            rows = analyse(ev, later)
            lost = [x for x in rows if not x["kept"]]
            e = ev["event"]
            print(f"| {i} | {e['step']} | {e['tokens_before']}->{e['tokens_after']} | {len(e['dropped_steps'])} | "
                  f"{len(rows)} | {len(lost)} | {sum(x['reread_at_step'] is not None for x in lost)} |")
        print("\nPick an event with --event N to see which files were lost.")
        return

    ev = events[a.event - 1]
    e = ev["event"]
    print(f"event {a.event}: compaction at step {e['step']}, dropped steps {e['dropped_steps']}, "
          f"{e['tokens_before']} -> {e['tokens_after']} tokens, summary_valid={e['summary_valid']}\n")
    print("| step | tool | path | in summary/notes? | agent called it again at step | content preview |")
    print("|---|---|---|---|---|---|")
    for x in analyse(ev, later):
        print(f"| {x['step']} | {x['tool']} | {x['path']} | {'KEPT' if x['kept'] else 'LOST'} | "
              f"{x['reread_at_step'] if x['reread_at_step'] is not None else '-'} | {x['preview']} |")
    print("\nSUMMARY TEXT:\n" + e.get("summary", ""))


if __name__ == "__main__":
    main()