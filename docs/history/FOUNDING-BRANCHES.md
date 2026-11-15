# Founding stream branches (2026-10-20)

The eight founding study branches were merged into main on 2026-11-14. Their original heads:

| Branch | Original head | Merged by | Rewritten before merge |
|---|---|---|---|
| study/openai | b0cf41bbd6ea4014f626cc7c4e8c84a6eefe0b74 | 50d48b82 | no |
| study/others | e18fdb0e4818c66c56bbf52eabb2ed650048325a | ffb12274 | no |
| study/nvidia | edcc611113425eb22a4233672c412be5919d9813 | e6924abc | no |
| study/efficiency | 1c03dc13f3edc3e097b252093bf76f7896c1b9a5 | ff6955ac | no |
| physics/gb10 | 001ec9a944023a4280791c1be6e7f6f3727afb01 | bdc257ff | no |
| math/training | 296520ea00a6a4e062cb6adb61d2b3fead474987 | 196386b2 | yes: a committed Python cache file left out (see the merge message) |
| numerics/own-fp4 | 1dff17708fb49791b680ec454eee9456c223530e | 21f5aa90 | yes: 11 copies of third-party pages left out (see the merge message) |
| data/corpus | a33f7819e3975dd61990f8bae3320724e6842414 | d1ea9392 | no |

The original heads, unchanged, are kept by the owner as one git bundle (sha256
4d5aad1f60d577f48a28cc3a98b59afc29350428149e9b9a80cb85942c1d344d); they are not republished
because two of them hold the left-out material.

The research scripts under `streams/` (Python, shell, C and the Rust tool `streams/data/aienbpe`)
are historical measuring instruments kept as they were written; none is part of a product, and
no Omega replacement is planned for them.
