# Live parity replay — 2026-07-22 → 2026-10-22 (2026-10-24)

## สรุปภาษาไทย

**คำตัดสิน: ช่วงนี้กลยุทธ์ขาดทุนเอง (bad stretch) ไม่ใช่ live ทำงานผิดจาก backtest**

- เอา backtest engine มาวิ่งช่วงเดียวกับ paper trading จริงเป๊ะ ๆ โดยเปิดกลไกครบเท่าที่ deploy จริง (circuit breaker ทั้งสองเกต, news protection, news entry blackout พร้อม calendar จริง) รวมยอดฝาก +$1,000 วันที่ 2026-09-05 และ cost model ครบ ผลคือ **backtest ก็ขาดทุนเหมือนกัน: 67 ไม้, −$257.64, PF 0.79, avgR −0.136** เทียบกับ **live 62 ไม้, −$276.81, PF 0.75, avgR −0.178** สองฝั่งห่างกันแค่ **−$19.17** (≈ −0.04R ต่อไม้)
- จับคู่ไม้ได้ 50 จาก 62 (ตรงแท่งเดียวกัน 41 คู่, คลาดกัน ±1 แท่ง 9 คู่) 41 คู่ที่ตรงแท่งมีระยะ SL เท่ากันเป๊ะ 37 คู่ อีก 4 คู่ต่างกันไม่เกิน $0.12 ขนาด lot ตรงกันทั้ง 50 คู่ (รวมช่วงหลังฝากเงินด้วย) และราคาเข้าต่างกันเฉลี่ยไม่กี่เซนต์ แปลว่าฝั่ง Council, การคำนวณ SL, sizing และ fill ของ live ตรงกับ engine
- ส่วนต่างรายไม้มีจริงแต่หักล้างกันเอง: ในไม้ที่จับคู่ได้ **live ทำได้ดีกว่า engine +$205.90** (+0.109R ต่อไม้, t=2.0) ส่วนใหญ่มาจากตอนออก เพราะ engine ประมาณ news protection และ time stop แบบระวังเกินไป แต่ **ไม้ที่มีแค่ฝั่ง live เสีย −$188.31** และไม้ที่มีแค่ฝั่ง backtest ได้ +$36.76 ซึ่งเกิดจากลำดับไม้ที่แยกทางกัน (สถานะ breaker ต่างกัน, ถือไม้ค้างอยู่คนละช่วง) บวกกลไกที่ engine กับ live ทำไม่เหมือนกันอีก 2 จุด
- ความมั่นใจ: ข้อสรุปที่ว่า "ยอดรวมของ live กับ backtest เท่ากัน" ค่อนข้างแข็ง เพราะสองฝั่งมีไม้ซ้อนกันเยอะ แต่**ข้อสรุปเรื่อง edge ของกลยุทธ์ยังสรุปจากช่วงนี้ไม่ได้** (62 ไม้ ต่ำกว่าเกณฑ์ขั้นต่ำ 100 ไม้) อีกทั้ง backtest แบบ deployed parity บน Train ก็มี avgR ราว 0 อยู่แล้ว (−0.007 ± 0.041, PF 0.96/0.96/1.03) ช่วงนี้ที่ −0.136 ± 0.129 จึงอยู่ในขอบเขตความผันผวนปกติของกลยุทธ์ที่ edge ใกล้ศูนย์ (t ≈ −0.95)
- **ตัวเลขอ้างอิง avgR +0.02~+0.05 ที่เคยใช้เทียบ มาจาก book คนละแบบ** (ปิดกลไกข่าว และนับ R รายเรคคอร์ด) ถ้าเทียบแบบเดียวกันจริง ๆ ระบบที่ deploy อยู่มี expectancy ราว 0 ไม่ได้เป็นบวก
- พบกลไกที่ engine กับ live ไม่ตรงกัน (ยังไม่ได้แก้อะไร เป็นแค่รายงาน): (1) ขอบเวลาของ news blackout ห่างกันไม่กี่วินาที (2) นาฬิกาที่ Shield ใช้นับ cooldown ห่างกัน 1 ชั่วโมง (3) engine สั่ง news protection เร็วไป 1 แท่งเมื่อข่าวออกนาที :30 (4) engine ไม่มี stale-bar gate ที่ live เพิ่มเข้ามาเมื่อ 08-24 (5) **gate 3 ของ circuit breaker (DD 8%) น่าจะควรตัดเมื่อ 2026-08-28 แต่ไม่ตัด** (DD ของ closed-trade อยู่ที่ 8.29%) สาเหตุที่น่าจะเป็นคือ bug ที่ peak ถูกตั้งค่าใหม่ทุกครั้งที่ restart ซึ่งแก้ไปแล้วเมื่อ 09-05 ข้อนี้ยังไม่ได้ยืนยัน

