# Task 1 – Analysis notes (source for the video; every number is in `results/` or `logs/`)

Setup in one sentence: default model of the runner, 4 policies × 7 explore questions × 3 runs, 8,000-token window,
`--cache-mode off`.

## 1. Where does the context go?

- Fixed cost per call: system prompt 133 + tool schemas 867 + task about 70 = about 1,070 tokens (13 % of the
  window), before any work. P3 adds a 98-token notes instruction.
- In the call that overflowed (P0, `unused_stages`, step 7): observations 8,752 of 9,981 tokens (88 %), the
  agent's own messages 166. Observations grow by about 300 to 3,400 tokens per step; a step with parallel reads can add
  more than the free space on its own. (`results/breakdown_full_replay_unused_stages.csv`)
- Under P3 the same column drops after each compaction (e.g. 3,867 → 1,682 and 5,039 → 591 in
  `breakdown_compaction_wrong_docstrings_run1.csv`); the summary block (including the 98-token instruction) is 450–700 tokens.

## 2. One compaction event and what it lost
P3, `wrong_docstrings`, run 1, compaction at step 9 (dropped step 7, 6,590 → 1,373 tokens; `compaction_loss.py --event 3`).
Step 7 had read 15 transform files. The summary keeps the 5 confirmed mismatches with one line each and lists the other
15 paths as "checked, no mismatch". Three facts that were in the transcript and are gone:

1. `clip_max_price.py`: class docstring "Clips a field at an upper bound", defaults `field='price'`, `maximum=100`, and its `apply()`.
2. `clip_min_score.py`: class docstring "Clips a field at a lower bound", defaults `field='score'`, `minimum=0`.
3. `drop_field_value.py`: it imports `flatten_record` from `lumen.util.legacy` (the module the agent read at step 9, which says "do not use in new code").

Did the agent need them? No. In all 16 compaction events of the 3 `wrong_docstrings` runs, no file that was read in a
dropped step was called again afterwards, and all three runs gave the exact right answer. How we found out: the
re-read check of `compaction_loss.py` plus the task check (`missing=[]`). Limits: the script checks files read and
listed, not search results; a path in the summary only shows it is mentioned. The summary's verdicts were right here, but the agent had no
way to detect a wrong one. Fact 3 would matter for a different question about legacy usage.

## 3. P2 vs. P3: when does P2 win?
- P2 is cheaper when the task fits after shaping and no memory is needed. Mean tokens per question, all solved by both:
  `deprecated_api` 7.0k vs. 20.1k, `closed_todos` 4.6k vs. 8.0k, `legacy_untested` 4.3k vs. 6.1k, `dead_config` 17.7k vs. 20.0k.
  P3 pays for its notes instruction and, on longer tasks, summary calls.
- P3 wins when evidence accumulates: `wrong_docstrings` P3 3/3, P2 0/3 (P2 ended in `context_limit` in all 3 runs, steps 6–13). A
  per-observation cap does not bound a step: one step with up to 12 parallel reads can still add thousands of tokens.
- `unused_stages`: P2 lasted 22–24 steps (P0: 6–7) but ended in `context_limit` every time. Shaping slows the growth, it does not stop it.
- P2 also changed behavior on an easy question: `name_mismatch` 12, 15 and 7 steps (P0 4 each) and one wrong answer (2/3).
  We did not verify the cause (hypothesis: capped results looked incomplete, so the agent kept querying).

## 4. Is there a question where P1 wins?
No clear one. P1 never solved a question that another policy did not solve at least as often. Its only edge over P0 is
`wrong_docstrings` (2/3 vs. 1/3), which is one trajectory and not significant. P1 has no `context_limit` stop (0 vs. 4 for P0), but
it replaced them by looping: `wrong_docstrings` took 11, 23 and 30 steps (43k, 82k, 128k tokens, vs. 13–27k for P0).
In the development run it called `list_files` 6 times and re-read the same files 4 times. The window drops results, and its
index lists only which calls were made, not what they found, so the agent repeats work. P3's summary carries the findings, and the agent
followed its "do not re-read" line (0 re-reads).

## 5. "Better curation is cheaper and better, not a trade-off" – does the data agree?
Only partly.
- Where tasks fit in the window (5 of 7 questions), P2's curation is cheaper at the same success: yes.
- Where they do not fit, the policy that wins costs more. Tokens per success: P0 19.5k, P3 35.0k, P1 37.6k, P2 41.8k, P3b 51.7k.
  P3 reaches the best success (0.857) at 1.8x P0's cost and 28 s vs. 12 s per trajectory; P0's failures end early, so they are cheap.
  P1 doubled the tokens for a success gain within the noise. P2, the cheapest curation, had the worst success (0.667).
