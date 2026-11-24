"""Task 1 context policies (P1 sliding window, P2 observation shaping, P3 compaction + scratchpad, P3b compaction_notes).

Run with:
  uv run python -m mini_agent.runner explore --policy sliding_window \
      --policy-options '{"keep_last": 6, "window_tokens": 4500}' --extra-modules task1_short_term/policies.py --cache-mode off
  uv run python -m mini_agent.runner explore --policy obs_shaping \
      --policy-options '{"max_chars": 2000}' --extra-modules task1_short_term/policies.py --cache-mode off

  uv run python -m mini_agent.runner explore --policy compaction \
      --policy-options '{"threshold": 6000}' --extra-modules task1_short_term/policies.py --cache-mode off

P1 and P2 return a new list for the call and never modify `messages`, so the full history stays
intact (only compaction, P3, rewrites it for good).
"""

from __future__ import annotations

import json
import re
from dataclasses import replace

from mini_agent.policies import POLICIES, ContextPolicy, Message

HEAD_KINDS = {"system", "memory", "task", "summary"}


def _call_index(messages: list[Message]) -> dict[str, tuple[str, dict]]:
    """tool_call_id -> (tool name, arguments), so an observation knows which tool produced it."""
    index = {}
    for m in messages:
        for call in m.tool_calls or []:
            try:
                args = json.loads(call["function"]["arguments"] or "{}")
            except Exception:
                args = {}
            index[call["id"]] = (call["function"]["name"], args if isinstance(args, dict) else {})
    return index


def _describe(name: str, args: dict) -> str:
    key = args.get("path") or args.get("pattern") or args.get("command") or ""
    if name == "read_file" and args.get("start_line"):
        key = f"{key}:{args['start_line']}"
    return f"{name}({str(key)[:60]})"


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n...[+{len(text) - limit} chars cut]"


# ---------------------------------------------------------------------------------------- P1


class SlidingWindow(ContextPolicy):
    """P1: system prompt, memory, task + the newest steps that fit `window_tokens` (at most `keep_last`).

    Cuts along step boundaries (an assistant message stays with its tool results); the newest step is
    always kept. Says what it
    dropped: how many steps, and (index=True) a one-line list of the tool calls that were made in them,
    but not their results. notes_hint=True additionally tells the agent about its notes file; it is off
    by default so that P1 is not mixed with the scratchpad idea of P3.
    """

    name = "sliding_window"

    def __init__(self, ctx, keep_last: int = 6, window_tokens: int | None = 4500, index: bool = True,
                 max_index: int = 25, notes_hint: bool = False, **options) -> None:
        super().__init__(ctx, **options)
        self.keep_last, self.window_tokens = keep_last, window_tokens
        self.index, self.max_index, self.notes_hint = index, max_index, notes_hint
        self.calls_with_drop = 0
        self.max_dropped_steps = 0
        self.kept_steps_last = 0

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        size: dict[int, int] = {}
        for m in messages:
            if m.step and m.kind in ("assistant", "observation"):
                size[m.step] = size.get(m.step, 0) + m.tokens
        steps = sorted(size)
        # newest steps first; stop at keep_last steps or when the token budget is used up,
        # but always keep the newest step (a window counted in steps alone can overflow: one step
        # with many parallel reads can be thousands of tokens)
        chosen, used = [], 0
        for st in reversed(steps):
            if chosen and (len(chosen) >= self.keep_last
                           or (self.window_tokens and used + size[st] > self.window_tokens)):
                break
            chosen.append(st)
            used += size[st]
        self.kept_steps_last = len(chosen)
        if len(chosen) == len(steps):
            return list(messages)
        cutoff = min(chosen)
        head = [m for m in messages if m.kind in HEAD_KINDS]
        body = [m for m in messages if m.kind not in HEAD_KINDS]
        window = [m for m in body if m.step >= cutoff]
        dropped = [m for m in body if m.step < cutoff]
        n_dropped = len({m.step for m in dropped if m.step})
        self.calls_with_drop += 1
        self.max_dropped_steps = max(self.max_dropped_steps, n_dropped)

        text = (f"[Context note: the {n_dropped} oldest steps of this task were removed from the conversation "
                f"to save space; their tool results are gone.")
        if self.index:
            calls = _call_index(dropped)
            done = [_describe(*calls[c["id"]]) for m in dropped for c in (m.tool_calls or []) if c["id"] in calls]
            shown = done[-self.max_index:]
            text += (f" Tool calls you made in them ({len(done)}"
                     f"{', last ' + str(len(shown)) if len(shown) < len(done) else ''}): " + "; ".join(shown) + ".")
        if self.notes_hint:
            text += " Your notes file is unaffected: use notes_write / notes_read for facts you must keep."
        text += " Re-read anything you still need.]"
        note = Message(role="user", content=text, kind="summary")
        return head + [note] + window

    def stats(self) -> dict:
        return {"policy": self.name, "keep_last": self.keep_last, "window_tokens": self.window_tokens,
                "index": self.index, "calls_with_drop": self.calls_with_drop,
                "max_dropped_steps": self.max_dropped_steps, "kept_steps_last_call": self.kept_steps_last}


