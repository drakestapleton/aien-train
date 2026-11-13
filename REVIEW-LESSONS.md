# Omega LLM review readiness

Before requesting review of an Omega LLM change, run:
`python3 tests/omegallm/pre-review.py`

This supplements the behavior gates and exact-head review, not replaces them.

## BF16 release: root cause and corrective action

The initial review sequence required more than three rounds. Findings by kind:

- Round 1: public evidence carried machine paths; mode comments lagged the source.
- Round 2: an exclusive caller list in a second source file and the contract lagged
  the new caller; the serving summary still exposed unnecessary process details.
- Round 3: other nonexclusive command inventories omitted the new commands; prose
  repeated measured check counts; inherited SAMPLE_VERB could change the reference
  sampler for a different serving mode.

Why the author and checks missed them: code and numerical gates checked executable
behavior, while the pre-review pass followed changed files instead of all references
to the changed concept. Evidence sanitization checked path prefixes only. The serving
test was qualified in its usual environment and did not test inherited configuration.

Corrective action: pre-review.py executes the actual serving wrapper setup under
clean and contaminated sampler settings whenever the referee supports SAMPLE_VERB.
It fails unless each serving verb chooses its intended sampler independently of the
incoming setting. Its intentionally unprotected setup must fail the same assertion.

Before review, also inspect all source and documentation references to each new or
changed command or flag, not only changed lines. Remove copied caller inventories
where the maintained contract is sufficient. Public evidence summaries retain the
outcome and original content digest while omitting machine-specific paths/process
details. Measured counts belong to the receipt; product prose links to it.

The baseline before BF16 serving has a hardcoded sampler and no configurable sampler.
The pre-review check reports that case explicitly. Once the feature is present the
environment matrix is mandatory. Any later fourth review must examine why this
correction failed and add an enforceable correction for the newly missed kind.
