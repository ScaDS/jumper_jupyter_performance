# ECCO benchmark: usecases and run time

Estimate of 2026-11-24 for one run of the benchmark over the whole ECCO
`edit/test` split: one reviewer call (`%perfmonitor_ai_review`) per usecase,
one suggestion per review, up to three repair steps. Suggestions still
wrong after the third repair are left out, and their share is reported.

## Usecases

**593 of 794 pairs are usecases**, from 35 of the 49 problems; the other 14
problems lose every pair (`docs/ecco_exclusions.md` says why). The count
includes the audit of 2026-11-24
(`workspace/ecco_generator_check/audit_JReUXC/AUDIT_RESULTS.md`), rechecked
by the production calibration on barnard:

| Problem | ECCO edit/test row | Audit, slow s | Recheck, slow s | Recheck, fast s | Outcome |
|---|---:|---:|---:|---:|---|
| p03212 | 51 | 10.417 | 11.571 | 3.342 | included |
| p03212 | 90 | 11.083 | 11.913 | 4.005 | included |
| p03212 | 102 | 10.452 | 11.398 | 5.807 | included |
| p03212 | 120 | 11.847 | 16.025 | 3.872 | included |
| p03212 | 153 | 10.025 | 10.895 | 4.817 | included |
| p02824 | 451 | 11.253 | 14.486 | 15.090 | included; the fast program is not faster |
| p02900 | 660 | 12.640 (4 inputs, step 10) | – | – | left out: the slow program fails with a ValueError on a valid input (seed 5 of step 10) |

All six at step 0, 200 inputs (seeds 0-199), pinned in
`configs/ecco_build.yaml`. Row 660 stays out under the rule the build applies
everywhere else: a slow program that fails on an input the statement allows
is wrong, and no choice of seeds is made to avoid the failure.

The audit found that only 91 of the 173 "too fast" pairs had a per-seed
profile at step 0. The other 82 were profiled afterwards, so all of them are
now covered. Four came within reach of the 10 s floor over 200 seeds. They
were pinned at 200 inputs and calibrated:

| Problem | Row | Profile, 200 seeds, s | Calibration, slow s | Outcome |
|---|---:|---:|---:|---|
| p03212 | 175 | 9.90 | 10.904 | included |
| p03212 | 56 | 9.77 | 10.979 | included |
| p03212 | 97 | 9.21 | 10.505 | included |
| p02842 | 461 | 9.32 | 9.9 | left out, too fast; pin removed |

The next pair, p03212 row 27, totals 8.47 s over 200 seeds. That is 9.7 s at
the largest calibration-to-profile ratio seen on these pairs (1.14), still
under 10 s. So 584 + 6 + 3 = 593.

## 1. Measured inputs

| Quantity | Value | Source |
|---|---|---|
| slow program over its inputs, t | median 12.6 s, mean 13.29 s (p25 11.8, p75 14.6) | the 593 calibration records |
| review (one LLM call pair) | median 12.8 s, mean 14.7 s | 81 review records of the ECCO paper_pilot run, 2026-10-27 |
| one repair call to the LLM | median 30.5 s, mean 33.9 s | 134 repair calls of the same run |
| correct on the first try, p_first | 70/268 = 0.261 | 268 benchmarked suggestions of the same run |
| success of one repair, p_fix | 29/134 = 0.216 | the same run |
| over the time budget, among failures | 25/169 = 0.148 | the same run |
| correct suggestion's time / slow time | mean 0.351 | the 99 correct suggestions of the same run |
| pass overhead (kernel start, setup) | 321.5 - 12.8 - 254.5 - 31.6 = **22.6 s** | paper_pilot medians: pass, review, benchmark, baseline |
| benchmark runs per variant | 3 (as in paper_pilot); 7 in the default protocol | `configs/protocol` |
| time budget of one attempt | 3 x t | `timeout_factor` of the protocol |
| wrong or failing attempt (not over budget) | one run at 0.35 x t | assumption |

The paper_pilot run reviewed 3 hand-written ECCO usecases under 9
ablations, 3 repetitions each, with the same LLM (MiniMax-M3 at
llm.scads.ai); it asked for 4 suggestions and allowed 1 repair.

## 2. One pass (mean, by formula)

With q = 1 - p_fix = 0.784:

- Wrong after 3 repairs: (1 - p_first) x q^3 = 0.739 x 0.482 = **0.355**. About **35 % of the suggestions** would be left out and reported.
- Repair calls per suggestion: 0.739 x (1 + q + q^2) = **1.771**.
- Failed attempts per suggestion: 0.739 x (1 + q + q^2 + q^3) = **2.127**.
- Correct attempt: 3 x 0.351 x t = **14.0 s**.
- Failed attempt: 0.148 x 3t + 0.852 x 0.35t = **9.9 s**.
- Suggestion: 2.127 x 9.9 + 0.645 x 14.0 + 1.771 x 33.9 = **90.1 s**.
- **Pass = overhead 22.6 + t 13.3 + review 14.7 + baseline 3t 39.9 + suggestion 90.1 = 180.5 s, about 3.0 min.**

**Median:** the same model drawn 100 000 times from the empirical
distributions (t, review and repair latencies, correct-suggestion ratios)
gives mean 180 s, median **176 s** (2.9 min), p25 120 s, p75 231 s, p90 275 s.

With 7 benchmark runs per variant the pass is 22.6 + 13.3 + 14.7 + 7t 93.0 +
suggestion 102.1 = 245.7 s; simulated median 243 s.

Checked against paper_pilot itself (4 suggestions, 1 repair, t = 33.7 s), the
model gives 393 s of benchmark where 299 s were measured on average, about
30 % over. It assumes a repair call after every failure, which paper_pilot
made for 134 of 198 failed suggestions. Read the figures here as an upper
estimate.

## 3. The whole run

| Variant | Passes | Serial | 12 array tasks | 24 array tasks |
|---|---|---|---|---|
| 3 benchmark runs per variant | 593 x 180 s | 29.7 h | **2.5 h** | 1.2 h |
| 7 benchmark runs per variant (default) | 593 x 246 s | 40.5 h | 3.4 h | 1.7 h |
| all 9 context ablations, 3 runs | 5337 x 180 s | 267.4 h | 22.3 h | 11.1 h |

Without queue time. `cli.verify` comes after it and is not included: about
15.5 h on one node for the CodeNet populations (83 problem-step groups, 84 009
submission runs, 124 CPU-h at 8 in parallel), and 1.1 h for the suggestions.

Reproduce: `runtime_inputs.py` prints every measured input,
`runtime_estimate.py [runs]` the formula, the simulation and the totals;
both in `workspace/ecco_generator_check/`.