---

## 1. Setup (what was replayed)

| item | value |
|---|---|
| Harness | `experiments/live_parity_2026-10-24.py` (subclasses EXP-032 `ArmRun`, the lineage of `dd_diagnostic_2026-09-18.py --arm DL --news EP`) |
| Book | **P0 = DL × EP**: both entry-blocking circuit-breaker gates (real `CircuitBreaker`), Watchman news protection + Risk Voice news entry blackout on the real calendar, Shield, Watchman structure/time stop, min-lot cap 1.5% |
| Account | $3,000 from 2026-07-22; **+$1,000 deposit effective 2026-09-05 00:00** applied to both sizing equity and breaker equity/peak |
| Cost | commission $0 (IC Markets Standard), slippage = 1 bar spread + spread baked into the fill, EXP-018 swap |
| Frame | 2026-04-21 08:00 (1,500 warm-up bars) → 2026-10-23 22:00; decisions allowed only for signal bars 2026-07-22 00:00 → 2026-10-22 23:00 |
| Config | current `config/base.yaml`. No strategy parameter changed during the window (config commits since 07-22 only add execution keys: market-closed deferral, `max_bar_age_multiple`) |
| Fidelity | F1 null-injection: wrappers inert (gates off, deposit 0, no gate) = plain `run_backtest`, byte-identical (159 trades). F2 fast-path vs slow-path for P0 on this frame, byte-identical (68/68) |

Output files: `experiments/live_parity_2026-10-24_out.txt` (RESULT JSON), `experiments/live_parity_2026-10-24_match.csv` (trade-by-trade), `experiments/live_parity_2026-10-24_fidelity_out.txt`, `experiments/live_parity_2026-10-24_reference_out.txt`.

## 2. Side by side (closed positions; R = net / full initial risk, half-closes merged)

| | trades | net $ | PF | win rate | avgR (SE) | maxDD $ / % * |
|---|---|---|---|---|---|---|
| **Live** | 62 | **−276.81** | 0.753 | 41.9% | **−0.178** (0.130) | 373.84 / 9.25% |
| **Backtest P0 (DL×EP)** | 67 | **−257.64** | 0.791 | 40.3% | **−0.136** (0.129) | 413.75 / 10.04% |
| Backtest C0×EP (no brake, context) | 77 | −142.46 | 0.899 | 41.6% | −0.081 (0.127) | 422.47 / 9.98% |
| Backtest W500 (500-bar rolling signal window, diagnostic) | 64 | −299.94 | 0.746 | 39.1% | −0.185 (0.127) | 399.61 / 9.83% |
| Reference: P0 book on Train y1–y3, same R definition | 747 | −138.18 | 0.96 / 0.96 / 1.03 | — | **−0.007** (0.041) | 17.3 / 15.4 / 23.6% |

\* Cash-flow-adjusted: at the deposit, the running peak is raised by the deposit as well, so the deposit does not count as a recovery.

Exit mix, live: SL 28 · news 14 · time 9 · TP 5 · structure 4 · reconciled 2. Backtest P0: SL 34 · news 16 · TP 8 · time 7 · structure 2.
The backtest also opens a SELL at 2026-10-22 17:00 (signal bar 16:00), still open at end of data. This is the same position as live's open ticket 2028401260.

## 3. Match (direction + entry bar, ±1 bar)

