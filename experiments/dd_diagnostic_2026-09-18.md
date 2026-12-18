# Drawdown anatomy — XAUUSD H1, Train only (2026-09-18)

**Purpose.** The owner's decision of 2026-09-18 is to keep the existing XAUUSD H1 system and
reduce its drawdown. This document is the diagnosis that has to come first: *where* the drawdown
accrues, *what it is made of*, *what (if anything) about the market distinguishes it*, and
therefore *which levers can plausibly move it*. §3 states the verdict on EXP-035.

> **Protocol hygiene.** Every number below is measured on the **Train** windows only
> (y1 2021-07-22→2022-07-21, y2 2022-07-22→2023-07-21, y3 2023-07-22→2024-07-21). Validation (y4)
> and Test (y5) strategy results were **not read**; y4/y5 price bars were not even loaded as
> indicator warm-up (the market frame is truncated at 2024-07-21 23:00 before any indicator is
> computed). Nothing here is pre-registered, so under rule 4 **everything here is exploratory and
> multiple-comparisons-unsafe and can justify no config change by itself.** No file under
> `config/`, `src/`, `scripts/` or `tests/` was modified. Numbers are labelled **MEASURED** (with
> the file/line or the harness that produced them) or **PROJECTED** (arithmetic).

---

## 0. What was actually run, and which "deployed system" the numbers describe

Four book variants were run, each a **single-pass** simulation through the real `run_backtest`
driven by EXP-032's `ArmRun` (real `CircuitBreaker`, real close funnel, anomaly journal stubbed).
The post-hoc-subtraction ban of EXP-032 §2 is honoured everywhere.

| variant | circuit breaker | news mechanisms | what it is |
|---|---|---|---|
| **C0** | off | off | every historical number in `experiments_log.md` |
| **DL** | **ON** (2% daily + 3-loss/24h) | off | EXP-032's live-parity arm |
| **C0+EP** | off | **ON** (Risk-Voice blackout + Watchman protection) | EXP-027's EP cell |
| **DL+EP** | **ON** | **ON** | **the actual deployed configuration — measured here for the first time** |

**Fidelity, checked before any anatomy number was read (MEASURED):**

* C0 reproduces this log's universal anchors to the cent — 266 / 254 / 233 trades,
  PF 1.0159 / 0.9949 / 1.2020, maxDD 14.4879 / 26.12 / 12.2659 % — and EXP-032's G1–G4 all PASS on
  the re-run (`exp032_circuit_breaker_parity_harness.py --mode fidelity`, re-run this session on
  **all three Train windows**: G1/G2/G3/G4 all `True` in y1, y2 and y3 — G2 `byte_identical: true`,
  G3 13/13, G4 `signal_calls_inside_an_open_position: 0`).
* DL reproduces EXP-032's DL rows to the cent: 220 / 219 / 193 trades, net −342.45 / +379.30 /
  +197.51, maxDD 20.83 / 18.45 / 19.44 %.
* C0+EP reproduces EXP-027's recorded EP row (`experiments_log.md` L6487) to the cent:
  380 / 371 / 360 trades, PF 0.9830 / 0.8905 / 1.1315, net −60 / −392 / +476.

Because both component sides reproduce, the **DL+EP** cell — which has never appeared in this log —
rests on two anchored components rather than on a new apparatus.

Artifacts: `experiments/dd_diagnostic_2026-09-18.py`,
`experiments/dd_diag_anatomy_out.txt` (news-off), `experiments/dd_diag_anatomy_EP_out.txt`
(deployed parity), `experiments/dd_diag_veto_out.txt` (selection-trap checks).

---

## 1. The anatomy

### 1.1 First finding, and it re-frames the whole engagement: the "y2 drawdown" belongs to a book the system does not run

| Train year | C0 (log lineage) | C0+EP (news only) | DL (brake only) | **DL+EP = DEPLOYED** |
|---|---|---|---|---|
| y1 2021-22 | +$64 / DD **14.49%** | −$60 / DD 15.00% | −$342 / DD 20.83% | **−$124 / DD 17.28%** |
| y2 2022-23 | −$22 / DD **26.12%** | −$392 / DD 22.66% | +$379 / DD 18.45% | **−$115 / DD 15.44%** |
| y3 2023-24 | +$773 / DD **12.27%** | +$476 / DD 16.94% | +$198 / DD 19.44% | **+$107 / DD 23.56%** |

(MEASURED, `dd_diag_anatomy_out.txt` / `dd_diag_anatomy_EP_out.txt`. $3,000 per-year anchored
equity, full cost model, commission $0. Drawdown is `backtest/report.py::_max_drawdown_pct`, i.e.
the closed-trade equity curve, records not positions.)

The scout's headline — *y2 −$413 at 29.11% DD* — is the **A_live** book: news protection modelled,
**circuit breaker absent**. The deployed system runs both. With both modelled:

* **y2 is no longer the drawdown year. It is the mildest of the three (15.44%) and its loss shrinks
  from −$413 to −$115.** Most of "the y2 problem" is already paid for by two mechanisms that are
  deployed but were never modelled together.
