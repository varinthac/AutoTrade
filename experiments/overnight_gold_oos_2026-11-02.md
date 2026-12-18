# EXP-036 RESULTS, gold overnight long, one shot, 2019-08-15 -> 2024-07-21

prereg sha256 377e790733157e2160e043a8bbc38510881f7d7241647dc764e984f9146fa916
data sha256 f405cd5f734341216676f50188d4e5994167729ff5de22e273dae8d29250b426
harness sha256 7bb92aa2ffdc4a564c9fdcf6f11b5ad38203268938ba37752cb722ab52f11dc7
run at 2026-11-01T17:51:37.109202+00:00
bars 116,450, first 2019-08-15 00:00:00+00:00, last 2024-07-19 20:45:00+00:00
nights 980, first entry 2019-08-15 20:00:00+00:00, last entry 2024-07-18 20:00:00+00:00

## Verdict: effect not confirmed
Non-gating: 1.5x at 2.6395 bp (spread + 1 spread slippage + swap) WOULD NOT reach CAGR >= 8% and maxDD <= 15%: +1.32%/yr, DD -15.60%. The verdict above is not net of slippage.
G6 NOT RUN: no on-disk bid/ask inside the window. Execution unverified; this caps the verdict and cannot lift it.

## Gating cells, primary only
| gate | definition | value | result |
|---|---|---|---|
| G1 | gross mean >= 1.75 bp AND t >= 2.0 | +3.192 bp, t 2.583 | PASS |
| G2 | net mean > 0 at 1.765 bp | +1.427 bp | PASS |
| G3 | overnight net Sharpe > B&H net Sharpe | 0.520 vs 0.543 | FAIL |
| G4 | gross > 1.765 bp in >= 3 of 5 slices | 4 of 5 | PASS |
| G5 | gross without the 5 best nights >= 0.875 bp | +2.323 bp | PASS |
| G6 | bid/ask execution check | NOT RUN | capped |
| GA | 1.5x at 1.765 bp: CAGR >= 8%, maxDD <= 15% | +4.00%/yr, DD -14.01% | FAIL |
| GB | 1.5x at 0.875 bp: CAGR >= 8%, maxDD <= 15% | +6.80%/yr, DD -13.21% | FAIL |

## Per-slice table, primary, gross
| slice | n | mean bp | t | above 1.765 |
|---|---|---|---|---|
| 2019-08-15 -> 2020-08-15 | 199 | -1.51 | -0.41 | False |
| 2020-08-15 -> 2021-08-15 | 198 | +2.96 | +1.11 | True |
| 2021-08-15 -> 2022-08-15 | 199 | +1.79 | +0.73 | True |
| 2022-08-15 -> 2023-08-15 | 199 | +4.38 | +1.77 | True |
| 2023-08-15 -> 2024-07-22 | 185 | +8.73 | +3.86 | True |

## Reported, non-gating: notional and cost
| notional | cost bp | CAGR | maxDD | vol | Sharpe |
|---|---|---|---|---|---|
| 1.0x | 0.875 | +4.56% | -8.95% | 5.46% | 0.845 |
| 1.0x | 1.765 | +2.73% | -9.51% | 5.46% | 0.520 |
| 1.0x | 2.25 | +1.74% | -9.81% | 5.46% | 0.343 |
| 1.0x | 2.6395 | +0.96% | -10.47% | 5.46% | 0.201 |
| 1.5x | 0.875 | +6.80% | -13.21% | 8.19% | 0.845 |
| 1.5x | 1.765 | +4.00% | -14.01% | 8.19% | 0.520 |
| 1.5x | 2.25 | +2.51% | -14.44% | 8.19% | 0.343 |
| 1.5x | 2.6395 | +1.32% | -15.60% | 8.19% | 0.201 |

## Reported, non-gating: era-price cost, stress case
Stress case, not the forward cost. The cost is dollar-fixed per oz, so it is larger in bp when gold was cheaper. The $0.237 swap is today's
figure and would have differed by era. Forward cost at today's price is the bp column in the table above. This table cannot change any verdict.

