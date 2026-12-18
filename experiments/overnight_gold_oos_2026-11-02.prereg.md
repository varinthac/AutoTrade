# PRE-REGISTRATION: EXP-036 gold overnight long, one-shot out-of-sample test (2026-11-02)

**Status of this file: frozen before any return, P&L or price-derived number on 2019-08-15 or later existed in this
engagement.** The harness `experiments/overnight_gold_oos_2026-11-02.py` pins this file's SHA-256 and refuses `--oos` if the
file is missing or differs. Results live in `experiments/overnight_gold_oos_2026-11-02.md`, never here. Commits are not
allowed in this engagement, so the SHA-256 is the only tamper evidence. The log entry EXP-036 carries the same hash.
**Amended once, before any window data was read:** see §18.

**Design source:** ForexTrade `reports/strategy_scout_2026-10-24_gold_only.md` §3.2, adapted to this window by the
owner-approved brief of 2026-11-02. Where this file differs from §3.2 it says so.

## 1. Family and kind of thing
NEW family **"overnight long"** on gold. Configs: 1 gating cell + 5 reported cells. One shot. `config/`, `src/`, the VPS:
untouched. **No adopt is possible from this file:** the best outcome is a statement about the effect and the owner's goal.

## 2. Hypothesis
Gold's return from the US close to the London open is positive net of cost, and the London/NY day leg is not. So a
long-overnight, flat-by-day rule beats buy-and-hold on Sharpe over the same window. Mechanism: time-zone clientele imbalance
(Asian buying in Asian hours, Western selling in London/NY hours, including dealer pre-hedging of the LBMA fixes). Nobody is
contractually forced to lose; this is the weakest class of mechanism.

## 3. Locked rule, not tunable
Long at the open of the first M15 bar at or after 16:00 America/New_York. Exit at the open of the first M15 bar at or after
08:00 Europe/London the next day. Both clocks DST-aware. Entries Monday to Thursday only. No stop, target, filter or
conditioning. Skip a night if either bar is more than 30 minutes from its target time.
Gross return of a night = `open(exit) / open(entry) - 1`.

## 4. Window and data
* Data: `D:\ForexTrade\data\processed\XAUUSD_15min_long.parquet`, SHA-256
  `f405cd5f734341216676f50188d4e5994167729ff5de22e273dae8d29250b426` (the harness refuses any other file). The harness
  reads columns `t`, `open`, `close` and `low`.
* OOS window: first entry on or after 2019-08-15, last entry before 2024-07-22.
* Rows with `t >= 2024-07-22 00:00 UTC` are excluded in the reader, cut a second time, and asserted absent. A Friday
  2024-07-19 S3 entry has no exit inside the window and is skipped.
* 2024-07-22 onward is AutoTrade's Val and Test. It is never read, in any file, for any purpose.
* **Tighter read, added here.** AutoTrade's y4 starts 2024-07-22 00:00 on its server clock, UTC+3 in July, which is
  2024-07-21 21:00 UTC. So `--oos` reads only `t < 2024-07-21 21:00 UTC`. This removes only the 8 Sunday-evening bars, whose
  sole use would have been buy-and-hold's last row. That row becomes Friday 2024-07-19. Nights are unchanged: last entry
  2024-07-18, last exit 2024-07-19 07:00 UTC. The 2024-07-22 00:00 UTC line stays as the hard assertion.
* The Wednesday 2019-08-14 night exits on 2019-08-15, belongs to neither set, and is dropped. Train's last entry is
  2019-08-13.

## 5. Costs, today's bp applied to every era
| label | bp per night | build-up |
|---|---|---|
| spread only | 0.875 | Valetax 0.35 $/oz round trip at $3,998 |
| all-in, gating | 1.765 | 0.875 + 0.593 × 6/4 (swap −0.237 $/oz/night = 0.593 bp at $3,998, triple Wednesday, 6 swap days per 4 entries) |
| IC, reported | 2.25 | as used in the 2026-11-01 NOTE |
| spec 5.2 Auditor | 2.6395 | 0.875 + 0.875 (slippage of one spread) + 0.8895 swap |

**Rule 1 note, stated plainly.** Spec §5.2 and agent rule 1 require slippage of at least one spread. G2, G3, GA and GB as
briefed carry no slippage. They are kept as briefed. The Auditor block in §8 uses 2.6395 bp so that block is spec-compliant,
and §7 adds a non-gating 2.6395 bp row. Reading G2/GA/GB as "net of everything" would be wrong.