* **The worst deployed-parity Train drawdown is y3 (23.56%) — a *profitable* year (+$107).**
* All three years still breach the Gate-1 15% ceiling (17.28 / 15.44 / 23.56). Reported as a
  finding; the ceiling is not touched and is not proposed for change (rule 8).

**Consequence for the brief.** "Reduce the y2-type drawdown" names a target that the deployed
configuration has largely already moved. Any lever tuned against the A_live y2 number would be
tuned against a counterfactual system. The honest restatement of the goal is
**"reduce the worst deployed-parity Train-year drawdown, which is y3's 23.6%"** — and, per §1.8,
that is a different and much harder problem than it looks.

### 1.2 When it accrues: one unrecovered episode per year, built from several separated loss clusters

Every Train year's maximum drawdown is the **terminal, never-recovered** episode (MEASURED):

| year (DL+EP) | peak → trough | depth | peak-to-trough | days underwater | recovered? |
|---|---|---|---|---|---|
| y1 | 2021-11-16 → 2022-02-04 | 17.28% | 80.1 d | 247.0 d | **never** |
| y2 | 2022-11-21 → 2023-07-17 | 15.44% | 237.9 d | 242.2 d | **never** |
| y3 | 2024-01-19 → 2024-07-01 | 23.56% | 163.6 d | 181.8 d | **never** |

Each year has only 3–4 episodes deeper than 3% at all; the second-deepest is 6.4–7.7% in every
year. So the answer to "one long episode or several?" is: **one dominant episode per year, and it
is not a crash — it is a grind of 80–238 days.** But inside that grind the losses are *not*
continuous; they are separated clusters that keep failing to regain the prior peak
(monthly net$, MEASURED):

* y2: `Dec −171 · Jan +37 · Feb +23 · Mar +92 · Apr +21 · May −132 · Jun −72 · Jul −59`
* y3: `Feb −344 · Mar +137 · Apr −10 · May −222 · Jun −224 · Jul +297`
* y1: `Dec −315 · Jan −59 · Feb +169` (y1's episode is the most continuous of the three)

**Methodological warning, recorded before any lever is judged.** The worst episode **never
recovers inside its window in 3 of 3 years and in 9 of 9 book-year cells**, and in **7 of those 9
cells the trough itself sits within ~3 weeks of the window's end** (the exception is y1, whose
trough is 2022-02-04 in both the C0 and the deployed book — y1's equity then grinds sideways below
the old peak for another five months). Per-year maxDD under this log's per-year-anchored-equity
convention is therefore substantially a **terminal-slide statistic**: the same grind spanning a
July boundary would be reported as two smaller drawdowns. Any candidate selected on
"worst-Train-year maxDD" is partly being selected on where the calendar was cut. A primary metric
for a future experiment should be pooled **ulcer index / underwater time**, not per-year maxDD.

Underwater profile (DL+EP, % of calendar time at or below that depth from the running peak,
MEASURED):

| | ≥0% | ≥4% | ≥6% | ≥8% | ≥10% | ≥12% | ulcer index |
|---|---|---|---|---|---|---|---|
| y1 | 98.8% | 58.1% | 38.4% | 25.9% | 19.0% | 13.4% | 7.56 |
| y2 | 95.8% | 68.8% | 51.8% | 35.6% | 18.1% | 10.6% | 7.75 |
| y3 | 84.9% | 51.3% | 45.0% | 39.4% | 27.7% | 20.5% | 9.28 |

The account is below its prior peak **85–99% of the year** and more than 8% below it **26–39%** of
the year. This kills, on its own, any lever framed as a rare tail intervention: a trigger at 8%
would be armed for a third of every year.

### 1.3 Composition: it is a hit-rate collapse, not a size, stop or frequency event

Inside the worst episode vs the rest of the same year (DL+EP, MEASURED):

| | y1 in / out | y2 in / out | y3 in / out |
|---|---|---|---|
| trades | 80 / 268 | 214 / 114 | 122 / 190 |
| **win rate** | **41.3% / 57.8%** | **50.5% / 56.1%** | **41.0% / 66.3%** |
| PF | 0.472 / 1.183 | 0.776 / 1.386 | 0.503 / 1.696 |
| **avg loss R** | **−0.920 / −0.918** | **−0.914 / −0.910** | **−0.917 / −0.886** |
| avg win R | 0.890 / 1.026 | 1.033 / 1.108 | 0.997 / 1.034 |
| **SL exits, mean R** | **−0.851 / −0.832** | **−0.847 / −0.829** | −0.910 / −0.672 |
| **trades / week** | **6.99 / 6.63** | **6.30 / 6.46** | **5.22 / 6.78** |
| max losing streak | 7 / 7 | 6 / 5 | 12 / 5 |
| mean losing-run length | **2.81 / 1.77** | **2.48 / 1.80** | **3.14 / 1.75** |

Read this column by column:

