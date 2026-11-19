# Omega LLM has moved to omega-mv

Since 2026-11-19 the Omega LLM `.om` code and docs live in omega-mv at `train/omega-llm/`, and that
directory is the **source of truth** (Drake and Omega Lead, 2026-11-19).

| Here (aien-train) | Now in omega-mv |
| --- | --- |
| `native/omegallm/` | `train/omega-llm/native/` |
| `tests/omegallm/*.om` | `train/omega-llm/tests/` |
| `tools/omegallm/**/*.om` | `train/omega-llm/tools/` |
| `docs/omegallm/*.md` | `train/omega-llm/docs/` |

The move came from aien-train main `f1bebdf3c5b0` with full history (`git log --follow` works there);
the recipe and commit maps are in omega-mv `train/import/aien-train/`. In omega-mv the units
`ollm_aarch64`, `ollm_x86linux`, `ollm_x86efi`, `ollm_a64efi` and `ollm_darwin` (`train/units.tsv`)
are built by omega-mv's own `seed/out/omc` and gated by `train/units-gate.om` (`OMEGA-TRAIN-UNITS`).
`ollm_darwin` is compile-only coverage of the Darwin file list for the default Linux AArch64 target;
the pinned compiler has no Darwin target, so a macOS Mach-O build is **NOT_RUN**.

What stays here: the shell/Python harness in `tests/omegallm/` (`build.sh`, `oracle.py`,
`pre-review.py`, ...), the receipts in `evidence/OMEGALLM/` and `evidence-ham/ollm-speed/`, and the
C++ UI bridge `tools/omegallm-ui/`. The copies of the `.om` files and docs in this repository are kept
as they were at `f1bebdf3c5b0` so existing receipts and pins still resolve; make new Omega LLM code and
doc changes in omega-mv.

The local `tests/omegallm/build.sh` still builds these frozen local copies, not the canonical
omega-mv sources. It will not pick up later omega-mv changes; use omega-mv's units for current code.