## 6. Gates, primary cell only, on unrounded values. gross = no cost
Statistics: `x` = nightly gross series. `t = mean(x)/sd(x) × sqrt(n)`, `sd` with ddof 1.

* **G1:** gross mean ≥ 1.75 bp AND gross t ≥ 2.0. **If G1 fails the overnight-long family is CLOSED:** no other boundary,
  conditioning, DST variant or regime filter.
* **G2:** net mean > 0 at 1.765 bp.
* **G3:** overnight net Sharpe strictly greater than same-window buy-and-hold net Sharpe. Exact formula:
  * Overnight: `r_i = x_i − 1.765e-4`. `Y = (last entry − first entry in whole days)/365.25`.
    `SR_O = mean(r)/sd(r) × sqrt(n/Y)`.
  * Buy-and-hold: `C_k` = last M15 close of each UTC date in the window (`m` rows, Sunday rows included).
    `R_1 = 0`, `R_k = C_k/C_(k−1) − 1`. `Y_B = (last date − first date in days)/365.25`. `s = 0.0195 × Y_B / m`, so the full
    1.95% per year is charged across the rows. `b_k = R_k − s`. `SR_B = mean(b)/sd(b) × sqrt(m/Y_B)`. No round-trip cost on
    buy-and-hold (one 0.875 bp over the window is immaterial).
  * Consistency: 1.765 bp prices the swap at 0.593 bp, i.e. −$0.237 at $3,998. The 1.95%/yr is the same −$0.237 at about
    $4,436, the price implied by EXP-118's figure. So the two legs carry the same dollar swap at two gold prices, not the same percentage. On 0.593 bp a
    position paying every calendar night would pay 2.166%/yr. 1.95% is kept as the gating value as briefed: it gives
    buy-and-hold about 0.2%/yr less drag, which makes G3 very slightly harder. 2.166% is reported, non-gating.
* **G4:** gross mean > 1.765 bp in at least 3 of 5 consecutive 12-month slices from 2019-08-15, by entry target time:
  [2019-08-15, 2020-08-15), [2020-08-15, 2021-08-15), [2021-08-15, 2022-08-15), [2022-08-15, 2023-08-15),
  [2023-08-15, 2024-07-22). The last slice is 342 days, 23 days short. Qualifying nights: 199 / 198 / 199 / 199 / 185.
  **This replaces §3.2's "4 of 6 calendar years".** That rule assumed 2020-2025. This window is 4.93 years with partial
  calendar years at both ends, so calendar years would mix different exposures. Slices anchored to the window start were
  fixed without reference to any result. 3 of 5 (60%) is a slightly lower bar than 4 of 6 (67%).
* **G5:** the mean of `x` without its 5 largest nights ≥ 0.875 bp.
* **G6, execution artifact check:** §3.2's G6 used 2025 Dukascopy bid/ask, which lies inside AutoTrade's forbidden windows, so
  it moves. Definition: on on-disk bid/ask data inside the OOS window only, ask in and bid out, over the same dates,
  `|mean_BA − (mean_bar − 0.875 bp)| ≤ 0.5 bp`. ("Bar-based mean plus its modelled spread" is read as the modelled spread
  being charged, since ask-in bid-out pays it.) **Status fixed now: NOT RUN.** No such data exists on disk (§11). The verdict
  is capped as "execution unverified". Post-2024-07-21 data is never substituted.
* **Goal gate, 1.5× notional only, no leverage search.** `r_i = (x_i − c/1e4) × 1.5`, `E = cumprod(1 + r)`,
  `CAGR = E_last^(1/Y) − 1`, `maxDD = min(E/cummax(E) − 1)`. Copied from the 2026-11-01 script.
  * **GA:** at c = 1.765 bp, CAGR ≥ 8% and maxDD ≤ 15%.
  * **GB:** at c = 0.875 bp, CAGR ≥ 8% and maxDD ≤ 15%.

### Verdicts, fixed now, all using G1-G5
| verdict | condition |
|---|---|
| CLOSED | G1 fails |
| effect not confirmed | G1 passes, any of G2-G5 fails |
| effect confirmed, goal not met | G1-G5 pass, GB fails |
| effect confirmed, goal met only with zero swap | G1-G5 pass, GB passes, GA fails |
| effect confirmed, goal met even with swap | G1-G5 and GA pass |

G6 is reported beside the verdict and can cap it, never lift it. Because G6 is NOT RUN, every verdict other than CLOSED is
read with "execution unverified".

