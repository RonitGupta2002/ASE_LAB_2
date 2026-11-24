# """Context budget breakdown for one task directory (runs/<label>_runN/<task>/llm.jsonl).

# For every call (and for a refused call, i.e. the one that hit the context limit) it splits the
# context into: system prompt, tool schemas, memory/summary/notes, tool observations, history
# (assistant messages incl. their tool calls) and the task prompt.

# Notes: an observation that answers a `notes_read` call counts as "notes", not as "observation".
# Token counts are the local tiktoken estimates from the log (the same ones the 8000 window uses).

# Usage:
#   python task1_short_term/budget_breakdown.py runs/<run>/<task>/llm.jsonl            # every call
#   python task1_short_term/budget_breakdown.py runs/<run>/<task>/llm.jsonl --first-last
#   ... --csv out.csv
# """
# import argparse, csv, json, sys
# from pathlib import Path

# COLS = ["system", "tools", "task", "memory_summary", "notes", "observation", "history"]


# def notes_call_ids(messages):
#     ids = set()
#     for m in messages:
#         for tc in m.get("tool_calls") or []:
#             if tc["function"]["name"] in ("notes_read", "notes_write"):
#                 ids.add(tc["id"])
#     return ids


# def breakdown(entry):
#     """entry: one 'call' or 'refused' line of llm.jsonl -> dict of tokens per component."""
#     row = dict.fromkeys(COLS, 0)
#     row["tools"] = entry.get("tools_tokens", 0)
#     mt = entry["message_tokens"]
#     msgs = entry.get("messages") or []
#     nids = notes_call_ids(msgs) if msgs else set()
#     for i, m in enumerate(mt):
#         kind, tok = m.get("kind", ""), m.get("tokens", 0)
#         tcid = msgs[i].get("tool_call_id") if i < len(msgs) else None
#         if kind == "system":
#             row["system"] += tok
#         elif kind == "task":
#             row["task"] += tok
#         elif kind in ("memory", "summary"):
#             row["memory_summary"] += tok
#         elif kind == "observation":
#             row["notes" if tcid in nids else "observation"] += tok
#         else:  # assistant (thoughts + tool calls)
#             row["history"] += tok
#     row["total"] = sum(row[c] for c in COLS)
#     return row


# def load(path):
#     rows = []
#     for line in Path(path).read_text(encoding="utf-8").splitlines():
#         e = json.loads(line)
#         if e.get("type") in ("call", "refused") and "message_tokens" in e:
#             b = breakdown(e)
#             b.update(tag=e.get("tag"), type=e["type"],
#                      billed_prompt=(e.get("usage") or {}).get("prompt_tokens"))
#             rows.append(b)
#     return rows


# def main():
#     ap = argparse.ArgumentParser()
#     ap.add_argument("llm_jsonl")
#     ap.add_argument("--first-last", action="store_true", help="only first and last call")
#     ap.add_argument("--csv")
#     a = ap.parse_args()
#     rows = load(a.llm_jsonl)
#     if not rows:
#         sys.exit("no calls found")
#     if a.first_last:
#         rows = [rows[0], rows[-1]]
#     head = ["tag", "type"] + COLS + ["total", "billed_prompt"]
#     print("  ".join(f"{h:>14}" for h in head))
#     for r in rows:
#         print("  ".join(f"{str(r.get(h, '')):>14}" for h in head))
#     if a.csv:
#         with open(a.csv, "w", newline="") as f:
#             w = csv.DictWriter(f, fieldnames=head)
#             w.writeheader()
#             for r in rows:
#                 w.writerow({h: r.get(h, "") for h in head})


# if __name__ == "__main__":
#     main()

"""Context budget breakdown for one task directory (runs/<label>_runN/<task>/llm.jsonl).

For every call (and for a refused call, i.e. the one that hit the context limit) it splits the
context into: system prompt, tool schemas, memory/summary/notes, tool observations, history
(assistant messages incl. their tool calls) and the task prompt.

Notes: an observation that answers a `notes_read` call counts as "notes", not as "observation".
Token counts are the local tiktoken estimates from the log (the same ones the 8000 window uses).

Usage:
  python task1_short_term/budget_breakdown.py runs/<run>/<task>/llm.jsonl            # every call
  python task1_short_term/budget_breakdown.py runs/<run>/<task>/llm.jsonl --first-last
  ... --csv out.csv
"""
import argparse, csv, json, sys
from pathlib import Path

COLS = ["system", "tools", "task", "memory_summary", "notes", "observation", "history"]


def notes_call_ids(messages):
    ids = set()
    for m in messages:
        for tc in m.get("tool_calls") or []:
            if tc["function"]["name"] in ("notes_read", "notes_write"):
                ids.add(tc["id"])
    return ids


def breakdown(entry):
    """entry: one 'call' or 'refused' line of llm.jsonl -> dict of tokens per component."""
    row = dict.fromkeys(COLS, 0)
    row["tools"] = entry.get("tools_tokens", 0)
    mt = entry["message_tokens"]
    msgs = entry.get("messages") or []
    nids = notes_call_ids(msgs) if msgs else set()
    for i, m in enumerate(mt):
        kind, tok = m.get("kind", ""), m.get("tokens", 0)
        tcid = msgs[i].get("tool_call_id") if i < len(msgs) else None
        if kind == "system":
            row["system"] += tok
        elif kind == "task":
            row["task"] += tok
        elif kind in ("memory", "summary"):
            row["memory_summary"] += tok
        elif kind == "observation":
            row["notes" if tcid in nids else "observation"] += tok
        else:  # assistant (thoughts + tool calls)
            row["history"] += tok
    row["total"] = sum(row[c] for c in COLS)
    return row


def load(path, include_compaction=False):
    """Agent calls only. The model call that writes a compaction summary (tag "compaction") is a side call,
    not a step of the agent's context, so it is skipped unless include_compaction is set."""
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e.get("tag") == "compaction" and not include_compaction:
            continue
        if e.get("type") in ("call", "refused") and "message_tokens" in e:
            b = breakdown(e)
            b.update(tag=e.get("tag"), type=e["type"],
                     billed_prompt=(e.get("usage") or {}).get("prompt_tokens"))
            rows.append(b)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("llm_jsonl")
    ap.add_argument("--first-last", action="store_true", help="only first and last call")
    ap.add_argument("--csv")
    ap.add_argument("--include-compaction", action="store_true", help="also list the summary calls of P3")
    a = ap.parse_args()
    rows = load(a.llm_jsonl, a.include_compaction)
    if not rows:
        sys.exit("no calls found")
    if a.first_last:
        rows = [rows[0], rows[-1]]
    head = ["tag", "type"] + COLS + ["total", "billed_prompt"]
    print("  ".join(f"{h:>14}" for h in head))
    for r in rows:
        print("  ".join(f"{str(r.get(h, '')):>14}" for h in head))
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=head)
            w.writeheader()
            for r in rows:
                w.writerow({h: r.get(h, "") for h in head})


if __name__ == "__main__":
    main()