# ---------------------------------------------------------------------------------------- P2

_LINE = re.compile(r"^\s*(\d+) \| ?(.*)$")


class ObservationShaping(ContextPolicy):
    """P2: keep every step, but shrink what the tools returned.

    - drop the JSON wrapper ({"ok": true, "output": ...}); structured plain text per tool
    - list_files: grouped by directory (the directory prefix is written once)
    - read_file: compact "n|text" lines; a range that was already shown earlier in the conversation is
      replaced by a one-line pointer (valid because the earlier observation is still in the context)
    - search_code: long matches cut at 160 chars, at most `max_matches`
    - every observation capped at `max_chars` characters, with a note of what was cut

    The shaping is recomputed from the unmodified history at every call, so it is deterministic and the
    prefix of the prompt stays stable between calls.
    """

    name = "obs_shaping"

    def __init__(self, ctx, max_chars: int = 2000, max_matches: int = 30, dedupe: bool = True,
                 old_chars: int | None = None, **options) -> None:
        super().__init__(ctx, **options)
        self.max_chars, self.max_matches, self.dedupe, self.old_chars = max_chars, max_matches, dedupe, old_chars
        self._last = {"shaped": 0, "deduped": 0, "chars_before": 0, "chars_after": 0}

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        calls = _call_index(messages)
        latest = max((m.step for m in messages if m.kind == "observation"), default=0)
        seen: dict[tuple[str, int], int] = {}
        out, s = [], {"shaped": 0, "deduped": 0, "chars_before": 0, "chars_after": 0}
        for m in messages:
            if m.kind != "observation" or not m.tool_call_id or m.tool_call_id not in calls:
                out.append(m)
                continue
            name, args = calls[m.tool_call_id]
            new = self._shape(name, args, m.content or "", seen, m.step, s)
            if self.old_chars and m.step < latest:  # optional variant: older results shrink further (lossy)
                new = _cut(new, self.old_chars)
            s["shaped"] += 1
            s["chars_before"] += len(m.content or "")
            s["chars_after"] += len(new)
            out.append(replace(m, content=new))
        self._last = s
        return out

    # ------------------------------------------------------------------ per tool
    def _shape(self, name, args, content, seen, step, s) -> str:
        try:
            data = json.loads(content)
        except Exception:
            return _cut(content, self.max_chars)
        if not isinstance(data, dict) or not data.get("ok"):
            return _cut("ERROR: " + str(data.get("error") if isinstance(data, dict) else content), self.max_chars)
        o = data.get("output")
        suffix = " [tool output was truncated]" if data.get("truncated") else ""
        if name == "list_files" and isinstance(o, dict):
            groups: dict[str, list[str]] = {}
            for f in o.get("files", []):
                d, _, base = f.rpartition("/")
                groups.setdefault(d or ".", []).append(base)
            body = "\n".join(f"{d}/: {' '.join(names)}" for d, names in groups.items())
            return _cut(f"{o.get('count')} files\n{body}", self.max_chars) + suffix
        if name == "read_file" and isinstance(o, dict):
            return self._shape_read(o, seen, step, s) + suffix
        if name == "search_code" and isinstance(o, dict):
            ms = [x if len(x) <= 160 else x[:160] + "…" for x in o.get("matches", [])[:self.max_matches]]
            total = o.get("total_matches", len(ms))
            head = f"{total} matches" + (f", first {len(ms)} shown" if total > len(ms) else "")
            return _cut(head + "\n" + "\n".join(ms), self.max_chars)
        if name == "run_command" and isinstance(o, dict):
            return _cut(f"exit {o.get('exit_code')}\n{o.get('output', '')}", self.max_chars)
        if name == "notes_read" and isinstance(o, dict):
            return _cut(str(o.get("notes", "")), self.max_chars)
        return _cut(json.dumps(o, ensure_ascii=False, separators=(",", ":")), self.max_chars)

    def _shape_read(self, o: dict, seen, step, s) -> str:
        path = o.get("path", "?")
        parsed = [m.groups() for m in (_LINE.match(x) for x in str(o.get("content", "")).split("\n")) if m]
        lines, size = [], 0
        for num, text in parsed:
            row = f"{num}|{text}"
            if size + len(row) > self.max_chars and lines:
                break
            lines.append((int(num), row))
            size += len(row) + 1
        if not lines:
            return f"{path}: (empty range)"
        a, b = lines[0][0], lines[-1][0]
        if self.dedupe and all((path, n) in seen for n, _ in lines):
            s["deduped"] += 1
            return (f"[{path} lines {a}-{b}: identical to what you already read at step "
                    f"{seen[(path, a)]}; not repeated]")
        for n, _ in lines:
            seen.setdefault((path, n), step)
        text = f"{path} lines {a}-{b}\n" + "\n".join(r for _, r in lines)
        if len(lines) < len(parsed):
            text += f"\n...[cut: {len(parsed) - len(lines)} more lines returned by the tool; read_file start_line={b + 1}]"
        elif o.get("note"):
            text += f"\n...[file continues: read_file start_line={b + 1}]"
        return text

    def stats(self) -> dict:
        return {"policy": self.name, "max_chars": self.max_chars, "dedupe": self.dedupe,
                "old_chars": self.old_chars, **self._last}