## 7. Reported, non-gating, declared now
* S1: 20:00 → 06:00 UTC fixed, Mon-Thu. S2: 15:00 London → 10:30 London next day, Mon-Thu. S3: primary including Friday →
  Monday (Monday 08:00 London exit; cost 0.875 + 0.593 × 7/5 = 1.705 bp). C: complementary day leg, 08:00 London → 16:00 New
  York same date, Mon-Fri (cost 0.875 bp). Buy-and-hold over the same window.
* Primary at 1× and 1.5× at 0.875, 1.765 and 2.25 bp. Per-slice table. Worst night, worst night at 1.5×. Buy-and-hold also at
  2.166%/yr and at zero swap.
* **Slippage row (Amendment 1).** Primary at 1× and 1.5× at 2.6395 bp: CAGR, maxDD, vol, Sharpe, in the notional/cost table.
  One line directly under the Verdict heading states whether 1.5× at 2.6395 bp would reach CAGR ≥ 8% and maxDD ≤ 15%,
  labelled non-gating, so that no one reads the verdict as net of slippage.
* **Era-price cost rows (Amendment 1).** Dollar-fixed cost per night, per oz: spread only $0.35; all-in
  $0.35 + $0.237 × 6/4 = $0.7055. Night i cost in bp = `dollars / entry_open_i × 1e4`, used in the §6 equity formula in place
  of the flat c. Primary at 1× and 1.5× for both: CAGR, maxDD, Sharpe, and the mean cost in bp. **This is a stress case, not
  the forward cost.** The swap dollar figure is today's and would have differed by era. Forward cost at today's price is the
  bp column.
* **Mark-to-market drawdown (Amendment 1).** `low_i` = lowest M15 low over the bars from entry_bar up to, not including,
  exit_bar. With `E_0 = 1` and `E_i` the closed equity of §6: trough of night i = `E_(i−1) × (1 + lev × (low_i/entry_open_i − 1))`,
  with no cost inside the trough. `maxDD_mtm = min_i (trough_i / max(E_0..E_(i−1)) − 1)`, compared with the §6 closed-equity
  maxDD, keeping the worse. Reported at 1.5× at 0.875 and 1.765 bp, next to the closed-equity DD. Bar lows are not cleaned and
  come from two feeds. The gating DD stays the closed-equity figure.
* These three additions are views of the primary cell, not new cells, and do not count against §13. **None of them can change
  or rescue any verdict, and none of them enters G1-G6, GA or GB.**
* A non-gating cell cannot rescue a failed gate, and none can be promoted from this run.

## 8. Auditor gates, Rule 8: reported exactly, never modified
Evaluated at 2.6395 bp (spec-compliant) and, for comparison, 1.765 bp. Max DD shown at 1× and 1.5×.
* AutoTrade `config/base.yaml` `auditor.promotion`: PF ≥ 1.3, maxDD ≤ 15%, trades ≥ 200, PF excluding top 5 ≥ 1.0.
* ForexTrade `config/rules_gold.yaml` `auditor`, the set §3.2 cites: trades ≥ 100, PF ≥ 1.30, maxDD ≤ 15%, top-5-removed
  PF ≥ 1.10, avgR ≥ 0.15. The rule has no stop, so R is undefined and avgR counts as **not evaluable, not passed**.

**PF is expected to fail 1.30.** A pass in §6 with an Auditor fail reads **"not promotable under current gates"**. Nothing
here may be used to relax a gate.

## 9. Window fact, verified from `D:\ForexTrade\data\processed\splits.json`
XAUUSD validation 2019-08-14 05:51 → 2023-02-02 00:48; test 2023-02-02 00:48 → 2026-07-23 19:45. So this window is all of
ForexTrade's splits.json Validation except its first 18 hours, plus about 18 months of its splits.json Test
(2023-02-02 → 2024-07-21). It is also 2020-01-01 → 2024-07-21 of the 2020-2025 Validation convention of ForexTrade's gold
harness (EXP-087/090/139), and its first 4.5 months sit in that convention's Train. **Running this spends the window for
this family.** AutoTrade Val and Test are untouched. AutoTrade's Train (2021-07-22 → 2024-07-21) lies inside the window; that
is a different family.

## 10. Prior inspection of this block, stated plainly
Overnight block itself: every recorded measurement is Train: M1Project EXP-015, ForexTrade
`scripts/scout_overnight_peryear_train.py`, and this repo's 2026-11-01 NOTE. That ForexTrade script computes returns over the
whole file in memory and keeps only entries before 2019-08-14 05:51; by its code nothing later is printed. A grep of the
AutoTrade and ForexTrade logs finds no measurement of this block on any date in the window.