* **The average loss is identical inside and outside the drawdown** (−0.92R everywhere, to two
  decimals, in all three years). The drawdown is *not* made of bigger losses.
* **Stop overshoot is identical** (SL exits land at −0.83 to −0.91R inside and outside; the small
  y3 gap runs the "wrong" way for a risk story — outside-episode stops are *shallower*, −0.67R,
  because news protection banks more of them early). Slippage/gapping is not the mechanism.
* **Trade frequency does not rise inside the drawdown — it is flat or lower** (6.99 vs 6.63;
  6.30 vs 6.46; 5.22 vs 6.78). The system does not overtrade its way into the hole.
* What *does* change is the **hit rate** (−5 to −25 points) and therefore the **length of losing
  runs** (mean run 1.8 → 2.5–3.1; max run 5 → 6–12).

Same picture, unchanged, in the news-off DL book: inside win rate 19–33% vs outside 41–51%, avg
loss R −0.87…−0.96 on both sides, SL mean R −1.01…−1.05 on both sides, max losing run 8 / 17 / 18
inside vs 5–6 outside.

**So the drawdown is: ordinary trades, ordinary size, ordinary stops, ordinary frequency — losing
more often for several months.**

### 1.4 Market state: what differed, and (more important) what did NOT

At the entry bar of every trade, inside the worst episode vs outside it (medians, MEASURED):

| feature | y1 in / out | y2 in / out | y3 in / out | consistent? |
|---|---|---|---|---|
| ATR(14), $ | 3.68 / 4.63 | 4.60 / 4.67 | 5.12 / 4.12 | **NO — sign flips** |
| **ATR ÷ 20-day ATR** | **1.00 / 1.04** | **1.00 / 1.01** | **1.05 / 1.03** | **NULL — no difference at all** |
| 50-bar realized move, ATRs | −0.78 / −0.01 | +0.70 / −0.17 | +1.76 / −0.40 | magnitude yes, **sign no** |
| efficiency ratio (50-bar) | 0.104 / 0.104 | 0.138 / 0.167 | 0.149 / 0.195 | weakly lower inside (2 of 3) |
| EMA stack score (0–2) | 0.99 / 0.97 | 1.10 / 0.97 | 1.23 / 1.03 | **NULL** |
| gold's own return over the episode | **−3.4%** | **+12.4%** | **+14.6%** | **NO** |
| gold's own maxDD over the episode | 5.7% | 7.8% | 6.6% | flat, and small |

**The nulls are the result here.**

1. **Volatility is not the story.** ATR relative to its own 20-day average is 1.00 / 1.00 / 1.05
   inside the drawdown against 1.04 / 1.01 / 1.03 outside it. There is no volatility regime
   difference to exploit — which independently reproduces the 2026-08-04 entry diagnostic §8.5
   ("ATR/volatility-regime entry filter: Train hi-vol 1.277 vs Val hi-vol 0.942 — sign flip") and
   is the measured reason a volatility-scaled risk lever has nothing to grip.
2. **Gold's own direction is not the story.** The drawdown happens while gold falls 3.4% (y1) and
   while gold rises 12.4% (y2) and 14.6% (y3). Gold's own drawdown inside the episodes is 5.7–7.8%,
   i.e. the account's 15–24% is not a market decline being passed through.
3. **Trend direction is not the story.** The 50-bar realized move at entry is −0.78 ATRs in y1 and
   +0.70 / +1.76 in y2/y3. Only its *magnitude* is consistently larger inside (0.70–1.76 vs
   0.01–0.40) — see §1.7, where testing that as an actual filter destroys it.
4. **Chop is the only survivor of the descriptive pass** — the efficiency ratio is lower inside in
   3 of 3 deployed-parity years (0.104/0.138/0.149 vs 0.104/0.167/0.195) and in 5 of 6 cells across
   the news-off books, though y1's gap is negligible (0.1036 vs 0.1041). §1.7 kills it too.

### 1.5 What the deployed breakers did during these episodes

Per EXP-032 (cited, not recomputed): the brake is insurance — it costs y1/y3/y4 $406/$576/$158 and
pays out in y2 (−$22.38 → +$379.30, maxDD 26.12 → 18.45). EXP-034: 60–74% of the brake's trips are
*immediate* post-release re-halts, and those account for roughly half of all halted time.

New here (MEASURED), the halted share of available H1 bars **inside the worst episode** vs the same
year as a whole, deployed parity: **y1 24.3% vs 10.7%, y2 16.8% vs 14.4%, y3 24.9% vs 14.8%** — the
brake is up roughly 1.1–2.3× as often inside the drawdown as outside it. The consecutive-loss gate
accounts for essentially all of it (streak-gate bars 316 / 642 / 654 vs daily-gate 23 / 0 / 11), and
the 2% daily gate blocked **0** bars on its own inside y2's episode — a third independent
reproduction of EXP-032's nesting finding, now in the news-ON world.

