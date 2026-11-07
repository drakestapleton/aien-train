# DRA-187 cost log

Every run: UTC start and end, cores, records, wall time. Per-arm machine lines are in `runs/runs.jsonl`
(written by `runarms.py`). Energy: whole-system wall energy BLOCKED_INPUT (no qualified meter).

## Agent time (orchestrator lane wsp, omp, model claude-opus-5-5)

| UTC | Work |
|---|---|
| 05:44 to 06:06 | reconcile, claim, wprobe written and verified, splits and PREREG committed (`d329de73`) |

Subagents (all model claude-opus-5-5 via omp `task`): MethodNote 4 min 29 s (PR aien-train#77);
WPatch and CtlTraces running (times added when they finish).

## CPU runs (core 19 unless noted)

| UTC start | End | Run | Records | Wall |
|---|---|---|---|---|
| 05:55 | 05:56 | `ollm sample` parity, 1 record (full recompute) | 1 | 89.8 s |
| 05:58 | 05:58 | `wprobe gen` parity, 4 records | 4 | 20.1 s |
| 05:59 | 05:59 | `wprobe probe` parity, 4 records | 4 | 17.9 s |
| 06:00 | 06:01 | `wprobe gen` hook 5 (f32) parity, 4 records | 4 | about 20 s |
| 06:06:57 | 06:18:28 | `wprobe probe` base on D | 186 | about 11.5 min |
| 06:18:43 | 06:35 | section 5 causal tests P1 and P2 on D (runarms.py) | 2 × 186 | per-arm wall in `runs/search-runs.jsonl` |
| 06:36:07 | 09:52:17 | S search, 42 arms + 2 base (runarms.py, then re-scored by wscore); per-arm wall in `runs/search-runs.jsonl` | 44 × 96 | runner process 10,846 s, including the two D arms |
| 09:53:32 | 10:00:23 | S combined E1+E2 and the selected-arm repeat (`wrun`) | 2 × 96 | 411.6 s |
| 10:02:15 | 14:21:41 | H and G arms, 9 each (`wrun`); per-arm `WALL_MS` in `runs/hg/runs.log` | 9 × 288 + 9 × 96 | sum of arm walls 15,544,404 ms = 4.318 h (Wolfram) |
| 10:21:30 | 12:37:15 | PREREG section 9: three one-step `ollm train` runs (`wpolicy run`) | 3 steps | 8,144.9 s for the driver |

H-DEC-b4000 reports 7,032.8 s, against 600 to 1,314 s for the other H arms. Its interval (10:55:33Z to
12:52:47Z) contains all three section 9 training steps, which take the same pool lock. Each H arm's start
time follows the previous one by that arm's `WALL_MS`, so no lock wait falls between arms; the wait is
therefore inside this arm's figure [INFERENCE: lock wait was not timed separately].

## GPU

None. The retention and latency gates were not run: the result is REJECT on the H gain gate whatever they
would give.