Not untouched, however. Clock-slot scans ran across this window and include slots inside the overnight block:
* M1Project EXP-005: 279 London-clock 5-minute slots on ForexTrade M5, 2009-2026, post-hoc.
* M1Project EXP-006: 277 London 5-minute slots on Train+Validation to 2023-02. Published top slots include 23:00 and 23:05
  London.
* M1Project EXP-008: all 1,440 minutes × 3 clocks on Train+Validation to 2023-02, and SGE legs. Published: 10:15→10:20
  Shanghai, POST-launch 2016-04 → 2023-02, +0.475 bp, t +5.56. `scratch/exp008/minute_scan.csv` stays on disk; it was not
  opened for this work.
* M1Project EXP-013 spent "gold Test" (2023-02-02 onward) on the LBMA short, a day-leg family.
These were single short slots, not a 16-hour aggregate, and their selections concerned other hypotheses. But they mean the
window is not virgin for the session-clock family.

Buy-and-hold: ForexTrade EXP-087 and later entries record that 2020-2025 was a gold bull market, and this repo's D1 NOTE of
2026-11-01 discloses a full-history run. So the G3 comparator's rough size was known before this registration.

## 11. Non-P&L data audit, timestamps and flags only
Script `experiments/overnight_gold_oos_2026-11-02_audit.py`, output `_audit_out.txt`. Findings fixed here:
* File: 412,481 rows; 365,054 before the cut; no duplicates; on the 15-minute grid. Metadata `clock_convention` =
  `broker=NY+7; histdata=Athens-7; fixed 2026-10-04`. Timestamps identical to the 2026-10-04 rebuild; the 2026-10-05 change
  touched only `spread_oz` on HistData rows. 336 window timestamps differ from the pre-fix file.
* **Clock in the window:** Sunday first bar 18:00 New York and Friday last bar 16:45 New York in every year 2019-2024, on both
  feeds. The daily gap starts at 17:00 New York in summer, winter and DST-mismatch weeks, 94-100% of days. All 21 off-standard
  closures are holidays or Good Friday, plus one missing first bar on 2023-04-02. No independent UTC reference exists inside
  the window (Dukascopy starts 2025-01-01), so this rests on session structure.
* **Source change inside the window:** HistData bid M1 resampled to M15 before 2022-04-28 20:45 UTC; MT5 broker M15 from
  2022-04-28 22:00 UTC. The feeds differ; both label bars by open time. The manifest does not name the broker.
* **Nights:** 1,029 Mon-Thu calendar nights, **980 qualify**, 49 dropped (41 entry, 10 exit, 2 of them both: US holidays,
  Christmas, New Year and Good Friday). Every qualifying night is exactly on target (offset 0). 539 on HistData, 441 on MT5. One night
  straddles the seam (entry 2022-04-28 20:00, exit 2022-04-29 07:00 UTC); it stays in, because the rule has no such exclusion.
* **On-disk bid/ask inside the window: none.** Dukascopy M1 ASK/BID begin 2025-01-01. Dukascopy tick and probe files, and
  Valetax ticks, are 2025-2026. HistData M1 is one-sided. MT5 bars and M1Project `spread_M15_2022_2026.parquet` carry a bar
  spread, not quotes.
* **Train reference caveat (Train only, does not touch the window).** In 2009-2018 the corrected file's DST-mismatch weeks are
  one hour late: the range profile correlates 0.988 with normal weeks at −1 h and 0.553 at zero. The change sits between
  2018-10-28 and 2019-03-10. The Train primary is +4.70 bp, t 5.16 on this file and +4.64 bp, t 5.05 on the pre-fix file.
  The reference numbers stay as briefed.

## 12. Power, from Train sigma (41.73 bp) and n = 980, no OOS sigma
SE = 1.33 bp, so G1's t ≥ 2.0 needs a mean of at least 2.67 bp and binds before the 1.75 bp floor.

| true mean | t | P(G1) | net t at 1.765 | P(G2) | P(G4) |
|---|---|---|---|---|---|
| +3.3 bp | 2.48 | 0.68 | 1.15 | 0.88 | 0.83 |
| +4.7 bp | 3.53 | 0.94 | 2.20 | 0.99 | 0.97 |

§3.2 assumed σ 55-65 bp for a higher-volatility era, without measuring it. Purely as that assumption: t 1.6-1.9 and P(G1)
0.34-0.45 at +3.3 bp; t 2.3-2.7 and P(G1) 0.60-0.75 at +4.7 bp. These are single-gate figures, not joint ones.
G3 compares two Sharpe point estimates over 4.93 years; the SE of one annual Sharpe is about 0.45. **A null on G2 or G3 is
weak evidence.** A pass is not proof either.
Goal arithmetic: at about 199 nights a year and Train sigma, 8%/yr at 1.5× needs a gross mean near 4.5 bp at 1.765 cost and
3.6 bp at 0.875 cost, before the 15% DD limit. On Train, the same code gives GA fail (DD −17.9%) and GB a narrow pass
(DD −14.7%), so the goal gate is demanding even if the effect is real.