**50 matched** (41 exact bar, 9 at ±1) · **12 live-only** · **17 backtest-only**. W500 matches 49 / 13 / 15, so live's rolling 500-bar indicator history explains none of the mismatches.

Matched-pair fidelity: of the 41 exact-bar pairs, 37 have an **identical stop distance** and the other 4 differ by at most $0.12. Lot sizes are identical in all 50 pairs (deposit model exact). Live entry is on average $0.075/oz worse than the engine's fill (median −$0.02); the engine already charges 2 × the 5-pt spread. Live's recorded entry spread has a median of 5 pts, which matches the bar spread.

### Live-only trades (12, −$188.31): why the backtest did not take them

| cause | n | live net $ | trades |
|---|---|---|---|
| backtest already in a position (sequence cascade) | 5 | −98.70 | L1, L5, L26, L46, L52 |
| **RV news-blackout boundary** (event exactly at decision−30 min) | 3 | −64.79 | L2 (EIA 17:30), L22 (EIA 17:30), L45 (claims 15:30) |
| backtest's own breaker halted (its streak differed) | 3 | +13.32 | L6, L7, L56 |
| **Shield cooldown clock** (engine 3.00h vs live 4.00h elapsed) | 1 | −38.14 | L28 |

### Backtest-only trades (17, +$36.76 to the backtest): why live did not take them

