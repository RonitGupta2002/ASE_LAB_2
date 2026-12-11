# Task 3: Cost Report and Recommendation

## Scope and reproducibility

The cost-reporting script processes the measured runs for all the three suites `explore`, `sequence` and `bench`. Counts below are executions of a suite configuration, taken from the suite manifests and matching run directories.

Source manifests and logs: [Task 1 results](../results_task1/), [Task 1 runs](../runs_task1/), [Task 2 results](../results_task2/), [Task 2 runs](../runs_task2/), [Task 3 results](../results_task3/), and [Task 3 runs](../runs_task3/).

### Task 1 — explore suite

Each configuration ran three times over the same seven explore questions.

| Applied policy | Runs |
|---|---:|
| Full replay | 3 |
| Sliding window | 3 |
| Observation shaping | 3 |
| Compaction | 3 |
| Compaction with notes | 3 |

### Task 2 — sequence suite

Each run executed the six sequence tasks in order. All used the full-replay context policy; M0/M1/M2 identify the memory mechanism, and `on`/`off` distinguish the mitigation configuration where applicable.

| Memory configuration | Context policy | Runs |
|---|---|---:|
| M0, mitigation off | Full replay | 2 |
| M1, mitigation off | Full replay | 2 |
| M1, mitigation on | Full replay | 2 |
| M2, mitigation off | Full replay | 2 |
| M2, mitigation on | Full replay | 2 |

### Task 3 — explore, sequence, and bench suites

The router was tested with two different pre-run task-ID route maps, two execution per map. Other entries aggregate the executions for that suite and policy.

| Suite | Applied policy / loop | Runs |
|---|---|---:|
| Explore | Full replay | 4 |
| Explore | Prefix-cache | 4 |
| Explore | Task router | 4 |
| Sequence | Full replay | 4 |
| Sequence | Prefix-cache | 4 |
| Sequence | Task router | 4 |
| Bench | Full replay | 4 |
| Bench | Prefix-cache | 4 |
| Bench | Task router | 4 |

The generated exports cover all three tasks: [suite summaries for Task 1](cost_report_suites_task1.csv), [Task 2](cost_report_suites_task2.csv), and [Task 3](cost_report_suites_task3.csv), plus the corresponding [Task 1 trajectories](cost_report_trajectories_task1.csv), [Task 2 trajectories](cost_report_trajectories_task2.csv), and [Task 3 trajectories](cost_report_trajectories_task3.csv).


## 1. Cost breakdown of one long trajectory

Selected trajectory: `bench10_deprecated_decorator`, routed to `openai.gpt-4o-mini`, 30 steps, 60.36 s, stopped by `max_steps`, and failed. This was one of longest observed trajectory by wall-clock time and prompt volume.

| Component | Tokens | Cost share |
|---|---:|---:|
| System prompt | 3,990 | $0.000318 |
| Tool schemas | 26,010 | $0.002073 |
| Memory/notes | 28 | $0.000002 |
| Tool observations | 197,631 | $0.015582 |
| Replayed history | 26,678 | $0.002112 |
| Output | 2,599 | $0.001559 |
| **Prompt + output total** | **250,153 prompt / 2,599 output** | **~$0.021841 model calls** |

![Long trajectory token totals by component](long_trajectory_components.png)

Tool observations dominate (197,631 tokens, 79% of prompt tokens), followed by replayed history (26,678; 11%) and tool schemas (26,010; 10%). The largest output spike is at step 18; the per-step figure shows how each component changes over the trajectory.

![Per-step token use by component](long_trajectory_components_over_time.png)

### Cost-model terms

| Term | Value | Measured or estimated |
|---|---:|---|
| 1. Call costs net of caching (`model_call_cost_usd`) | $0.02184075 | Measured from gateway usage and `pricing.json` |
| 2. Tool and infrastructure cost (`tool_and_infrastructure_cost_usd`) | $0.002515 | Estimated: 60.36 s of compute at $0.15/hour. |
| 3. Retry-amplified cost (`retry_amplified_cost_usd`) | $10.02435575 |Measured with: not n × cost(one attempt) |
| 4. Human verification and rework | $10 review + $10 rework | Estimated. This setup reviews every attempt (10 minutes at $60/hour); rework is also charged because the task failed. |
| **Estimated trajectory total** | **$30.0487115** | Calls + infrastructure + retry-amplified cost + review + rework. |

The least trustworthy number is human review/rework: it is shared budget-model policy, not an observed payment or time measurement.

## 2. Lever comparison

| Lever/configuration | Cost per successful task | Success rate | Mean latency | Runs |
|---|---:|---:|---:|---:|
| Full replay baseline | $20.004092 | 100% (40/40) | 17.08 s | 4 |
| Prefix caching policy | $20.003952 | 100% (40/40) | 15.84 s | 4 |
| Task router (two task-ID route maps) | $17.507689 | 80% (32/40) | 18.72 s | 4 runs |

**Data and calculation.** The comparison uses the Task 3 bench manifests and their matching per-task results in [`runs_task3`](../runs_task3/):

- Full replay: [`194640`](../results_task3/bench_full_replay_none_react_20261210_194640.json) and [`195242`](../results_task3/bench_full_replay_none_react_20261210_195242.json), two runs each.
- Prefix cache: [`200025`](../results_task3/bench_prefix_cache_none_react_20261210_200025.json) and [`200837`](../results_task3/bench_prefix_cache_none_react_20261210_200837.json), two runs each.
- Task router: [`000956`](../results_task3/bench_full_replay_none_task_router_20261211_000956.json), [`001004`](../results_task3/bench_full_replay_none_task_router_20261211_001004.json), [`153645`](../results_task3/bench_full_replay_none_task_router_20261211_153645.json), and [`153652`](../results_task3/bench_full_replay_none_task_router_20261211_153652.json), one run each. These comprise two task-ID route maps, each run twice.

Success rate is successful attempts divided by completed attempts; mean latency is the arithmetic mean of `wall_clock_s` over the task results. Cost per successful task is total estimated cost divided by successful task results.

![Comparison of cost, success, and latency](lever_comparison_bench.png)

Prefix caching showed no gateway cache hits, so it did not change the cost per successful task materially. It did reduce mean latency from 17.08 s to 15.84 s (7.2%). The router results combine two pre-run task-ID route maps, each executed twice; routes were fixed before each run. Across 40 attempts, the router succeeded on 32 (80%), compared with 40/40 for both full replay and prefix caching. Its estimated cost per successful task was 12.5% below baseline ($17.51 vs. $20.00), but mean latency was 9.6% higher (18.72 s vs. 17.08 s).

The retry measurement is **not implemented**.

## Recommendation

**For a first production rollout: retain full replay and add prefix-cache ordering, while measuring gateway hits before claiming cache savings.**

This configuration pair keeps the measured 100% success rate, is 7.2% faster (15.84 s versus 17.08 s), and costs essentially the same as baseline at $20.003952 versus $20.004092 per successful task. It therefore gives about **$0.00014 saved per successful task** and **1.24 s less latency** in this estimate. Prefix caching did not observe gateway cache hits, so this is not a proven cache-cost saving.

Task routing saved 12.5% on estimated cost per successful task (from $20.004092 to $17.507689), but it lowered success from 100% to 80% and was slower (18.72 s vs. 17.08 s). It should not be the default until a larger run or escalation signal is validated. Routing may be appropriate for low-risk or previously validated task classes, not issue-only tasks where project tests can pass before and after a bad fix.

**Limit:** the large estimated dollar values are dominated by fixed review/rework assumptions and are intended for relative comparisons, not an external accounting forecast.
