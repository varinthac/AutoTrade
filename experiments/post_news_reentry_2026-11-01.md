## EXP-NNN 2026-11-01 — Post-news slot holding: refuse entries while the news-closed position would still be alive
Status: REJECTED (both arms fail the pre-registered Train rule). Validation not run. Test not run. No config or src change.
**This entry is NOT yet in `experiments_log.md`:** this engagement could write only `post_news_reentry_2026-11-01.*`. Paste it into the log and assign a number. Pre-registration: `post_news_reentry_2026-11-01.prereg.md` (SHA-256 recorded in the `.part1/.part2/.live` outputs).
Hypothesis: news protection frees the slot early, and the same-direction add-on trade this lets in is part of protection's cost (EXP-029's "anti-pyramiding by accident").
Pre-registered range & metric: P1a (block same direction until the ghost ends), P1b (block all directions). PASS = net$ up in y1, y2 and y3, AND pooled avgR ≥ +1.6 SE (unpaired), AND maxDD no worse than +1.0 pt in any year.
Configs evaluated (this exp / cumulative for this param family): 2 / 2 (NEW family "post-news slot holding")
Baseline (Train, P0): y1 PF 0.961 net −123.99 DD 17.28 · y2 PF 0.965 net −115.44 DD 15.44 · y3 PF 1.035 net +107.19 DD 23.56 · 747 positions, avgR −0.0074 ± 0.0412
Best candidate (Train): none. P1a net −273.78, avgR −0.0126, Δ −0.0052 (t −0.09). P1b net −238.74, avgR −0.0115, Δ −0.0041 (t −0.07).
Robustness: neighborhood n.a. (binary arms), per-year ✗ (y1, y2 worse, y3 better), top-5 ✗ (pf_ex5 falls in y1, y2), walk-forward n.a.
Decision & rationale: both fail c1 and c2; both pass c3. Secondary month block (39 keys, not the 36 the pre-registration said: each window has 13 month keys): P1a −$141.54 ± 320 (t −0.44), P1b −$106.50 ± 325 (t −0.33). Same sign as the primary, so the power caveat is moot.

### Fidelity
F1/F2/F3 pass in all 3 years (348/328/312 records, position R list identical to REF; C0+EP 380/371/360). F4: 23 of 23 matched whole ghosts identical to the engine with protection off (5 whole ghosts had no entry in that book). F5 fast = slow (142/142, P1b armed). F6, F7 pass in every run.

### Part 1, closed positions, position-level R (all subsets below are MEASUREMENT WITH WIDE ERROR BARS except group ค)
| book | group | y1 n / net$ / PF / avgR ± SE | y2 | y3 | pooled n / net$ / PF / avgR ± SE |
|---|---|---|---|---|---|
| P0 | ก same dir | 27 / −65.87 / 0.80 / −0.112 ± 0.217 | 29 / −68.67 / 0.83 / −0.086 ± 0.209 | 18 / −7.60 / 0.95 / −0.096 ± 0.209 | 74 / −142.14 / 0.84 / −0.098 ± 0.123 |
| P0 | ข opposite | 4 / −67.83 / 0.07 / −0.698 ± 0.296 | 0 | 0 | 4 / −67.83 / 0.07 / −0.698 ± 0.296 |
| P0 | ค other | 236 / +9.71 / 1.00 / +0.012 ± 0.073 | 219 / −52.71 / 0.98 / −0.027 ± 0.077 | 214 / +114.79 / 1.04 / +0.036 ± 0.078 | 669 / +71.79 / 1.01 / +0.007 ± 0.044 |
| C0+EP | ก same dir | 35 / −100.30 / 0.78 / −0.126 ± 0.187 | 32 / −84.54 / 0.81 / −0.089 ± 0.207 | 21 / +15.77 / 1.07 / −0.014 ± 0.210 | 88 / −169.06 / 0.85 / −0.086 ± 0.116 |
| C0+EP | ข opposite | 5 / −89.04 / 0.05 / −0.735 ± 0.232 | 1 / +7.14 / — / +0.296 | 0 | 6 / −81.90 / 0.13 / −0.563 ± 0.256 |
| C0+EP | ค other | 251 / +129.43 / 1.04 / +0.034 ± 0.071 | 246 / −320.83 / 0.90 / −0.072 ± 0.070 | 248 / +459.80 / 1.14 / +0.084 ± 0.074 | 745 / +268.40 / 1.03 / +0.016 ± 0.041 |

