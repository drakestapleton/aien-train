# DRA-187 freeze (PREREG section 3: edit, decoding penalty and control edits fixed before any H or G run)

Frozen 2026-11-07, after the S search and before any H or G record was generated. Nothing below was
chosen by looking at H or G.

## Selection on S (PREREG section 4 rule, MEASURED, scored by `wscore`)

Eligible: S control exact ≥ base S control exact (24/24). Base S: target 4/72, control 24/24.

| Candidate | S target /72 | S control /24 | Changed weights | Eligible |
|---|---|---|---|---|
| E2 m=32 β=0.75 (`S-E2-m32-b750`) | 13 (L6 13/24) | 24 | 12,288 measured (`wpatch verify`: changed=12288, f32_surviving=12288) | yes, selected |
| E1 k=2 α=2.00 (`S-E1-k2-a2000`) | 13 (L6 13/24) | 24 | 24,576 measured (`wpatch verify`: changed=24576, f32_surviving=24576) | yes, loses the tie (more weights) |
| E1+E2: E1 k=2 α=2.00 with E2 m=32 β=0.75 (`S-E1E2-k2a2000-m32b750`) | 15 (L6 13/24, L7 2/24) | 18 | not measured (ineligible) | no (control 18 < 24) |
| Higher S targets (E2 m=8 β=0.25: 18, m=4 β=0: 18, m=8 β=0.5: 16, …) | 14 to 18 | 13 to 22 | | no |

Changed-weight counts: first written as nominal row counts (head size 384 / 12 heads = 32, `model.om:233`),
then measured by saving each edit in f64 and running `wpatch diff` and `verify` against round40
(`patch/roundtrip.log`, `patch/tiebreak-e1.log`); measured equals nominal for both. The tie-break is unchanged.

Best E1 and best E2 for the combined candidate were each taken by the section 4 rule within their family.
37 edit candidates were scored on S (limit 40). All S outputs: `runs/out/`, `runs/search-runs.jsonl`,
combined candidate in `runs/out/S-E1E2-k2a2000-m32b750.out`.

Binary check: the selected arm re-run with the current wprobe (sha256 `cdfd3150…8aec`, through `wrun`) is
byte-identical to the search output made by the search binary (`runs/out/S-E2-m32-b750-nb.out`).

## Decoding penalty (PREREG section 6 item 3)

b from {1, 2, 3, 4, 6, 8} by the same rule: b = 1: 6/72, 2: 7, 3: 7, 4: 8 (control 24 for all four);
b = 6: 11/72 with control 22, b = 8: 12/72 with control 18 (not eligible). Selected b = 4 (hook `4 0 46 4000`).

## Control edits (PREREG section 6 item 5)

`wprobe controls round40/model.ck SEED <selected hooks>`, seeds 187101 to 187103. Frobenius norm of the
weight change, selected edit 11.8178:

| Seed | Norm | Difference (Wolfram) |
|---|---|---|
| 187101 | 11.8109 | -0.058% |
| 187102 | 11.8243 | +0.055% |
| 187103 | 11.8044 | -0.113% |

`WolframLanguageEvaluator: N[100*({11.8109, 11.8243, 11.8044}/11.8178 - 1), 4] -> {-0.0584, 0.0550, -0.1134}`;
all within the 1% rule. Raw output: `runs/controls/ctl-SEED.txt`.

## Arms on H and G (`runs/HG-arms.txt`, 9 arms per split, limit 10)

base; edit f32 (deployed, hook 5 last); edit f64; DEC b = 4; round41 C2 step1000 (sha256 `86a47651…`) and
step2000 (`2b20b469…`), read in place; 3 control edits (f32, hook 5 last). Run by `wdrive/wrun`, scored by
`wscore`.

Expectation stated before H: the selected edit gains +9 of 72 on S (+12.5 points), all on 6-digit IDs.
The section 7 gain gate needs +25 points on H targets, so a REJECT is a plausible outcome; it is
reported as measured.