So: **during the drawdown the brake is already up 17–25% of the time — more than in the profitable
stretches — and the drawdown happens anyway.** And the episode *lengthens* under the brake — in the news-off books the peak-to-trough
span goes y1 70.6 d → 275.0 d and y3 73.5 d → 186.2 d when the brake is switched on, while trade
rate inside the episode falls. That is a measured mechanism for EXP-032's unexplained "the brake
makes maxDD worse in 3 of 4 windows": the halt removes the *recovery* trades that would have closed
the episode, so subsequent losses extend the same episode instead of starting a new, shallower one.
(Logged as a mechanism with support, not as a licence to loosen the brake — rule 8, EXP-032 §6.1.)

### 1.6 Cross-check: y1 vs y2 vs y3 — same anatomy, different markets

The three years share: terminal unrecovered episode, hit-rate collapse, identical average loss,
identical stop behaviour, flat-or-lower trade rate, longer losing runs, no ATR-ratio difference.
They do **not** share: gold's direction (−3.4% / +12.4% / +14.6%), the losing side (y1 both, y2 SELL
worse under parity, y3 SELL much worse), or ATR level (3.68 / 4.60 / 5.12).

**Therefore the drawdown's signature lives in the equity path, not in the market state.** A lever
keyed to market regime is a regime bet on one year — the exact ground EXP-020 was rejected on.

### 1.7 Selection-trap checks (entry diagnostic 2026-08-04 §6.1)

For every "the losses cluster in condition X" reading in §1.4, the honest number is what happens to
the **executed set** when X is refused at the decision instant — a single-pass re-run, because
refusing an entry frees the single slot and the book re-sequences. Deployed parity (DL+EP),
MEASURED (`dd_diag_veto_out.txt`):

| condition refused | y1 net / DD | y2 net / DD | y3 net / DD | verdict |
|---|---|---|---|---|
| *baseline* | −$124 / 17.28% | −$115 / 15.44% | +$107 / 23.56% | — |
| chop: efficiency ratio < 0.12 | **−$243** / 18.05% | **−$633 / 29.01%** | +$101 / 18.22% | **catastrophic** |
| "extended": abs(50-bar move) > 1.5 ATR | +$169 / 10.03% | **−$198** / 9.78% | +$162 / 11.85% | sign flips; n falls to 131–183 records |
| direction: refuse all SELL | **−$206** / 13.99% | +$92 / 12.47% | +$828 / 8.35% | sign flips (EXP-020 / §6.1 exactly) |

And the naive "delete those trades from the baseline book" number is wrong every single time, as
EXP-032 §2 established: e.g. y3 / chop veto — naive says **+$457 at 10.11% DD**, the executed-set
truth is **+$101 at 18.22% DD**; y3 / SELL veto — naive +$434, truth +$828. Entry-overlap with the
baseline is only 27–62%, i.e. a third to three-quarters of each book is *different trades*.

**None of §1.4's descriptive differences survives as a filter.** The one that looked most promising
descriptively (chop) is the most destructive when actually applied.

### 1.8 The decisive test: the drawdowns carry no reliable time structure

If the drawdown were a *clustering* phenomenon — bad stretches arriving together — then the
observed maxDD should be extreme relative to what the **same trades in a random order** would
produce. 20,000 order-shuffles per book, seed 20260918 (MEASURED):

| book | y1 | y2 | y3 |
|---|---|---|---|
| **DL+EP (deployed)** | 17.28% → **68th** pct | 15.44% → **40th** pct | 23.56% → **99th** pct |
| DL (news off) | 20.83% → 51st | 18.45% → 77th | 19.44% → 89th |
| C0 (log lineage) | 14.49% → 26th | 26.12% → 89th | 12.27% → 50th |

(Percentile = share of shuffles whose maxDD is *smaller* than the observed one. Shuffled medians for
the deployed book: 15.54% / 16.41% / 13.44%.)

**In 11 of 12 cells the observed maximum drawdown sits inside the range that randomly reordering
the very same trades produces.** y2's deployed-parity drawdown is at the **40th percentile** — i.e.
*below* what chance would typically deliver from its own trade distribution. Only one cell (y3
deployed, 99th) shows genuine clustering, and it is not reproduced in the other two books of the
same year (50th, 89th), nor is any other year consistently extreme.

*Limitation, stated because it bounds the claim:* the shuffle holds each trade's realized dollar
P&L fixed, so it ignores the feedback from equity onto lot size. That feedback is mildly
**anti**-clustering (losses shrink the next lot), so the test if anything understates how
unremarkable the observed drawdowns are.

**This is the central result of the diagnosis.** The drawdowns are, with one single-cell exception,
the arithmetic consequence of running a PF ≈ 0.96–1.10 trade distribution for 310–350 trades on a
$3,000 account. There is no episode to detect and no state to react to. Two corollaries:

* Any **reactive** lever (throttle on drawdown, weekly/monthly loss limit, frequency cap, regime
  gate) is conditioning on a variable that carries no information in 2 of 3 years.
* The only channels that move this drawdown are the ones that change the **trade P&L distribution
  itself**: raise expectancy, or lower dollar risk per trade uniformly. The first is the search
  this log has run 34 times; the second is priced in §2.7.