| cause | n | bt net $ | note |
|---|---|---|---|
| live already in a position (cascade) | 5 | +1.05 | 07-29, 08-13, 08-31, 09-16, 09-25 |
| live breaker halt (different streak; manual 4→0 reset 08-23) | 5 | −51.83 | 08-26, 08-27, 08-28, 10-06, 10-07 |
| live not trading yet (10:00/11:00 sends rejected "AutoTrading disabled") | 1 | +64.98 | 07-22 02:00 |
| live Friday-23:00 bar decided Monday 01:01 → `market closed` reject | 1 | +80.55 | 08-24 01:00 |
| live Council borderline (near-threshold); W500 also skips it | 1 | +50.73 | 08-07 07:00 |
| live calendar export unavailable → fail-safe veto | 1 | −37.06 | 07-27 02:00 |
| live min-lot block (live equity lower than the backtest's at that moment) | 1 | −45.16 | 09-02 14:00 |
| live Shield cooldown (follows live-only L45) | 1 | −42.18 | 09-24 18:00 |
| no live record of any kind (W500 takes it; restart/outage suspected, **unverified**) | 1 | +15.68 | 08-04 16:00 |

## 4. Gap decomposition: live − backtest = −$19.17 (ΣR −11.05 vs −9.09)

| bucket | $ | ΣR |
|---|---|---|
| **(a) matched pairs, different outcome** | **+205.90** | +5.43 |
| · entry slippage | +15.35 | |
| · SL fill / overshoot (22 SL-SL pairs: live −1.053R vs bt −0.997R) | −38.09 | |
| · same exit path, different price (mostly news-protection timing) | +55.09 | |
| · exit-path divergence (6 pairs) | +176.19 | |
| · cost (swap) | −2.63 | |
| **(b) live-only trades** | **−188.31** | −5.31 |
| **(c) backtest-only trades (minus)** | **−36.76** | −2.09 |
| **total** | **−19.17** | −1.96 |

Matched ΔR = +0.109R/trade, SE 0.054, t = 2.02 (n = 50) **in live's favour**.

The 6 exit-path divergences: id 4 (+$32.65) and id 23 (+$28.43) had the backtest entering 1 bar earlier; id 30 (+$50.83) the engine news-protected at +0.5R while live ran to TP; id 48 (+$30.41) live's intrabar time stop fired, while the engine evaluates only at bar close and was later stopped out; id 55 (+$34.05) live's news-protection close failed on network errors and reconciled at +0.65R, while the engine took a structure exit at −0.89R (live was lucky here); id 38 (−$1.28).

(b)+(c) grouped by mechanism (−$225.07): slot/sequence cascades −99.75 · breaker-state divergence +65.15 · **engine-vs-live mechanism boundaries −102.93** (RV boundary −64.79, Shield clock −38.14) · live operational events −124.15 (pre-start −64.98, Friday-bar reject −80.55, no-record −15.68, calendar outage +37.06) · sizing/indicator/cascade-shield +36.61.

## 5. Verdict

**Bad stretch, not an implementation gap.** The engine, replaying the deployed book over the same 13 weeks, loses $257.64. Live loses $276.81. The aggregate gap is −$19.17 (−0.04R/trade), about 7% of live's loss.

How confident:
- *High* that no large systematic execution gap exists in P&L. The two books share 50 trades. Stops, lots and entry prices on matched trades agree almost exactly. The biggest per-trade difference (exits) favours live.
- *Not significant either way* on the components. The matched advantage (t = 2.0) and the unmatched disadvantage (−$225 over 29 trades) are both inflated by single trades and by path dependence. They roughly cancel. With 62 trades (below the rule-6 floor of 100), no bucket supports a directional claim about live being better or worse than the engine.
- *About the strategy:* the window's backtest avgR of −0.136 ± 0.129 sits about 0.95 SE below the same book's Train expectancy, −0.007 ± 0.041. That is a mildly bad quarter for a strategy whose deployed-parity edge on Train was already about zero (PF 0.96–1.03). The "~0.2R/trade worse than backtest" premise compared live with a different book: the news-off reference, with record-level R.

## 6. Engine/live mechanism differences found (reported only; nothing changed)

1. **RV news-blackout boundary.** The engine evaluates Risk Voice at exactly the bar-close instant. The window `[now−30m, now+45m]` is inclusive, so an event at hh:30 vetoes the hh+1:00 decision. Live decides 1–5 s after the close and excludes it. Every 15:30 / 17:30 US release produces this mismatch: 3 live-only trades here.
2. **Shield cooldown clock.** The engine runs Shield's cooldown on the bar-OPEN clock (`clock`), while live uses the decision time, one bar later. The engine's 4h cooldown therefore behaves like 5h. 1 trade here.
3. **News protection fires one bar early for hh:30 events.** The engine widens the window to `[bar_open, bar_open+90m]` inclusive, so the hh−1:00 bar sees the hh:30 event. Live can only see it from hh:00. Exits were about 1.0h earlier in ids 31, 43, 44, 62 (and 9). Combined with bar-granularity touch detection, the engine is *conservative* here.
4. **Stale-bar gate not modelled.** Since 361431b (08-24), live withholds the Friday-23:00 bar, which is published at Monday's open. The engine still takes those signals and fills at Monday's 01:00 open; Risk Voice's Friday check sees Saturday 00:00. The 08-24 trade was rejected live for "market closed" just before the gate shipped.
5. **Watchman time stop.** Live polls intrabar, the engine checks only at bar close (id 48).
6. **Circuit-breaker gate 3 (8% DD halt) probably failed to latch live.** The closed-trade equity fell from a 3,043.13 peak to 2,791.00 at 2026-08-28 04:40, an 8.29% drawdown (floating P&L could only deepen it). No `HEAVY` trigger exists in the journal. The likely cause is the pre-09-05 peak re-baselining on restart that `828b308` fixed. **Unverified**: the VPS breaker-state history was not read. Separately, the owner's manual 4→0 counter reset on 08-23 is not modelled; without it, live 27 and 28 (both losses, −$66.23) would have been blocked.

## 7. Limitations

- Live re-seeds 200 bars on every restart. W500 emulates only the steady-state 500-bar window, and restart times were not reconstructed. W500 matches worse than P0, so this is unlikely to matter.
- The engine keeps its own breaker state. Live's halts differ (manual reset 08-23; the breaker was not fed at all until the 2026-07-23 fix 5b3a592). Breaker-driven mismatches are path effects, not errors.
- Calendar: 2026-07-22 → 08-03 comes from the MT5 dump; 08-03 onward from the VPS live archive (the same feed live used). There are no uncovered spans. Archive rows are what the exporter saw about 2 days ahead, so a late-added event would be missing in both.
- The journal context is a nightly backup taken 2026-10-24 00:30 server. It covers the window fully.
- n = 62 / 67: below rule 6's 100-trade floor for any strategy conclusion.