| cost | $/oz per night | notional | mean cost bp | CAGR | maxDD | Sharpe |
|---|---|---|---|---|---|---|
| spread only | 0.35 | 1.0x | 1.916 | +2.42% | -9.69% | 0.465 |
| spread only | 0.35 | 1.5x | 1.916 | +3.54% | -14.27% | 0.465 |
| all-in | 0.7055 | 1.0x | 3.862 | -1.47% | -17.82% | -0.244 |
| all-in | 0.7055 | 1.5x | 3.862 | -2.31% | -25.81% | -0.244 |

## Reported, non-gating: mark-to-market drawdown at 1.5x
Uses the lowest M15 low of each night. Gating DD stays the closed-equity figure. Bar lows are not cleaned and come from two feeds.

| cost bp | closed-equity maxDD | MTM trough vs prior peak | worse of the two | night of MTM trough |
|---|---|---|---|---|
| 0.875 | -13.21% | -14.08% | -14.08% | 2020-08-11 20:00:00+00:00 |
| 1.765 | -14.01% | -15.02% | -15.02% | 2020-08-11 20:00:00+00:00 |

## Reported, non-gating: other cells
| cell | n | gross bp | sd bp | t | cost bp | net bp |
|---|---|---|---|---|---|---|
| primary 16:00 NY -> 08:00 London, Mon-Thu | 980 | +3.192 | 38.69 | +2.583 | 1.765 | +1.427 |
| S1 20:00 -> 06:00 UTC fixed, Mon-Thu | 980 | +1.742 | 35.22 | +1.548 | 1.765 | -0.023 |
| S2 15:00 London -> 10:30 London next day, Mon-Thu | 1011 | +3.582 | 69.00 | +1.651 | 1.765 | +1.817 |
| S3 primary including Fri -> Mon | 1218 | +3.369 | 40.49 | +2.903 | 1.705 | +1.663 |
| C day leg 08:00 London -> 16:00 NY same date, Mon-Fri | 1232 | +0.203 | 85.92 | +0.083 | 0.875 | -0.672 |

## Buy-and-hold, same window
| swap treatment | CAGR | maxDD | Sharpe |
|---|---|---|---|
| 1.95%/yr (gating, G3) | +7.50% | -24.68% | 0.543 |
| 2.166%/yr (0.593 bp every calendar night, non-gating) | +7.27% | -25.04% | 0.529 |
| none (non-gating) | +9.62% | -21.37% | 0.669 |

## Tail
worst night -2.07%, at 1.5x -3.11%, date 2020-03-17 20:00:00+00:00
best night +2.88%, nights worse than -1%: 9, worse than -2%: 1
nights by entry feed: HistData 539, MT5 441

## Auditor gates, reported exactly, never modified
AutoTrade config/base.yaml auditor.promotion and ForexTrade config/rules_gold.yaml auditor. R is undefined without a stop,
so avgR >= 0.15 is not evaluable and counts as not passed. PF was expected to fail 1.30 before this run.

| cost bp | n | PF | PF ex-top-5 | net ex-top-5 bp | maxDD 1x | maxDD 1.5x |
|---|---|---|---|---|---|---|
| 2.6395 | 980 | 1.040 | 0.977 | -0.316 | -10.47% | -15.60% |
| 1.7650 | 980 | 1.107 | 1.042 | +0.558 | -9.51% | -14.01% |

At the spec 5.2 cost (2.6395 bp, spread + 1 spread slippage + swap):
- AutoTrade: PF >= 1.30 FAIL; maxDD <= 15% at 1.5x FAIL; trades >= 200 PASS; PF ex-top-5 >= 1.0 FAIL
- ForexTrade: n >= 100 PASS; PF >= 1.30 FAIL; maxDD <= 15% at 1.5x FAIL; top-5-removed PF >= 1.10 FAIL; avgR >= 0.15 NOT EVALUABLE
A pass above with an Auditor fail reads: not promotable under current gates.