- So in this setup quality is bought with tokens. A hybrid (P2's shaping inside P3) might reduce P3's cost; we did **not** test it.

## 6. Which policy would we ship?
P3 (policy-written notes) for long, evidence-heavy tasks: the only P0-P3 policy without `context_limit` and with the best success.
P3b meets the sheet's wording (the agent writes the scratchpad) but was more expensive and no better in our runs, so we would not ship the
extra step. P2 or no policy for short tasks. Caveats: differences of 1-2 trajectories are noise; P3's threshold was tuned on two evaluation
questions; P3's summary call reads the dropped transcript, so it needs its own limit under a real window.

## 7. The scratchpad: policy-written (P3) vs. agent-written (P3b)
- P3: the agent never wrote to its notes file (0 `notes_write` calls in 21 trajectories, although every call carries an instruction).
  The file survives compaction because the policy seeds it with the summary, refreshes it at the next compaction and re-reads it
  into the summary message. A first version seeded it once and went stale ("no candidates established" at later compactions); the
  refresh fixed that.
- P3b: a reminder appended to the request when the context nears the compaction threshold makes the agent write. Evaluation: 28 reminders,
  25 `notes_write` calls, 26 compaction events, 24 of them with agent-written notes. So the agent does maintain a scratchpad when asked at
  the right moment, and the file is re-read into the summary at compaction.
- Cost of that: 211 model calls vs. 177, +31 % tokens per trajectory (39.4k vs. 30.0k), +48 % per success (51.7k vs. 35.0k), +13 % wall-clock.
  By question: `dead_config` 39.2k vs. 20.0k tokens (3/3 both), `wrong_docstrings` 145k vs. 79k (2/3 vs. 3/3, one `max_steps`),
  `deprecated_api` 2/3 vs. 3/3 (one wrong answer, cause not examined), `unused_stages` cheaper (43.8k vs. 66.5k) but still 0/3.
- Where the extra cost comes from: the 25 calls that wrote notes cost 145,111 tokens, 21.2 % of all agent-call tokens (683,861). P3b used
  about 198k tokens more than P3 in total (827k vs. 629k), so those calls explain roughly three quarters of the difference (an
  approximation: each such call is counted as a whole extra step).
- The `deprecated_api` failure is not an effect of the notes: in that trajectory the policy never intervened (0 nudges, 0 compactions), so
  the agent ran like P0. It got 6 of 7 items right and wrote one identifier in the wrong form (`lumen.core.stage.run_all:3.0` instead of
  `lumen.core.stage.stage.run_all:3.0`). It is model noise, and it accounts for one of the two trajectories by which P3b trails P3.
- Example of agent-written notes (`wrong_docstrings`, run 2, compaction at step 11, 1,496 characters): the task restated, three confirmed
  mismatches with the exact docstring text and the `apply()` behavior, and a list of files checked and consistent. These words, not a
  policy summary, are what is re-read into the context at the next compaction.
- Limitation of P3b as evaluated: 17 of the 24 agent-written notes were 1,500 characters or longer (longest 2,610), and the policy
  re-reads only the first 1,500 characters into the summary message. The file itself is not cut, the summarizer sees the notes in
  full and the agent can call `notes_read`, but what the agent saw directly after a compaction was often a truncated version of its
  own notes. The limit was not changed after the evaluation.
- Not shown: that the agent's notes improved any run. P3b was run once and reported as is.

## 8. `unused_stages`: 0/12 for every policy
In the 6 trajectories that submitted an answer, the agent missed `offset_weight`, `round_to_value` and (5 of 6) `tag_amount`,
always with precision 1.0. The repository has `tests/unit/test_<stage>.py` files for them that do not test them (for example
`test_offset_weight.py` tests a text helper). The agent judged by file name. It is a reasoning shortcut, not a context problem, and
In a development run P3's own notes already said "filenames alone do not establish ... test usage", and the agent still missed them. The other 6 trajectories submitted nothing
(`context_limit` or `max_steps`).

## 9. Least trustworthy numbers
- Any pass@1 difference of 1-2 trajectories; the P3 vs. P0 gap is 2, and so is the P3b vs. P3 gap.
- P2's `name_mismatch` regression (3 runs, cause not verified).
- Wall-clock (gateway load varies).
- P3b's notes were often cut at 1,500 characters when re-read into the summary message (17 of 24 events).
- Tokens of P3 and P3b include summary calls and, for P3b, the notes steps; context sizes are local estimates, tokens are billed counts.