# ---------------------------------------------------------------------------------------- P3

NOTES_INSTRUCTION = (
    "[Working notes] You have a notes file: notes_write replaces its whole content, notes_read reads it. "
    "Your conversation is compacted from time to time: older tool results are replaced by a summary, "
    "but the notes file is never touched. Keep it current with what you must not lose: exact names, "
    "paths and values found so far, which files or directories you already checked, and what is still open. "
    "Always rewrite the complete file (read it first if unsure what it holds)."
)

SUMMARY_SYSTEM = ("You compress the working history of a software-engineering agent so that the agent can "
                  "continue its task from your summary alone. Never call tools.")

SUMMARY_FORMAT = """Write the new summary with exactly these three sections:

STATE: what has been established so far. Keep EXACT identifiers (file paths, function and config names, values,
line numbers) for everything that could be part of the final answer, and say which files or directories were
already fully checked.
NEXT STEPS: the concrete actions still needed, in order.
LEARNINGS: what worked or failed, conventions of this repository, what must not be repeated or re-read.

Be complete about facts and short about everything else (at most about 350 words)."""


class Compaction(ContextPolicy):
    """P3: above a token threshold the model summarises the history; the old steps are dropped for good.

    - Trigger: tokens of the messages (without tool schemas) >= `threshold`. The newest `keep_recent` steps
      stay verbatim, because the model has not looked at their results yet; everything older is replaced by
      one summary message (STATE / NEXT STEPS / LEARNINGS). A previous summary is folded into the new one.
    - Scratchpad: an instruction tells the agent about its notes file. At every compaction the policy re-reads
      the file and puts its content into the summary message. If the file is still empty (the agent never wrote
      to it), `seed_notes` writes the summary into it, and refreshes that copy at every later compaction as long
      as the agent has not edited the file; the agent's own notes are never overwritten.
    - If the summary call fails or lacks a required section, a deterministic fallback (list of tool calls made)
      is appended, so the run never loses its history silently. Every compaction is logged to llm.jsonl as
      {"type": "compaction", ...} with the summary text, which is the material for the "what was lost" analysis.
    """

    name = "compaction"

    def __init__(self, ctx, threshold: int = 6000, keep_recent: int = 1, min_old_tokens: int = 800,
                 obs_chars: int = 4000, notes_chars: int = 1500, notes_instruction: bool = True,
                 seed_notes: bool = True, **options) -> None:
        super().__init__(ctx, **options)
        self.threshold, self.keep_recent, self.min_old_tokens = threshold, keep_recent, min_old_tokens
        self.obs_chars, self.notes_chars = obs_chars, notes_chars
        self.notes_instruction, self.seed_notes = notes_instruction, seed_notes
        self._instruction_added = False
        self._seed_text = ""  # what the policy itself last wrote into the notes file ("" = nothing yet)
        self.events: list[dict] = []

    # ------------------------------------------------------------------ main seam
    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        if self.notes_instruction and not self._instruction_added:
            last_task = max((i for i, m in enumerate(messages) if m.kind == "task"), default=len(messages) - 1)
            messages.insert(last_task + 1, Message(role="user", content=NOTES_INSTRUCTION, kind="memory"))
            self._instruction_added = True
        if sum(m.tokens for m in messages) >= self.threshold:
            self._compact(messages, step)
        return list(messages)

    # ------------------------------------------------------------------ compaction
    def _compact(self, messages: list[Message], step: int) -> None:
        steps = sorted({m.step for m in messages if m.step and m.kind in ("assistant", "observation")})
        if len(steps) <= self.keep_recent:
            return  # nothing old enough to compress
        cutoff = steps[-self.keep_recent] if self.keep_recent else steps[-1] + 1
        head = [m for m in messages if m.kind in ("system", "memory", "task")]
        old_summary = next((m for m in reversed(messages) if m.kind == "summary"), None)
        old = [m for m in messages if m.kind not in ("system", "memory", "task", "summary") and m.step < cutoff]
        recent = [m for m in messages if m.kind not in ("system", "memory", "task", "summary") and m.step >= cutoff]
        if sum(m.tokens for m in old) < self.min_old_tokens:
            return  # compressing this little would not pay for the summary call
        before = sum(m.tokens for m in messages)

        notes = (self.ctx.notes_read() or "").strip()
        # a file that still holds exactly what the policy seeded was never touched by the agent: it is
        # policy-owned and gets refreshed below; anything else was written by the agent and is kept as is
        policy_owned = bool(notes) and bool(self._seed_text) and notes == self._seed_text.strip()
        agent_notes = "" if policy_owned else notes
        task_text = next((m.content for m in messages if m.kind == "task"), "")
        summary, valid = self._summarise(task_text, old_summary, agent_notes, old)

        parts = [f"[Compacted context: your first {len({m.step for m in old if m.step})} steps were replaced by this "
                 f"summary; their tool results are gone. Re-read a file only if you need exact text.]", summary]
        seeded = False
        if agent_notes:
            parts.append("NOTES FILE (re-read now):\n" + _cut(agent_notes, self.notes_chars))
        elif self.seed_notes:
            self._seed_text = f"AUTO-NOTES from compaction at step {step}\n{summary}"
            self.ctx.notes_write(self._seed_text)
            parts.append("(Your notes file mirrors this summary. If you write to it yourself, your text is kept "
                         "instead and re-read at the next compaction.)")
            seeded = True
        block = Message(role="user", content="\n\n".join(parts), kind="summary")

        messages[:] = head + [block] + recent  # in place: the old steps are gone for good
        after = sum(m.tokens for m in messages)
        event = {"step": step, "tokens_before": before, "tokens_after": after,
                 "dropped_steps": sorted({m.step for m in old if m.step}), "summary_valid": valid,
                 "notes_chars": len(agent_notes), "notes_agent_written": bool(agent_notes), "notes_seeded": seeded}
        self.events.append(event)
        self.ctx.log({"type": "compaction", **event, "summary": summary, "notes": notes})

    def _summarise(self, task_text, old_summary, notes, old) -> tuple[str, bool]:
        calls = _call_index(old)
        lines = []
        for m in old:
            if m.kind == "assistant":
                for c in m.tool_calls or []:
                    lines.append(f"[step {m.step}] CALL {c['function']['name']} {c['function']['arguments']}")
            elif m.kind == "observation":
                lines.append(f"[step {m.step}] RESULT {_cut(m.content or '', self.obs_chars)}")
        prompt = (f"TASK GIVEN TO THE AGENT:\n{task_text}\n\n"
                  f"PREVIOUS SUMMARY:\n{old_summary.content if old_summary else '(none)'}\n\n"
                  f"NOTES FILE OF THE AGENT:\n{notes or '(empty)'}\n\n"
                  f"TRANSCRIPT TO COMPRESS (oldest first):\n" + "\n".join(lines) + "\n\n" + SUMMARY_FORMAT)
        text = ""
        try:
            answer = self.ctx.llm.chat([{"role": "system", "content": SUMMARY_SYSTEM, "kind": "system"},
                                        {"role": "user", "content": prompt, "kind": "task"}], tag="compaction")
            text = (answer.content or "").strip()
        except Exception as exc:  # never lose the history because the summary call failed
            self.ctx.log({"type": "compaction_error", "error": repr(exc)})
        valid = "NEXT STEPS" in text.upper() and "LEARNINGS" in text.upper()
        if not valid:
            done = "; ".join(_describe(*calls[c["id"]]) for m in old for c in (m.tool_calls or []) if c["id"] in calls)
            text = (text + "\n" if text else "") + f"(fallback, summary incomplete) Tool calls made so far: {done}"
        return text, valid

    def stats(self) -> dict:
        return {"policy": self.name, "threshold": self.threshold, "keep_recent": self.keep_recent,
                "compactions": len(self.events), "summaries_valid": sum(e["summary_valid"] for e in self.events),
                "tokens_before": [e["tokens_before"] for e in self.events],
                "tokens_after": [e["tokens_after"] for e in self.events],
                "notes_seeded": sum(e["notes_seeded"] for e in self.events),
                "notes_agent_written": sum(e["notes_agent_written"] for e in self.events)}