---

## 2. Lever menu with priors

Scope rule applied throughout: nothing that changes Council entry logic (that menu is closed), and
every lever is judged on the anatomy in §1, not on plausibility.

| # | lever | family (and boundary) | prior on worst-year DD | prior on y1/y3 net$ | live cost at $3,000 | verdict |
|---|---|---|---|---|---|---|
| 1 | Equity-curve / drawdown-scaled risk | NEW ("equity-curve risk") | **≈ 0 to −3 pp, unreliable** | **y1 −$100 to −$190** | **inert: no-op at today's lot floor** | **KILL** |
| 2 | Weekly / monthly loss limit | circuit-breaker parity, **N=20 → walk-forward mandatory** | unresolvable | y1 −$190, y3 +$160 | halts 26–39% of the year | **KILL** |
| 3 | Trade-frequency cap (per day/week) | NEW | ≈ 0 | negative | reduces supply further | **KILL — premise measured false** |
| 4 | Direction-asymmetric risk (SELL) | council-entry-tier / regime | −4 pp y2, **+? y1** | y1 −$82, y3 +$721 | none | **KILL — sign flips 1.7** |
| 5 | Volatility-normalised risk (done "correctly") | NEW (risk/sizing) | **0 pp** | 0 | makes min-lot worse (L4382) | **KILL — measured null** |
| 6 | Max-open-risk / consecutive-day cooling | shield-slot / circuit-breaker | 0 | 0 | none | **KILL — structurally inert** |
| 7 | Structure/trend-tier gating of **size** (not entry) | NEW ("tier-scaled sizing") | −2 to −5 pp *if the tier read held* | +$18 / +$173 | needs `src/` + spec | **KILL — prior is book-dependent** |
| 8 | Uniform risk reduction (1.0% → 0.65%) | closed (EXP-022) | −8 pp, mechanically | **−35% of net, 1:1** | inert live (same reason as #1) | **KILL — already swept** |

### 2.1 Equity-curve / drawdown-scaled risk — KILL, on three independent grounds

*Mechanism.* Step risk% down as the drawdown from peak deepens; step back up on recovery. It
occupies a genuine gap: the 3-loss/24-hour brake works on a 1-day clock and the 8% halt is one-way
and manual, so **nothing in the system responds on the 3–8-month timescale the drawdown actually
runs on**. That is the strongest thing that can be said for it, and it is not enough.

1. **Its premise is false on the data.** Trades taken while the account is already ≥8% below its
   peak (deployed parity, MEASURED): y1 **n=98, net +$193.75, PF 1.260**; y2 n=127, net −$23.25,
   PF 0.981; y3 n=110, net −$160.62, PF 0.874. And the *deepest* bucket in y2 (DD ≥ 12%, n=40) is
   the **best** one: +$163.25 at PF 1.397 — because the recovery happens exactly there. Throttling
   this population costs money in y1, does nothing in y2, and saves a little in y3: the classic
   sign-inconsistency that killed EXP-033 (cross-year rank ρ +0.02/−0.24) and EXP-034 (three years,
   three different best arms).
2. **It is not a tail intervention.** §1.2: the account is ≥8% underwater 25.9 / 35.6 / 39.4% of
   the year. A throttle at 8% would be armed roughly a third of the time — an exposure change of
   the same magnitude as the whole circuit-breaker premium, aimed at a population with PF 1.26 in
   one of three years.
3. **It is a no-op in the live regime, and this is arithmetic, not opinion.**
   `risk/sizing.py::compute_lot_size` returns `volume_min` when the risk-based lot rounds below it,
   **iff `stop_distance × point_value × volume_min ≤ min_lot_risk_cap_pct% × equity`** — a test that
   does not reference `risk_per_trade_pct` at all. EXP-022 §1 (MEASURED) gives the y5 regime: median
   1.5×ATR stop **$26.80** against **$30.00** affordable at 1.0% risk, and **78.95% of sizing calls
   already sub-minimum**. So the median live trade today already sizes at 0.01 via the fallback;
   halving risk to 0.5% changes the lot from 0.01 to 0.01 and changes the admitted set not at all.
   On Train it *would* bite (median lot 0.03, only 1.8–16.8% of trades at the floor) — which makes
   this lever a textbook **"measurable on Train, inert live"** trap. This is L4382's argument
   generalised from the volatility halving to any downward risk modulation.

### 2.2 Weekly / monthly loss limit — KILL

*Mechanism.* A longer-clock sibling of the daily gate: stop entering for the rest of the week/month
after a −X% week/month. It is the only lever whose clock matches the measured 80–238-day episode.

*Against it.* (a) It is the **circuit-breaker parity family**, whose cumulative count is **20**
(EXP-034's closing line), so any 21st candidate mandates walk-forward confirmation and a
`sqrt(ln 21)` ≈ **1.745 SE** bar — and that family's largest |t| in 20 configs is **0.629**. (b) It
inherits §2.1's trigger arithmetic exactly: the population it would suppress is PF 1.26 / 0.98 /
0.87. (c) Both neighbouring axes have now been measured *unreadable* across years (EXP-033: 0 of 13
eligible, no plateau, improvement in both directions; EXP-034: zero of three window-pairs agree on
the ranking). (d) §1.8: in 2 of 3 years there is no clustering for a longer-clock brake to catch.
A 21st config in this family, run with the walk-forward machinery it would require, has a prior of
"unreadable" backed by three consecutive measurements.

### 2.3 Trade-frequency cap — KILL, premise measured false

The lever assumes the system over-trades during drawdowns. §1.3 measures the opposite: trades/week
inside the worst episode vs outside are **6.99/6.63, 6.30/6.46, 5.22/6.78** — flat in y1, lower in
y2 and y3. There is no excess frequency to cap. Capping further would compound §1.5's measured
mechanism (fewer recovery trades → longer episode).

### 2.4 Direction-asymmetric risk — KILL

§1.6: the losing side differs by year. §1.7's executed-set test: refusing SELL gives −$206 / +$92 /
+$828 — a $1,034 swing across three Train years. The 2026-08-04 diagnostic §6.1's regime control
already demolished the same idea (in falling-gold quarters on Train, SELL is the *profitable* side,
PF 1.211 vs BUY 0.929), and recommended against it explicitly. Nothing here reopens it.

### 2.5 Volatility-normalised risk, "done correctly" — KILL on the null

The mechanism needs a volatility difference between drawdown and non-drawdown periods to act on.
§1.4 measures ATR ÷ 20-day ATR at entry as **1.00 / 1.00 / 1.05 inside** vs **1.04 / 1.01 / 1.03
outside**. There is no difference — the lever would fire essentially at random with respect to the
thing it is meant to prevent. Independently, L4382's analytic argument stands and is unrebutted:
halving risk when `current_atr > 1.5 × avg_atr_20d` pushes *more* signals below `volume_min`, and
because the cap check uses full equity independent of the halving (verified again this session in
`sizing.py`), those extra signals land in the fallback and trade at up to the **full 1.5% cap** —
fewer trades at planned risk, more trades at capped-maximum risk. Any "corrected" variant still has
to explain what it grips on, and §1.4 says: nothing.

### 2.6 Max-open-risk ceiling / consecutive-day cooling — KILL, structurally inert

`shield.max_positions_per_symbol` is 1 and `total_risk_ceiling_pct` 3.0, so with one position at
1.0–1.5% risk the portfolio risk ceiling can never bind: a max-open-risk lever has nothing to
limit. EXP-029 Part A additionally measured the single slot as an accidental anti-pyramiding filter
whose skipped population is **worse** by 0.39R/episode (t −5.9 Train, −3.3 Val, same sign 4/4
years), and Part B rejected the one adjustable knob in the area (`duplicate_signal_cooldown_hours`,
max effect +0.033R at t 0.28). Consecutive-day cooling is §2.2 under another name.

### 2.7 Uniform risk reduction — KILL, and it is the honest price of the drawdown

§1.8 says the drawdown is distribution-driven, so the one lever guaranteed to work is scaling every
trade down. PROJECTED: maxDD scales roughly linearly with risk% while the min-lot floor is slack, so
1.0% → 0.65% would take y3's 23.56% to about 15.3% — and take its +$107 to about +$70, y2's −$115 to
−$75, y1's −$124 to −$81. **It buys drawdown with return at 1:1 and buys nothing else.** EXP-022 §2
already swept `risk_per_trade_pct` (0.75 / 1.0 / 1.25 / 1.5 / 2.0) and found 1.0 is the Validation
optimum and 0.75 flips y1/y2/y3 all below PF 1.0. And in the live regime it is inert for the same
arithmetic as §2.1(3). Closed on both sides.

### 2.8 Structure/trend-tier gating of SIZE rather than entry — KILL, prior is book-dependent

This was the most interesting candidate and it deserves its own autopsy, because it is the only
lever on the menu that would **not re-sequence the book** — entry times, exits and slot occupancy
stay identical, so it escapes the failure mode that killed EXP-015, EXP-016, EXP-017, EXP-020,
EXP-021, EXP-028, EXP-029 and made EXP-032/033/034 unreadable.

*Mechanism.* `trend_alignment` = 15 (EMA20 > EMA50 but EMA200 not yet crossed) is "the trend is
turning but not established". Halve the lot on those entries instead of refusing them.

*Why it dies anyway (MEASURED this session, executed-set P&L by tier):*

| tier | y1 C0 | y1 DL | y1 **DL+EP** | y2 DL+EP | y3 DL+EP |
|---|---|---|---|---|---|
| 15 (partial) | **+$165, PF 1.134** | **+$38, PF 1.046** | −$37, PF 0.959 | −$204, PF 0.742 | −$346, PF 0.680 |
| 30 (full) | −$377, PF 0.851 | −$475, PF 0.785 | −$182, PF 0.914 | +$105, PF 1.045 | +$545, PF 1.300 |

The partial tier looks per-year-negative **only in the deployed-parity book**, and it is positive in
y1 in the two other book variants. EXP-028 independently measured the same population as **positive
on the executed set in y1 (PF 1.115) and on Validation (PF 1.088)** and rejected the entry-veto
version on exactly that ground ("the diagnostic's PF < 1.0 in all four years does not survive as a
trade-set read"). A prior that changes sign depending on which already-deployed mechanisms are
modelled is not a prior. The tier-30 row is worse still: full alignment is *negative* in y1 in all
three books — the tier structure itself is unstable.

Additional blockers, for the record: it is a `src/` change with no config key, so rule 10 requires a
spec conversation first; and the DD story is indirect (it lowers losses everywhere, not
preferentially inside episodes).

---

## 3. Verdict on EXP-035: **nothing is pre-registered. No candidate, no harness.**

The brief permits this outcome explicitly, and §1.8 forces it: **in 11 of 12 book-year cells the
observed maximum drawdown is inside the distribution a random reordering of the same trades
produces.** There is no drawdown *episode* to detect, no market state that distinguishes it
(§1.4's ATR null, gold-direction null, EMA-stack null), no per-trade loss inflation (§1.3), no
frequency excess (§1.3), and the one reactive population a throttle would target is profitable in
one of three years and best-of-all in y2's deepest bucket (§2.1). Every lever on the menu either
conditions on a variable with no information, or has already been swept, or is arithmetically
inert at $3,000 in today's volatility regime.

Pre-registering a candidate under these conditions would be padding. The 035 slot stays unassigned.

**What the session did produce, and what it is worth:**

1. **A measured correction to the engagement's premise** (§1.1). The deployed configuration's
   per-year drawdowns are 17.28 / 15.44 / 23.56%, not 13.9 / 29.1 / 15.8%. y2 is the *mildest*
   Train year under the system as deployed. Any future drawdown work should start from these
   numbers.
2. **A mechanism for EXP-032's open hypothesis** (§1.5): the brake lengthens episodes by removing
   recovery trades (peak-to-trough 70.6 → 275.0 d in y1, 73.5 → 186.2 d in y3 when the brake is
   switched on). Logged as support for a mechanism, not as a licence to touch the brake (rule 8).
3. **A methodological caution** (§1.2): per-year maxDD under the per-year-anchored convention is
   substantially a terminal-slide statistic — the worst episode never recovers inside its window in
   9 of 9 book-year cells, and troughs within ~3 weeks of the window's end in 7 of those 9. A future
   drawdown experiment should use pooled ulcer index / underwater time as its primary metric.
4. **Four more entries for the "checked and found nothing" ledger** (§1.4/§1.7): ATR-ratio,
   gold-direction, EMA-stack and chop all fail to distinguish drawdown from profit, and the chop
   and "extended-market" filters are destructive when applied to the executed set.

**What would change this answer** (stated so the next session does not re-tread this ground):

* A **bigger account**, which un-pins the min-lot floor and makes every sizing lever in §2 actually
  expressible. At $3,000 against a $26.80 median stop, the system has almost no sizing degrees of
  freedom left. This is the constraint the 2026-09-17 scout also landed on from a different
  direction, and it is a decision for the owner, not an experiment.
* **A genuine expectancy improvement.** §1.8 says drawdown here is a function of the trade P&L
  distribution; PF 0.96–1.10 over 320 trades produces 15–24% drawdowns whatever the risk policy.
  The drawdown is a symptom of the expectancy, not an independent problem with its own fix.
* **Out-of-regime data** (e.g. the cross-project 2009–2019 series with the 2013–15 gold bear
  market), which is the only way to test whether any of §1.4's nulls are 2021-2026 artifacts.

No `config/base.yaml` change, no `src/` change, no gate touched or proposed for change (rule 8).
Validation was not run. The Test year was not touched.

---

## 4. Artifacts

| file | what |
|---|---|
| `experiments/dd_diagnostic_2026-09-18.py` | the diagnostic harness (`--mode anatomy`, `--mode veto`); refuses y4 and y5 |
| `experiments/dd_diag_anatomy_out.txt` | C0 + DL, news off, y1/y2/y3 |
| `experiments/dd_diag_anatomy_EP_out.txt` | C0 + DL with full news parity (the deployed-parity rows) |
| `experiments/dd_diag_veto_out.txt` | selection-trap checks, 3 conditions × 3 windows |

The three `*_out.txt` files are covered by `.gitignore`'s `experiments/*_out.txt` rule, i.e. they
live on disk but are not committed — the same convention EXP-022…EXP-034's raw output follows.

The order-randomisation test, the underwater/trigger census, the lot-size census and the tier census
were run as one-off scripts in the session scratchpad; every number they produced is quoted in full
above, and each is reproducible from the two anatomy output files plus the harness.

---

## 5. สรุปภาษาไทย (สำหรับเจ้าของ)

**ข้อสรุป: ไม่มี EXP-035 — ไม่มี candidate ตัวไหนที่มีเหตุผลรองรับพอจะ pre-register ครับ** และเหตุผลที่ไม่มี
คือสิ่งที่มีค่าที่สุดของรอบนี้ ไม่ใช่การยอมแพ้

**1. โจทย์ตั้งต้นคลาดเคลื่อน — "drawdown ปี y2" มาจากหนังสือที่ระบบไม่ได้รันจริง**
ตัวเลข y2 −$413 / DD 29.1% ที่ scout ยกมา เป็นหนังสือที่จำลอง news protection แต่ **ไม่ได้จำลอง circuit
breaker** ผมจำลองทั้งสองกลไก (= ระบบที่ deploy อยู่จริง) เป็นครั้งแรกในล็อกนี้ ได้ผลว่า
**y1 −$124 / DD 17.3% · y2 −$115 / DD 15.4% · y3 +$107 / DD 23.6%**
แปลว่า **y2 กลายเป็นปีที่ drawdown น้อยที่สุด** และปีที่แย่ที่สุดคือ **y3 ซึ่งเป็นปีที่กำไร** — งาน "แก้ y2"
ถูกกลไกที่ deploy อยู่แล้วแก้ไปเกือบหมดแล้ว เพียงแต่ไม่เคยมีใครวัดพร้อมกัน

**2. drawdown ไม่ได้เกิดจากอะไรที่จับได้** วัดแล้วพบว่า ในช่วง drawdown: ขนาดขาดทุนเฉลี่ยเท่าเดิมเป๊ะ
(−0.92R ทั้งในและนอกช่วง ทั้ง 3 ปี) · stop ไม่ได้หลุดมากกว่าเดิม · เทรดไม่ได้ถี่ขึ้น (เท่าเดิมหรือน้อยลง) ·
**ATR เทียบค่าเฉลี่ย 20 วันไม่ต่างกันเลย** (1.00/1.00/1.05 ในช่วง vs 1.04/1.01/1.03 นอกช่วง) · ทองก็ไม่ได้ลง
(ลง 3.4% ปีหนึ่ง แต่ขึ้น 12.4% และ 14.6% อีกสองปี) สิ่งเดียวที่เปลี่ยนคือ **อัตราชนะตก** และแพ้ติดกันยาวขึ้น

**3. การทดสอบชี้ขาด: drawdown ไม่มีโครงสร้างเวลา** ผมสุ่มสลับลำดับไม้เดิม 20,000 ครั้งต่อหนังสือ
**11 จาก 12 กรณี drawdown จริงอยู่ในช่วงที่การสุ่มลำดับให้ได้เอง** — y2 ของระบบที่ deploy อยู่ที่
**เปอร์เซ็นไทล์ที่ 40 เท่านั้น** คือ *ตื้นกว่า* ที่ความบังเอิญปกติจะให้ด้วยซ้ำ
แปลว่า **ไม่มี "ช่วงแย่" ให้ตรวจจับ** drawdown คือผลลัพธ์เลขคณิตของการรันระบบที่ PF ≈ 1.0 ไป 320 ไม้บนทุน $3,000

**4. ทุกคันโยกในเมนูจึงตายหมด** — ตัวที่น่าสนใจที่สุด (ลดขนาดไม้ตาม drawdown) ตายด้วย 3 เหตุผลอิสระ:
(ก) ไม้ที่เทรดตอนติดลบเกิน 8% **ไม่ได้แย่** — y1 กำไร +$194 PF 1.26 · (ข) จะติดทำงาน 26–39% ของปี ไม่ใช่กลไก
tail · (ค) **ที่ทุน $3,000 ในสภาวะปัจจุบันมันไม่มีผลอะไรเลย** เพราะ stop กลางอยู่ที่ $26.80 เทียบกับงบเสี่ยง 1% = $30
ไม้ส่วนใหญ่ลงที่ 0.01 lot ผ่าน min-lot fallback อยู่แล้ว ลดความเสี่ยงลงครึ่งหนึ่ง lot ก็ยังเป็น 0.01 เท่าเดิม

**5. คอขวดจริงคือขนาดบัญชีกับ expectancy ไม่ใช่นโยบายความเสี่ยง** ถ้าจะลด drawdown จริงจังมีสองทางเท่านั้น:
เพิ่มทุน (ปลดล็อกให้กลไก sizing ทุกตัวแสดงผลได้จริง) หรือเพิ่ม expectancy — ลดความเสี่ยงต่อไม้แบบเท่ากันทั้งปี
ซื้อ drawdown ด้วยกำไรอัตรา 1:1 พอดี (1.0% → 0.65% จะได้ DD y3 ~15.3% แต่กำไรเหลือ ~$70) และ EXP-022
สวีปเรื่องนี้ไปแล้ว

ผมไม่ได้แก้ `config/` หรือ `src/` · ไม่ได้แตะ Validation · ไม่ได้แตะปี Test · ไม่ได้ขยับเกณฑ์ promotion gate ใด ๆ
