# GB10 window w1 (GpuWindows A1): own Omega LLM first decode on the chip, plan window 1 steps 2-5

- Window: spark-window `20261110T121055Z-4f5ad0` (gpuwin-A1, ledger L1072), `--gb10 exclusive --quiet none`, verdict label **shared machine** (load 1 min 19.10 at start; quiet window needs <= 10). Times below are shared-machine numbers, not quiet-window speed receipts (spark-window L405).
- Authority: Drake 2026-11-10 (mac-ham lead form, DECISIONS.md 2026-11-10T11:56:42Z), coordinator OK BOARD 2026-11-10T11:57:00Z.
- 35B: motor-revival.service stopped 12:10:23Z (stop took 32 s: TimeoutStopSec=30 ran out, systemd SIGKILLed pid 2699828, result 'timeout'), started 12:11:16Z, /health HTTP 200 at 12:14:09Z: restore 173 s, stop to answer 226 s (`restore.txt`). New MainPID 684908, NRestarts=0.
- Job: 12 s on the chip (12:11:02Z to 12:11:14Z, `job.log`). Core: `taskset -c 6` (a core of the paused 35B) instead of the plan's flock pool-10-11 + core 10.
- Pins: aien-train edf39b0f B0 `~/work/hive/ham/OllmSpeed/b0/ollm-gb10` sha256 ce194d27c991b868...; 207db897 B1 `b1/ollm-gb10` b7b4abcc28a577f9..., B1Z `b1z/ollm-mut-z-gb10` c9752b6457a5442a... (BUILD_OK lines in `~/work/hive/ham/OllmSpeed/win`); checkpoint r10 ck60000 a53ced72..., merges 73a29baf...; prompt `The Omega compiler reads a program and`. Evidence branch ham/ollm-gb10-chip from dd2b0aa6 (VERDICT MERGE, HOST_TESTED; chip NOT_RUN until this window).

| Step | Command (job `~/work/hive/ham/GpuWindows/jobs/ollm-A1.sh`) | Result |
|---|---|---|
| 4 | B0 `gscmp CK 4` | rc=0. `GSCMP 4 0 14846`: 4 steps, 0 diverged, max \|chip - CPU f64\| = 14846 nano-nats (GSTOL 0.002 nats = 2000000 nano-nats). Tokens 647, 44, 32, 34 equal on chip and CPU |
| 5 | B1Z (mutant z) `gscmp CK 4` | rc=40 as required (RED): `GSCMP 4 4 19127268752`, every step diverged |
| 2 | B0 `gsample CK 0 64 0` | rc=0. `TIME wall_s 1.86 user_s 1.50 sys_s 0.35`. Text (158 bytes) byte-identical to the CPU `ollm sample` text in `../cpu-sample-n64.txt` (sha256 0efe47f8... both) |
| 3 | B1 `gdbench CK 250 ... 0` (ggfwd, the edf39b0f forward) | rc=0. 250 GD lines, 91 launches per token, `GDT 0 250 1053134045 537142101` (checkpoint+merges load 1053134045 ns, chip open+upload 537142101 ns) |

Derived (WolframLanguageEvaluator over the 250 GD lines and 64 GP id 20 lines of `mode0-n250.txt`):
- Per-token forward fwd_ns median 3.5332155*10^6 ns (quartiles 3.519903*10^6, 3.5332155*10^6, 3.55232*10^6); up_ns median 5680; rd_ns median 47073; build_ns median 358940; summed wait_ns median 3.09346*10^6.
- Step time up+fwd+rd median 3.586176*10^6 ns -> 10^9/that = 278.85 tokens/s (single stream, mode 0 forward).
- Prefill: median fwd_ns over the 11 steps with CT = 256 is 3.52496*10^6 ns -> 256*10^9/that = 72624.9 tokens/s.
- Launch round trip: GP id 20 wait_ns median 6160 ns (64 ZERO launches).
- gsample decode, plan formula 64/(TIME wall_s - load - open) with load/open taken from the B1 GDT line (B0 prints none; assumption, not measured in the same process): 64/(1.86 - 1.053134045 - 0.537142101) = 237.28 tokens/s.

GPU sampling during the window: `smi.csv` (nvidia-smi 200 ms). Status words: B0 chip forward EXERCISED on the GB10 against the CPU f64 oracle with its red control; timings shared machine; not QUALIFIED, nothing merged by this receipt.

Note: in job.log and open.txt the home directory prefix was replaced by ~ before commit (no other change).