## 13. Multiple-testing budget
One gating cell, five reported cells (S1, S2, S3, C, buy-and-hold). Cumulative in this family in this repo: 3 Train cells
(2026-11-01) + 6 here = 9, below rule 7's 20. **The Train result is not independent:** M1Project EXP-015 had seen this block
inside a 695-cell family, and selection was applied there (t 5.85 vs hurdle 2.95). G1's t ≥ 2.0 is the single-confirmatory-cell
convention and is valid only because one cell gates. The primary was fixed by mechanism, not picked as the scan maximum (that
is S1).

## 14. Priors, written before the run
From the report: about 25% that G1-G5 all pass; about 95% that PF < 1.30. Both were written for §3.2's six-year window and
are not revised.

## 15. Known limits
* Gating costs are today's bp applied to all eras. Gold traded well below $3,998 throughout the window, so a dollar-fixed
  spread and swap would be larger in bp. This is now measured by the non-gating era-price rows (§7), as a stress case. The swap
  remains a flat nominal figure and ignores each era's rates, in both the gating costs and those rows.
* No slippage in the gating costs (§5). This is now shown by the non-gating 2.6395 bp row and the line under the Verdict (§7).
  No real-quote check (G6).
* Swap treatment differs between the legs by gold price (§6, G3). Why Valetax charges this swap is unknown.
* No stop, so the 2% daily brake does not apply: a single night can exceed it. Train worst night −2.15%, −3.23% at 1.5×.
* The gating maxDD is measured at nightly exits with no intra-night mark-to-market, and its peak series starts at the first
  night's close. Both copy the 2026-11-01 script, and both understate DD. The non-gating MTM row (§7) now measures the first
  effect, at M15-low resolution. The model re-levers nightly; real lots are discrete.
* Two data feeds, one seam, 18 months of the window already spent for another family (§10).

## 16. Execution rules
* One run. `--oos` claims the results file before reading data. If it crashes, the file stays and blocks a re-run until the
  owner reviews it; any re-run is disclosed.
* The harness changes in no way after this freeze except for a bug that stops it from running, and any such change is
  disclosed with old and new hash. Amendment 1 (§18) was made before the run, under this rule's disclosure.
* After the run, nothing in this file changes. Results and any reading go in the results file and the log.
* Whatever the verdict, no config or src change follows from this file.

## 17. Rule notes
Rule 1: §5, §8. Rule 2: window fixed in §4; AutoTrade Test untouched. Rule 3: no parameter varied. Rule 4: this file and
EXP-036. Rule 5: not applicable, no candidate is chosen; S1 and S2 are read as neighbours only. Rule 6: n = 980, every slice
above 100. Rule 7: §13. Rule 8: §8. Rule 9: every outcome is logged. Rule 10: no spec bound involved. Rule 11: no config write.

## 18. Amendment 1, 2026-11-02, made before any window data was read
**Why.** After line-by-line review of Stage 1, the coordinator decided the three questions raised in the Stage 1 report
(slippage, era-price cost, mark-to-market drawdown). The decision: all three become reported rows. No gate moves, and nothing
from the window had been seen.
**Changed.** §7 gains three non-gating items. §4 adds the column list. §5, §15 and §16 are updated to match. This section is
new. G1-G6, GA, GB, the verdict table, the costs that gate, the window, the slices and the read cuts are unchanged.
**State of the window at amendment time.** No return, P&L, price or price-derived number on 2019-08-15 or later had been read.
`--oos` had not been run. `overnight_gold_oos_2026-11-02.md` and `_nights.csv` did not exist. Beyond Train, the only new look
at the file is the footer's per-column `null_count` (metadata, all zero), checked so the `low` code cannot fail on a missing
value. The footer's min/max statistics were not printed.
**Hashes.** Before this amendment: prereg `fe073425e28495bddb0931abc2f99ce531acd0e40dc5b2f0332c69647f4452f0`, harness
`27d32ec54b12acf3b1a449e3a026b0cf361f361922135f8fa68c14f19bec4260`. A file cannot contain its own hash, so the amended prereg
hash is pinned in the harness constant `PREREG_SHA256` and recorded in log entry EXP-036, with the amended harness hash.
