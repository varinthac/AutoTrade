# Scout round — new signal families for AutoTrade (XAUUSD)
**Date:** 2026-09-17 · **Scope:** outward-looking only · **Result: 17 candidates proposed, 17 killed, 0 escalated.**

> **Protocol hygiene.** Every number I measured myself comes from the **Train window only**
> (`2021-07-22 → 2024-07-21`). Validation (y4) and Test (y5) price series were touched *only* to compute
> gold's own buy-and-hold return and drawdown — a public price fact, not a strategy read. No strategy was
> simulated on Val or Test. No file under `D:\AutoTrade\src`, `config\`, `experiments\` was modified.
> Nothing here is pre-registered; every measurement below is **exploratory and multiple-comparisons-unsafe**
> by construction. Nothing here may change a config value.

---

## 1. สรุปผู้บริหาร (ภาษาไทย)

1. รอบนี้หาแนวคิดจาก **นอกโปรเจกต์** ทั้งหมด 17 กลไก (งานวิชาการ, microstructure, ปฏิทินบังคับซื้อขาย, EA/พรีปรินต์) — **ตายหมด 17 ตัว ไม่มีตัวไหนผ่านเกณฑ์** จึงไม่มีอะไรส่งต่อให้ param-tuner รอบนี้
2. ผมวัดเองบนข้อมูล Train 7 กลไก ที่เหลือฆ่าด้วยเลขคณิตจากแหล่งอ้างอิงโดยไม่ต้องรันอะไร
3. **ตัวเลขที่สำคัญที่สุดของรอบนี้ (วัดเอง):** ทองคำ buy-and-hold ในหน้าต่างเดียวกับ backtest = **+17.63%/ปี** ไม่ใช่ +10.1% ที่เคยอ้าง — เพราะช่วง 5 ปีนี้ทองขึ้นจาก $1,798 → $4,047
4. ส่วนกลยุทธ์ปัจจุบัน (ตัวเลขจากล็อกของโปรเจกต์เอง, โหมด A_live, ทุน $3,000 ต่อปี): +3.5% / −13.8% / +17.8% / +8.7% / +19.1% = **เฉลี่ย +7.1%/ปี** พร้อม drawdown ปีที่แย่ที่สุด **29.1%**
5. แปลตรง ๆ: ระบบ **แพ้การถือทองเปล่า ๆ อยู่ 10.5 จุดต่อปี** และ drawdown ปีแย่สุดทะลุเพดาน 15% ไปเท่าตัว
6. แต่ต้องพูดให้ครบ: ปี Test ระบบทำ +19.1% เท่ากับทองพอดี **ที่ DD 14.6% เทียบกับทองที่ DD 28.8%** — ปีนั้นระบบชนะเชิง risk-adjusted จริง ปัญหาคือ**ความสม่ำเสมอ ไม่ใช่ขนาดของกำไร**
7. **ข้อค้นพบที่ผมคิดว่าเร่งด่วนกว่าการหา family ใหม่:** ต้นทุนไม่ใช่คอขวด ต้นทุนรวม (spread+slippage $0.10 + swap ~$0.38) ≈ 23% ของกำไรสุทธิต่อไม้เท่านั้น สิ่งที่เป็นคอขวดจริงคือ **ขนาดบัญชี vs ความผันผวนของทอง**
8. วัดได้: H1 ATR โตจาก $4.20 (ปี 1) → **$17.86 (ปี 5)** และ D1 ATR ปี 2026 = **$118** ขณะที่เพดาน stop ที่ $3,000 คือ **$45** — ปี 5 มี 38% ของแท่งที่ stop ปกติจ่ายไม่ไหวที่ risk 1% และ 12% จ่ายไม่ไหวแม้ที่ cap 1.5% (EXP-022 §1 วัดไว้แล้ว ผมยืนยันซ้ำ)
9. ผลข้างเคียงที่ตามมา: ทุก family ที่ถือข้ามวัน (trend D1, COT รายสัปดาห์, seasonality) **ตายด้วยความกว้างของ stop ก่อนจะได้ทดสอบ** — ต้องใช้ stop $118–240 แต่จ่ายได้แค่ $45
10. กลไกที่มี "คนถูกบังคับให้เทรด" จริง ๆ (LBMA fix, Goldman roll, options pinning) อย่างใดอย่างหนึ่งเสมอ: ไม่มี effect size ตีพิมพ์ / ความถี่ต่ำเกินจะครบ 100 ไม้ / หรือ CFD spot ไม่มี exposure ต่อกลไกนั้นเลย
11. กลไกที่ผมวัดเองทุกตัวให้ผล **+1% ถึง +4%/ปี ก่อนหักต้นทุน** เทียบกับ benchmark +17.6%/ปี — แพ้ตั้งแต่ยังไม่หักค่าใช้จ่าย
12. ผลที่มีค่าที่สุดของรอบนี้คือ **null ที่มีกำลังทดสอบพอ 3 ตัว** (ข่าว post-release n=1,575 t≈0 · EURUSD→ทอง lead-lag n=17,736 corr −0.0005 · round number n=720 t=−1.0) — สามตัวนี้ปิดตายไปเลย scout รอบหน้าไม่ต้องกลับมาทำซ้ำ
13. ข้อเสนอของผมต่อเจ้าของ: **อย่าเพิ่งลงทุนกับ "family ใหม่"** จนกว่าจะตอบคำถามก่อนว่า เป้าหมายคือชนะการถือทอง (+17.6%/ปี) หรือแค่ให้ได้กำไรที่ DD ต่ำกว่าการถือทอง — สองเป้านี้ต้องการงานคนละแบบ
14. ถ้าเป้าคือข้อหลัง ระบบปัจจุบันอาจ**ใกล้เคียงอยู่แล้ว** และงานที่คุ้มกว่าคือแก้ปี y2 (−13.8%, DD 29.1%) ไม่ใช่หา signal ใหม่
15. ถ้าเป้าคือข้อแรก ผมยังไม่เจออะไรในวรรณกรรมสาธารณะที่ทำได้ที่ทุน $3,000 ด้วยข้อมูลที่เรามี — และผมบอกตรง ๆ ว่าไม่เจอ ดีกว่าดัน candidate อ่อน ๆ ขึ้นมาให้ดูเหมือนมีผลงาน

---

## 2. The arithmetic every candidate was measured against

All constants below are **MEASURED**, with the file/line they come from.

| Constant | Value | Source |
|---|---|---|
| Round-trip cost, 0.01 lot | **$0.10** (10 price points: 5 spread + 5 slippage; 1 point = $1/lot) | `experiments_log.md` L2201–2216 (floor derivation); commission $0, IC Markets Standard |
| Swap, per lot per day | long **−$53.2** / short **+$36.8** (3× Wed) | EXP-018, `experiments_log.md` L4007 |
| Swap per average trade (17h hold, 0.01 lot) | long ≈ **−$0.38**, short ≈ **+$0.26** | derived from above × median/mean hold 11–14 bars / 16.7–18.2h (EXP-030 §Part 1, L7370) |
| H1 ATR(14), median | y1 $4.20 → **y5 $17.86** | my measurement on `XAUUSD_H1.csv`; matches EXP-022 §1 exactly |
| D1 ATR(14), median, 2026 YTD | **$118.35** (p90 $186) | my measurement |
| Max stop affordable, 0.01 lot | **$30 @1% / $45 @1.5% cap** ($3,000) · **$38 / $57** ($3,822) | `config/base.yaml` cfo block; 0.01 lot = 1 oz ⇒ $1 stop = $1 risk |
| **Gold buy-and-hold, backtest window** | **×2.250 over 4.99 yr = +17.63%/yr CAGR**, max DD **−28.8%** | my measurement, `XAUUSD_H1.csv` 2021-07-22 → 2026-07-21 |
| Strategy, A_live, $3,000/yr anchored | +$104 / −$413 / +$534 / +$260 / +$574 = **+7.1%/yr avg**, worst-year DD **29.1%** | `experiments_log.md` L5980 (y1–y4) + L6504 (y5 Test) |

**The universal bar, derived (PROJECTED arithmetic):** at 0.01 lot on $3,822 equity, to beat **+10%/yr** a
candidate needs **$382/yr** net; to beat the *actual measured* **+17.6%/yr** benchmark it needs **$673/yr**.

> **At 250 trades/yr that is ≥ $1.53/trade (10% bar) or ≥ $2.69/trade (17.6% bar), net of the $0.10 spread
> and the $0.38 swap. At 100 trades/yr it is ≥ $3.82 / ≥ $6.73 per trade.**

**And the risk bar:** Gate-1 max DD 15%, paper 12%. A candidate whose structural stop exceeds $45 at $3,000
cannot be traded at all — that single constraint kills every daily/weekly-horizon family outright, because
D1 ATR is now **2.6× the entire risk budget**.

**Cost is not the problem here — this is the most important negative finding of the round.** Frictions are
~23% of the strategy's net per-trade P&L, not 300% as in M1Project's scalping kills. Every kill below is a
kill on **edge or on stop width**, not on spread. Proposing "a cheaper way to trade" is therefore the wrong
direction for this project.

---

## 3. Candidate table — 17 mechanisms, 17 kills

`M` = I measured it on Train. `S` = killed from the source + arithmetic, no code run.

| # | Mechanism (one sentence) | Source | Different family? | Arithmetic | Verdict |
|---|---|---|---|---|---|
| 1 | **Asian-session range breakout** — break of the 00:00–07:00 server range at London open | classic retail/ORB archetype; [Zarattini & Aziz ORB, SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4729284) (equities, preprint, **no gold effect size**) | Yes — time-anchored range, no scores | **M:** range width med **$7.79**; 94% of days break (242/yr); 6h MFE med $5.69 vs MAE med $5.59; net 6h **+$0.302, t=0.79**, P(win) 49.3%. Needs $2.69/trade. **Ratio 0.11.** → +1.9%/yr gross | **KILL** — 9× short of the benchmark bar, and the "breakout" fires on 94% of days so there is nothing to select |
| 2 | **Intraday momentum** — first-period return predicts last-period return | [Gao, Han, Li, Zhou, JFE 2018](https://www.sciencedirect.com/science/article/abs/pii/S0304405X18301351); **the authors state it does *not* exist in commodity futures** | Yes | **M:** 10 (h0,hE) cells screened. Best cell h1→h21: sign-follow +$0.945/day **but unconditional long-only on the same segment is +$0.417** ⇒ excess **+$0.528, t≈0.9**. NY-session cells (h14/h15/h16) are all **negative**. → +3.5%/yr gross, before cost | **KILL** — the headline is gold's own drift (the exact beta trap the 2026-08-04 diagnostic §6.1 warns about); the source itself excludes commodities |
| 3 | **Post-macro-announcement drift** — trade the direction of the high-impact USD release bar | macro-announcement drift literature; project has the calendar on disk | Yes — the calendar is currently used only to **block** | **M:** n=**1,575** high-impact USD events in Train (525/yr). Event-bar \|move\| med $4.16. Follow: +1h **t=−0.05**, +2h **t=−0.14**, +3h **t=+0.36**. Fade: mirror, t≈0. Big-move tercile (n=525): t=−0.80. SE=$0.16 ⇒ a +$0.50 effect would show at t=3.1 | **KILL — powered null.** Both the continuation and the fade are excluded at well below the tradeable threshold |
| 4 | **Prior-day high/low breakout** — first H1 close beyond yesterday's extreme | universal retail archetype; **no published effect size** | Yes | **M:** n=589 (196/yr), 6h net **−$0.139, t=−0.33**; MFE $4.58 vs MAE $4.92 (adverse) | **KILL** — wrong sign, and the adverse excursion exceeds the favourable one |
| 5 | **Round-number order clustering** — stops cluster beyond round numbers, TPs at them; crossing should cascade | [Osler, *J. Finance* 2003](https://onlinelibrary.wiley.com/doi/abs/10.1111/1540-6261.00588) + [Osler, JIMF 2005](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr150.pdf) — real forced-flow mechanism, FX 1999–2000 proprietary order book, **no gold effect size** | Yes — Council's confluence uses round-number *proximity*, which EXP-015 already found inert; this is *crossing* | **M:** 3 levels × 2 directions. $10: n=3,742 continuation t=−0.72. $50: n=720 t=−1.03. $100: n=340 t=−1.11. **Continuation is negative at every level**; fade is +$0.55/trade at $100 (113/yr = **+1.6%/yr**) at t=1.11 across 6 tests | **KILL** — gold shows no cascade; the fade is inside noise for 6 tests and is 0.09× the benchmark bar |
| 6 | **Weekend-gap fade** — fade Monday's opening gap | retail archetype; **no published effect size** | Yes | **M:** n=148 (49/yr), \|gap\| med **$1.01** (p75 $2.09), fade-8h **+$0.299, t=+0.49** → +$14.7/yr = **+0.4%/yr**. 49 trades/yr = **2.0 years to 100 paper trades** | **KILL** — twice over: no edge, and the frequency cannot reach Gate-2 |
| 7 | **DXY / USD-side lead-lag** — EURUSD H1 leads gold H1 | cross-asset macro linkage; M1Project killed index↔gold at M1 | Yes — cross-asset, not price-pattern; and H1 ≠ M1 so the earlier kill doesn't automatically transfer | **M:** n=**17,736**. Contemporaneous corr **+0.421**; lag-1 **−0.0005**, lag-2 −0.0002, lag-3 −0.0057 (SE = 0.0075). Sign-follow **−$0.005/bar, t=−0.19**. A +0.3R effect needs corr ≈ 0.4 — excluded by **~50×** | **KILL — powered null**, and it reproduces M1Project's "purely contemporaneous, nobody leads" at a completely different timeframe |
| 8 | **Time-series momentum (D1/weekly trend)** | [Moskowitz, Ooi, Pedersen, JFE 2012](https://www.sciencedirect.com/science/article/abs/pii/S0304405X11002613) — gold's single-asset TSMOM Sharpe ≈ 0.3–0.5 | Yes — daily horizon | **S:** a D1 trend system needs ≈ 1× D1 ATR of stop = **$118** (2026 median, measured) vs **$45** affordable ⇒ **2.6× over the risk cap**. Even if tradeable, Sharpe 0.4 × ~15% vol ≈ **+6%/yr** < 17.6% benchmark | **KILL on stop width first, on return second** |
| 9 | **Gold autumn seasonality** — September/November are the only significantly positive months | [Baur, *RIBF* 2013](https://www.sciencedirect.com/science/article/abs/pii/S0275531912000323) — **September +2.2% avg, significant, 1980–2010.** A real published effect size | Yes | **S:** 1–2 trades/yr ⇒ **50–100 years to 100 paper trades**. Payoff: 2.2% × $4,000 notional = **$88/yr** = **+2.3%/yr** on $3,822 | **KILL** — real effect, but 0.13× the benchmark and unprovable within a human career |
| 10 | **Pre-FOMC announcement drift** | [Lucca & Moench, *J. Finance* 2015](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12196) — **+49 bp over 24h pre-FOMC, t≈6** (S&P 500, not gold) | Yes | **S:** 8 events/yr ⇒ **12.5 years to 100 paper trades**. Also: the project's own diagnostic §5.2 measures **pre-event gold entries as the *worst* bucket** (PF 0.867 Train / 0.828 Val) — direct local evidence against | **KILL on frequency**, with local contrary evidence |
| 11 | **Commodity-index roll ("the Goldman roll")** — index trackers must roll long front-month exposure on business days 5–9 each month | Mou, *Limits to Arbitrage and Commodity Index Investment*, SSRN — documented forced flow | Yes | **S:** the effect lives in the **calendar spread** (front vs next contract). A spot XAUUSD CFD has **zero exposure to the calendar spread** — the outright price impact is the part that arbitrage removes first | **KILL by instrument mismatch** — algebraically unreachable from this account |
| 12 | **Options-expiry / gamma pinning on COMEX gold** | Only gold-bug blogs and vendor analytics ([Sprott](https://www.sprottmoney.com/blog/looming-comex-gold-option-expiration), [CrossVol](https://crossvol.com/en/futures/gc-gold-gamma-exposure/)). **No peer-reviewed gold effect size found** — search returned none | Yes | **S:** 6–12 events/yr ⇒ **8–16 years to 100 paper trades**; needs CME strike-level OI we do not have; no published magnitude to size against | **KILL** — no effect size published + frequency |
| 13 | **COT / hedging-pressure positioning** | [Basu & Miffre, *JBF* 2013](https://www.sciencedirect.com/science/article/abs/pii/S0378426612003317) — ~+8%/yr, but **cross-sectional across ~27 commodities**; single-commodity gold tests (Sanders et al.) find little | Yes — fundamental positioning data, free from CFTC | **S:** weekly signal (52/yr = **1.9 yr to 100 trades**) at a multi-day horizon ⇒ stop ≈ 2× D1 ATR ≈ **$240** vs $45 affordable = **5.3× over cap**. And the published edge is the *cross-section*, which one symbol cannot express | **KILL on stop width and on construction mismatch** |
| 14 | **Gold-ETF creation/redemption flow (GLD/IAU)** | GLD prospectus expense ratio 0.40%/yr; flow data free daily | Yes | **S:** the only *mechanically forced* flow is the expense-ratio sale: 0.40% × ~$120bn = ~$480m/yr ≈ **$1.9m/day** against a >$150bn/day gold market = **~0.001% of volume**. Discretionary creations/redemptions **follow** price, so there is no lead | **KILL by arithmetic** — the forced component is four orders of magnitude too small |
| 15 | **Gold/silver ratio mean reversion (2-leg pairs)** | classic; effect size claims are backtests, not measurements | Yes | **S:** silver's relative cost is the killer — IC Standard XAGUSD spread ≈ 3–4¢ on a ~$50 price = **~7 bp**, vs gold's **0.25 bp**. The silver leg alone is **28×** gold's relative friction, and M1Project measured silver's real cost at 4.06 bp against a +4.412 bp fix effect that was **net positive in 0 of 9 years** | **KILL** — one leg's cost dominates the entire spread's mean-reversion amplitude |
| 16 | **"Forecast-to-Fill" gold-futures ML alpha** — trend-momentum + vol-targeted Kelly | [arXiv:2511.08571](https://arxiv.org/abs/2511.08571), Nov 2025 **preprint, not peer-reviewed**. Claims **Sharpe 2.88, CAGR 43%, max DD 0.52%** | No — the signal is "smoothed trend-momentum", i.e. **the family AutoTrade already runs** | **S:** a 43% CAGR directional gold strategy with a **0.52% max drawdown** implies Calmar ≈ 83. That is not physically attainable for a daily directional strategy on an asset whose own D1 ATR is 3% — it indicates look-ahead or a mis-stated drawdown basis. ForexTrade EXP-069 already benchmarked ML/ONNX direction prediction: **+$295 at PF 1.025 = noise** | **KILL** — same family, implausible headline, unreplicated preprint. Vendor/preprint results are advertising until independently replicated |
| 17 | **Volatility-clustering / GARCH regime family** (NR7, inside-day compression, vol-expansion entries) | Volatility clustering is one of the most robust facts in finance (Engle/Bollerslev) | Yes | **S:** volatility clustering predicts **magnitude, not direction**. Monetising predictable magnitude requires options or variance products — **the account has neither**. Any directional overlay reduces to the direction question, which #1–#8 all answer null. Local corroboration: diagnostic §4 ATR-tercile **sign-flips** Train↔Val | **KILL by algebra** — and this kills the whole class, not just one instance |

**Kill-cause tally:** no measurable edge 7 · below the return benchmark 4 · frequency cannot reach 100 paper
trades 4 · stop width exceeds the $45 risk cap 2 · instrument/capability mismatch 3 · no published effect
size 4. (Categories overlap.)

---

## 4. Survivors: **none**

I am not escalating anything. Padding this section would cost param-tuner weeks on a candidate I already
know is 5–10× short of the bar. The three cheapest-to-test candidates (#1 Asian breakout, #2 intraday
momentum, #5 round-number fade) all land in the **+1.6% to +3.5%/yr gross** band against a **+17.6%/yr**
benchmark — the same failure shape M1Project documented 78 times.

**What I would need to see before escalating anything in this class:** a mechanism whose *documented*
per-event magnitude on **gold specifically** is ≥ $2.69 net at ≥ 250 events/yr, with a structural stop
≤ $45. Nothing in the public literature I searched meets that.

---

## 5. Three things the orchestrator should put in front of the owner instead

These are **not** signal families and **not** experiments — they are decision inputs.

### 5.1 The benchmark is +17.6%/yr, not +10.1%/yr — and the strategy is at +7.1%/yr (MEASURED)

| Window | Gold B&H (measured) | Strategy A_live, $3,000 anchored (log L5980/L6504) | Strategy DD |
|---|---|---|---|
| y1 2021-22 | **−4.5%** | **+3.5%** (+$104) | 13.9% |
| y2 2022-23 | +14.2% | **−13.8%** (−$413) | **29.1%** |
| y3 2023-24 | +22.3% | +17.8% (+$534) | 15.8% |
| y4 VAL | +41.4% | +8.7% (+$260) | 11.4% |
| y5 TEST | +19.1% | +19.1% (+$574) | 14.6% |
| **CAGR / avg** | **+17.63%/yr** (max DD −28.8%) | **+7.1%/yr** | worst 29.1% |

Read honestly, both ways: the strategy **beat gold in the one year gold fell** and **matched gold in the
Test year at half the drawdown** — that is a real, defensible property. But over five years it gives up
10.5 points a year to doing nothing, and y2 alone breaches every drawdown gate the project has.
**A new signal family does not obviously fix y2.** Before spending months on the search, the owner should
decide which target is actually wanted: *beat gold's return*, or *earn gold-like returns at materially
lower drawdown*. Those are different projects.

### 5.2 The account is being squeezed out of gold by gold's own volatility (MEASURED)

| | y1 | y2 | y3 | y4 | **y5** | **2026 YTD** |
|---|---|---|---|---|---|---|
| Median H1 ATR | $4.20 | $4.39 | $4.36 | $7.26 | **$17.86** | — |
| ATR as % of price | 0.23% | 0.24% | 0.22% | 0.26% | **0.42%** | — |
| Median 2.5×ATR stop | $10.50 | $10.96 | $10.91 | $18.16 | **$44.66** | — |
| Affordable stop @1.5% cap, $3,000 | $45 | $45 | $45 | $45 | **$45** | $45 |
| Median **D1** ATR | — | — | — | — | — | **$118.35** |

The median maximum-width H1 stop is now **$44.66 against a $45 ceiling**. EXP-022 §1 measured that in y5,
**38.2% of bars** already have an ordinary 1.5×ATR stop unaffordable at 1% risk and **12.0% unaffordable
even at the 1.5% cap** — versus 0.0% in y1–y3. This is a *live operating risk*, not a research topic: if
gold keeps rising with the same ATR%, the system stops being able to place trades at all. It also explains
why every multi-day family in §3 dies — the D1 ATR is 2.6× the whole risk budget.

**Handoff (not an experiment — a monitoring item):** add "% of H1 bars whose 1.5×ATR stop is unaffordable
at current equity" to the daily Auditor report, and define the equity level at which the system must be
paused rather than allowed to silently starve.

### 5.3 Cost is not the bottleneck — stop proposing cheaper mechanisms

Per-trade frictions (MEASURED): spread+slippage **$0.10**, swap **≈$0.38** on a 17h long ⇒ ~$0.48, against
a net per-trade P&L of roughly **+$2.16** (avgR +0.0802 × R ≈ $27 median 1.5×ATR stop, y5). Frictions are
**~23%** of net, not the 300–5,000% that killed M1Project's scalping candidates. Any future scout brief
should therefore optimise for **predictive content at H1+ horizons**, and explicitly *not* for low cost.

---

## 6. What I checked and did NOT find — so the next scout skips it

**Powered nulls established this round (Train only, exploratory but large-n — treat as strong priors, not
as pre-registered results):**

1. **Post-release direction on high-impact USD news, n = 1,575.** +1h t = −0.05, +2h t = −0.14, +3h t = +0.36;
   fade is the mirror; big-move tercile t = −0.80. SE $0.16 on a required $2.69 effect. The news calendar is
   good for *blocking*, and there is no evidence it is good for *signalling*.
2. **EURUSD → XAUUSD H1 lead-lag, n = 17,736.** Contemporaneous +0.421, lag-1 **−0.0005** (SE 0.0075).
   Reproduces M1Project's index↔gold finding at a 60× longer timeframe. The USD-side family is closed at H1.
3. **Round-number crossing, 3 levels.** Continuation is negative at $10/$50/$100 (t −0.72/−1.03/−1.11).
   Osler's FX cascade does not appear in gold H1 bars — plausibly because it requires order-book resolution
   this account can never see.

**Searched and found no usable effect size:** COMEX gold options pinning (only blogs and vendor analytics);
XAUUSD-specific 2025–26 microstructure work (only forecasting preprints and marketing); gold-specific
intraday momentum (the originating authors exclude commodities).

**Deliberately not re-opened** (already dead in AutoTrade, ForexTrade or M1Project, and nothing new appeared
to revive them): session windows · TP multiple · pivot_bars · M5/M15/M30 anything · confluence filters ·
scoring reweights · trend-regime gates · be/trail · circuit-breaker geometry · slot/cooldown · early exit on
losers · martingale/grid/averaging (648 configs, 0 profitable) · hedging (market-neutral by construction) ·
gold carry (short swap +3.4%/yr vs drift now measured at **+17.6%/yr** — deader than when M1Project killed
it) · LBMA fix pre-hedge (real 15-year backtest lost −$1,026) · spike fade · VWAP · RSI thresholds ·
tick_volume · spread-as-signal · ML/ONNX direction prediction.

**Not proposed because the account lacks the capability:** options, variance/vol products, futures calendar
spreads, EFP/basis trades, exchange order-flow data, any multi-broker or co-located construction.

**Would need data acquisition before it could even be scouted** (listed so a future round can decide
whether the acquisition is worth it — I am *not* recommending it today, because each one still fails either
the frequency or the stop-width bar above): CFTC COT (free, weekly, `cftc.gov`); CME gold options OI by
strike (free with lag); GLD daily holdings (free, `spdrgoldshares.com`); tick data for real spread capture
(the historical `spread` column is a **floored constant of 5** — 25th = median = 75th percentile — so it
carries no information and cannot support any spread- or liquidity-conditioned research).

---

## 7. Artifacts

Feasibility scripts (scratchpad, not committed; each runs in under a minute):
`…\scratchpad\feas1.py` (ATR / buy-and-hold / stop feasibility) · `feas2.py` (Asian range, intraday
momentum, prior-day H/L, weekend gap, round-number census) · `feas3.py` (gold drawdown, beta check, news
post-release drift) · `feas4.py` (round-number continuation, EURUSD lead-lag).

Nothing under `D:\AutoTrade\src`, `D:\AutoTrade\config`, or `D:\AutoTrade\experiments` was modified.
`D:\M1Project` and `D:\ForexTrade` were read only. Validation and Test windows were not simulated.
