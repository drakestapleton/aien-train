# PREREG section 9: optimizer-state policy check (secondary, no gate)

MEASURED 2026-11-07 on pool core 19 (wpolicy c2da4db5, wprobe cdfd3150, ollm 819664d5).

- P0: the selected edit with Adam m and v kept (wpatch policy 0, patch `ca6dbf9a`).
- P2: the same edit with m and v of the 12,288 changed entries zeroed (wpatch policy 2, patch `baf7ec75`,
  `policy2.log`: apply and verify PASS, changed 12288).
- Precheck `PRE S 12288 1.000000000 0.000000000`: P2's weights equal P0's.
- Each of base, P0 and P2 took exactly one `ollm train` step on round40 train.tok: header step 600 → 601,
  each log one line `T 601 …` (`*.train.log`).

| Policy | Changed entries | Survival `<d1,d0>/<d0,d0>` | Largest relative change of a changed weight |
|---|---|---|---|
| P0 (m, v kept) | 12288 | 0.999999975 | 0.005137091 |
| P2 (m, v zeroed) | 12288 | 1.000000028 | 0.040088160 |

Reading: after one step the edit is intact under both policies (survival 1 to 8 digits). Zeroing m and v
lets the first step move edited weights more (up to 4.0% against 0.51%), since Adam's first step from zero
state is about the learning rate in each coordinate. One step only; longer training is not measured here.
