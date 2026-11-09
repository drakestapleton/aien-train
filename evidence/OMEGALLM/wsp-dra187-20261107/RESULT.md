# DRA-187 result: REJECT

The pre-registered gain gate (PREREG section 7) fails on the held-out split H. The locality gate also
fails. The edit, decoding penalty and control edits were frozen in `FREEZE.md` (commit dd68d3c) before any
H or G record was generated; the expectation that REJECT was plausible is written there.

All runs: `wdrive/wrun` on pool core 19 (2026-11-07 10:02:15Z to 14:21:41Z), wprobe sha256 `cdfd3150…8aec`,
greedy, 64 tokens; scored by `wscore`. Outputs and per-row scores: `runs/hg/`.

## H (288 rows: 192 target IDs of 6 to 8 digits, 96 control IDs of 3 to 5 digits), MEASURED

| Arm | Target exact /192 | L6 /64 | L7 /64 | L8 /64 | Control exact /96 |
|---|---|---|---|---|---|
| base (round40) | 8 | 8 | 0 | 0 | 96 |
| edit, deployed f32 | 29 | 29 | 0 | 0 | 94 |
| edit, f64 | 29 | 29 | 0 | 0 | 94 |
| decoding penalty b = 4 | 20 | 20 | 0 | 0 | 95 |
| control edit 187101 | 9 | 9 | 0 | 0 | 96 |
| control edit 187102 | 8 | 8 | 0 | 0 | 96 |
| control edit 187103 | 8 | 8 | 0 | 0 | 96 |
| round41 C2 step1000 (fine-tune) | 85 | 58 | 22 | 5 | 92 |
| round41 C2 step2000 (fine-tune) | 92 | 59 | 26 | 7 | 93 |

Paired against base on the 192 target rows (rows the arm fixes : rows it breaks): edit 21 : 0, decoding
penalty 12 : 0, control edits 1 : 0, 0 : 0, 0 : 0, C2 step1000 77 : 0, C2 step2000 84 : 0. On the 96 control
rows: edit 0 : 2, decoding penalty 0 : 1, control edits 0 : 0, C2 step1000 0 : 4, C2 step2000 0 : 3.

## Gates (PREREG section 7)

| Gate | Requirement | Measured | Status |
|---|---|---|---|
| Gain | target exact gain ≥ 25 points and exact one-sided McNemar p < 0.01 | +10.94 points (21 of 192 rows), p = 4.77e-7 | FAIL (size); significance passes |
| Locality | control exact ≥ base − 1 = 95 | 94 | FAIL |
| Control edit | each control edit gains < half the edit's gain (10.5 rows) | 1, 0, 0 rows | PASS |
| Numerical validity | changed weights finite, abs ≤ 1e6; f32 and f64 agree on ≥ 95% of H rows | wprobe save exit 0; 12,288 changed, all survive f32; outputs byte-identical (288 of 288 rows) | PASS |
| Retention (GPU) | round40 gates | not run: the outcome is REJECT whatever they give | NOT_RUN |
| Latency (GPU) | within 2% of base | not run, as above | NOT_RUN |
| Restore | `wpatch revert` reproduces round40 byte for byte | sha256 `7c7b5b52…e346` (`patch/roundtrip.log`) | PASS |

Wolfram (`WolframLanguageEvaluator`):
- `N[100*{21,12,77,84,1}/192, 6] -> {10.9375, 6.25, 40.1042, 43.75, 0.520833}` (gain points: edit, decoding penalty, C2 step1000, C2 step2000, control 187101).
- `N[(1/2)^21, 6] -> 4.76837*^-7`; `N[(1/2)^12, 6] -> 0.000244141` (exact one-sided McNemar, no rows broken).
- 95% Clopper-Pearson interval for the share of target rows the edit fixes, 21 of 192: 6.90 to 16.23 points. The 25-point bar is outside it.

## G (96 rows, secondary, no gate), MEASURED

| Arm | Target exact /72 | Control exact /24 |
|---|---|---|
| base | 0 | 16 |
| edit f32 / f64 | 1 / 1 | 17 / 17 |
| decoding penalty b = 4 | 0 | 16 |
| control edits | 0, 0, 0 | 16, 16, 16 |
| C2 step1000 / step2000 | 1 / 2 | 18 / 15 |

## Reading

- The edit's effect is real and specific: it fixes 21 held-out 6-digit IDs and breaks none, the
  equal-size random edits fix at most 1, and the effect does not depend on f32 rounding. It does nothing for
  7- and 8-digit IDs (0 of 128 on both), and breaks 2 of 96 short IDs.
- Its size is about a quarter of what the round41 fine-tune reaches on the same split (+21 rows against +77
  and +84), at 12,288 changed weights and no training; the fine-tune also fixes 7- and 8-digit IDs and costs
  3 to 4 short IDs.
- On S the edit gained +12.5 points; on H it gained +10.9, so the search did not overfit S much.
- The outcome stays REJECT. The edit is not offered for promotion (PREREG section 10).

Secondary: the section 9 optimizer-state check is in `policy/RESULT.md` (the edit survives one training
step under both policies).