ก − ค: P0 −0.105 ± 0.131 (t −0.80); C0+EP −0.101 ± 0.123 (t −0.82). Ghosts in P0: 34/30/24 (whole 14/5/9, remainder 20/25/15; every ghost lot 0.01). Profit cut, ghost net − close net: −$107.02 / +$113.05 / +$25.44, total +$31.47, sign flips. Descriptive only.

### Part 2, single pass vs P0
| arm | year | records | positions | net$ (Δ) | PF | avgR ± SE | maxDD% (Δ) | halts (Δ) | refused | shared |
|---|---|---|---|---|---|---|---|---|---|---|
| P1a | y1 | 319 | 249 | −205.92 (−81.93) | 0.932 | −0.012 ± 0.071 | 17.28 (+0.00) | 34 (+1) | 141 | 88.8% |
| P1a | y2 | 303 | 231 | −213.50 (−98.06) | 0.929 | −0.059 ± 0.074 | 15.72 (+0.28) | 41 (−1) | 198 | 92.2% |
| P1a | y3 | 301 | 225 | +145.64 (+38.45) | 1.048 | +0.034 ± 0.076 | 23.30 (−0.27) | 38 (−5) | 128 | 89.8% |
| P1b | y1 | 311 | 243 | −156.92 (−32.93) | 0.947 | −0.006 ± 0.073 | 17.28 (+0.00) | 33 (0) | 186 | 87.2% |
| P1b | y2 | 303 | 231 | −213.50 (−98.06) | 0.929 | −0.059 ± 0.074 | 15.72 (+0.28) | 41 (−1) | 198 | 92.2% |
| P1b | y3 | 302 | 226 | +131.68 (+24.49) | 1.043 | +0.030 ± 0.076 | 23.34 (−0.23) | 38 (−5) | 132 | 89.4% |

Why the sign is negative (exploratory, from the saved rows): P1a removed 112 positions (ΣR −12.85, avg −0.115 ± 0.103) and the refill added 69 (ΣR −15.76, avg −0.228 ± 0.128); shared positions changed by −0.45R. P1b: removed 121 (ΣR −15.61), added 73 (ΣR −17.69). Deleting group ก from P0 would read as +$142; the executed set is −$141.54, a $284 error, EXP-032 §2's ban again.

Exploratory split of P0 group ก by ghost kind, cannot change the verdict: whole n 30, avgR −0.106 ± 0.197; remainder n 44, −0.093 ± 0.160. Median ghost life whole 10/25/12 bars, remainder 3.5/15/4.

### Live window 2026-07-22 → 2026-10-22, direction only, n below rule 6's floor
P0 67 positions, −$257.64, PF 0.79, avgR −0.136, DD 10.04, 12 halts, 16 ghosts (all whole), group ก n 12, −$62.78, avgR −0.196 ± 0.350.
P1a 59, −$301.34, PF 0.72, avgR −0.178, DD 11.13, 12 halts. P1b 59, −$215.94, PF 0.80, avgR −0.145, DD 11.37, 12 halts. Direction is mixed. No entry precedes 2026-07-22 (asserted); the Test-year warm-up bars were indicator warm-up only.

### Rule notes
Rule 1 on. Rule 2: Train decided; y4 not run (`--mode val` refuses both arms); Test not run. Rule 4: pre-registered in a separate file, not the log. Rule 5: not evaluable for binary arms. Rule 6: only group ค and the full books clear 100. Rule 7: N = 2. Rule 8: nothing touched. Rule 9: this entry.
Weakness: Train is not fresh for this hypothesis (EXP-029 measured the same years). That biases toward a pass, and the arms still failed.