NOTES_NUDGE = (
    "[Notes checkpoint] Your conversation will be compacted soon and older tool results will be dropped. "
    "Before your next action, call notes_write once with the complete current notes: the exact names, paths and "
    "values you have found so far, what you have already checked, and what is still open. Then continue the task."
)


class CompactionNotes(Compaction):
    """P3b: P3 plus a checkpoint that makes the AGENT write its notes file.

    Plain P3 only tells the agent about notes_write once at the top of the context; in the evaluation the agent never
    called it (0 of 21 trajectories). Here, when the messages reach `nudge_at` tokens (below the compaction `threshold`)
    and no notes_write call is in the history since the last compaction, a reminder is appended as the LAST message of
    the outgoing request (it is not stored in the history). The agent then writes the notes in its own loop. If it does
    not, the reminder is repeated at most `max_nudges` times per compaction cycle, and the compaction still falls back
    to the policy-seeded notes of P3. Everything else (summary, in-place compaction, refresh of seeded notes, agent
    notes kept and re-injected) is inherited unchanged.
    """

    name = "compaction_notes"

    def __init__(self, ctx, nudge_at: int = 4000, max_nudges: int = 2, **options) -> None:
        super().__init__(ctx, **options)
        self.nudge_at, self.max_nudges = nudge_at, max_nudges
        self.nudges_total = 0
        self._nudges_cycle = 0

    def _compact(self, messages: list[Message], step: int) -> None:
        before = len(self.events)
        super()._compact(messages, step)
        if len(self.events) > before:
            self._nudges_cycle = 0  # new compaction cycle

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        out = super().prepare(messages, step)
        wrote = any(c["function"]["name"] == "notes_write" for m in messages for c in (m.tool_calls or []))
        if (not wrote and self._nudges_cycle < self.max_nudges
                and sum(m.tokens for m in messages) >= self.nudge_at):
            self._nudges_cycle += 1
            self.nudges_total += 1
            out = out + [Message(role="user", content=NOTES_NUDGE, kind="memory")]
        return out

    def stats(self) -> dict:
        return {**super().stats(), "policy": self.name, "nudge_at": self.nudge_at, "nudges": self.nudges_total}

POLICIES[SlidingWindow.name] = SlidingWindow
POLICIES[ObservationShaping.name] = ObservationShaping
POLICIES[Compaction.name] = Compaction
POLICIES[CompactionNotes.name] = CompactionNotes