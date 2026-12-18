# Scout รอบ 2026-11-01 — หากลยุทธ์มาแทนสัญญาณเดิม (เป้า +8%/ปี ที่ maxDD ≤ 15%)

**สถานะ:** exploratory ทั้งหมด ยังไม่มี pre-register · ไม่แตะ `src` `config` VPS · ไม่ commit · ไม่เขียนลง D:\ForexTrade D:\M1Project
**ผล:** ดู 24 กลไก ตาย 22 · รอดแบบมีเงื่อนไข 2 ตัว ซึ่งยังไม่ผ่าน bar แบบเต็ม ๆ · portfolio TSMOM ที่ brief อยากให้ดูเป็นพิเศษ **ตาย**

ป้ายตัวเลข: **[M]** วัดเองรอบนี้ · **[P]** จาก log/สแกนของโปรเจกต์ · **[S]** จากแหล่งภายนอก · **[A]** สมมติ

---

## 1. Bar แปลงเป็น Sharpe

+8%/ปี ที่ maxDD ≤ 15% คือ **Sharpe สุทธิราว 0.9–1.0** ไม่ใช่ "return/DD 0.53 ซึ่งดูไม่ยาก" [M, Monte Carlo daily, Gaussian และ t(4) ให้ผลเท่ากัน]

| Sharpe | vol ที่ทำ +8% | median maxDD 5 ปี | 10 ปี | P(ผ่านทั้งคู่) 10 ปี |
|---|---|---|---|---|
| 0.5 | 16.0% | 25% | 31% | 0% |
| 0.7 | 11.4% | 17% | 21% | 9% |
| 0.8 | 10.0% | 14% | 17% | 23% |
| 1.0 | 8.0% | 10.5% | 13% | 44% |

ถ้าล็อก median maxDD = 15% ที่ 10 ปี: Sharpe 0.3 ได้ +1.9%/ปี · 0.5 ได้ +3.7% · 0.7 ได้ +5.6% · 1.0 ได้ +10% [M]

## 2. ข้อเท็จจริงของ IC Markets ที่เปลี่ยนการคำนวณ

ที่มาหลัก: `D:\ForexTrade\reports\exp118_swap_ICMarketsSC-Demo_20260905.csv` [P] สแกนเดียว บน **บัญชี Raw demo 52972026** วันที่ 2026-09-05 · swap ลอยตัวได้ (EXP-118 วัดทองขยับ 8% ใน 10 วัน) · **ยังไม่ยืนยันว่า Standard เหมือนกัน**

**swap เป็น %/ปีของ notional (long / short):**

| กลุ่ม | long | short | markup ต่อข้าง = −(long+short)/2 |
|---|---|---|---|
| US500 / USTEC / US30 | −8.4 | −0.39 | **4.4%** |
| Stock/ETF CFD (interest_current) | −5.88 | +0.98 | 2.45% |
| ทอง | −4.81 | +3.38 | 0.72% |
| FX majors | ดูสแกน | ดูสแกน | 1.0–1.8% |
| BTCUSD, คริปโตทั้งหมด | **−20.0** | 0.0 | ไม่สมมาตร |
| XTI / XBR | +1.3 / +3.6 pts | −3.7 / −7.3 pts | long ได้รับ แต่ lot ใหญ่เกิน |

**lot ขั้นต่ำเทียบงบความเสี่ยง** ที่ $3,000, vol พอร์ต 8%, 12 สินทรัพย์ ⇒ งบต่อสินทรัพย์ 2.3% ของทุน (vol สมมติจากค่าระยะยาว [A], ราคา Yahoo วันที่ดึง [S])

| สินทรัพย์ | min lot | notional | vol/ปี ของ min lot %ทุน |
|---|---|---|---|
| EURUSD | 0.01 | $1,161 | 3.1% |
| JP225 | 1.0 | ~$405 | 2.8% |
| HK50 / AUS200 | 0.1 | ~$297 / $641 | 2.4% / 3.0% |
| US500 | 0.1 | $758 | 4.3% |
| XAGUSD | 0.01 (10 oz) | ~$493 | 5.4% |
| UK100 / F40 | 0.1 | ~$1,449 / $925 | 6.8% / 5.2% |
| **USTEC** | 0.1 | $2,838 | 21% |
| **ทอง** | 0.01 (1 oz) | ~$4,000 | **24%** |
| DE40 | 0.1 | ~$2,995 | 18% |
| US30 | 0.1 | $5,177 | 28% |
| XTIUSD | 0.5 (50 bbl) | ~$5,206 | **62%** |
| TY / US bond CFD | 1.0 | $11k–22k | เกินทุน |

**ของใหม่ที่ไม่เคยถูกบันทึก:** ETF CFD (SPY, QQQ, IWM, EEM, TLT, IEF, LQD, HYG, GLD, IAU, SLV, GDX, XLE, XLF, FXI, UNG ฯลฯ) **min 0.1 หุ้น** ถ้ามีบน Standard จริงจะแก้ปัญหา lot ได้หมด · ไม่พบ VXX/SVXY/UVXY/EFA/EWJ · USO long-only · **ค่าคอมยังไม่ชัด** แหล่งภายนอกขัดกันเอง ($0.02 vs $0.04/หุ้น vs ไม่มีบน Standard) และไม่มีตัวเลข minimum ต่อไม้ [S] · ถ้ามี minimum $1 ต่อข้าง ETF ทั้งกลุ่มตาย

## 3. ตาราง candidate ทั้ง 24

| # | กลไก | แหล่ง | ตัวเลขหลัก | คำตัดสิน |
|---|---|---|---|---|
| 1 | Portfolio TSMOM 23 CFD (FX7, ดัชนี10, ทอง เงิน น้ำมัน2, พันธบัตร2) | Moskowitz-Ooi-Pedersen; Hurst et al. | [M] 2004→2024-07: gross Sharpe 0.34 (12M/รายเดือน) 0.12 (1-3-12M/รายสัปดาห์) · หัก markup **−0.14 / −0.32** · ราย era 2015-19 −0.09, 2020-24 +0.03 | **KILL** |
| 2 | TSMOM ผ่าน ETF CFD 14 ตัว | เดียวกัน | [M] gross 0.59 / 0.39 · หัก markup 2.45% **0.23 / 0.06** (ยังดีเกินจริง เพราะไม่หัก r ฝั่ง long) | **KILL** |
| 3 | TSMOM หลัง round ตาม lot จริง | — | [M] $3,000: Sharpe 0.00, สัญญาณ 81% ถูกปัดทิ้ง, ถือเฉลี่ย 4.2/23 · $3,750: 0.00, 69%, 6.8/23 | **KILL** |
| 4 | **IBS mean reversion long, ดัชนีสหรัฐ** | Nagel 2012 (กลไก), Pagonidis 2013 (อ้อม) | ดู §4 | **ESCALATE** |
| 5 | IBS ดัชนียุโรป/เอเชีย | — | [M] DE40, F40, UK100 net ติดลบ 2010+ (spec ถือ 1 วัน t −1.6 ถึง −2.8 · spec exit หลัก ใกล้ศูนย์ ไม่มีตัวไหน t เกิน 0.7) | **KILL** |
| 6 | IBS FX | — | Yahoo ให้ Sharpe 2+ ซึ่งเป็น **artifact** · H1 จริง: −0.54 ถึง −0.03 ทุกคู่ทุกฝั่ง [M] | **KILL** |
| 7 | IBS ETF พันธบัตร โลหะ | — | [M] TLT 0.23, IEF −0.21, LQD −0.03, HYG −0.14, SLV −0.29, GLD 0.36 (ก่อน 2024-07-21) | **KILL** |
| 8 | Connors RSI(2) | ทั่วไป | [M] 5–8 ไม้/ปี ต่อดัชนี, 100 ไม้ ≈ 14 ปี | **KILL** ความถี่ |
| 9 | Turn-of-month long | McConnell-Xu; EXP-051 | [M] Sharpe 0.12–0.18 · 2010+ วันใน 5.6 vs วันนอก 4.4 bp | **KILL** |
| 10 | Overnight drift long | EXP-052 F3 | [M] คืนปกติ 1.4–3.1 bp vs swap ~3.35 bp ต่อวันทำการ | **KILL** |
| 11 | ฝั่ง short ของ IBS>0.8 | — | [M] SPY/QQQ/IWM −0.18 ถึง −0.37 | **KILL** |
| 12 | Swap dodge: ปิดก่อน rollover เปิดใหม่หลัง | ใหม่ | เลขคณิต ทองประหยัด ~3.7%/ปี ของ notional · แต่ 1 oz = 1.33× ทุน และ long/flat DD ราว −40% [P] | **KILL** ในฐานะ signal · เก็บเป็นเครื่องมือลด swap |
| 13 | Vol-managed long index | Moreira-Muir | [M] B&H CFD หลัง swap Sharpe 0.05–0.18 | **KILL** |
| 14 | FX carry basket | Menkhoff et al. | swap บวกสูงสุด G10 ≈ +2.5%/ปี [P] · ต้องถือ ≥3.3× notional เพื่อ 8% · Sharpe ไม่ถึง 0.5 [A] | **KILL** |
| 15 | Short VIX | Simon-Campasano | [M] SVXY: R/DD 0.18 ทุกขนาด, วันแย่สุด −83% · ETP ไม่มีที่ IC | **KILL** |
| 16 | Short UNG (contango) | โครงสร้าง roll | [M] R/DD 0.12, Sharpe 2018-21 0.05, 2022-25 0.25 | **KILL** |
| 17 | Short ทั้ง TQQQ และ SQQQ | "decay" | พีชคณิต: ETF daily rebalanced เป็น martingale ใต้ iid, decay เป็นผลต่อ median ไม่ใช่ mean, ผู้ short ถือ payoff เว้าลง | **KILL** |
| 18 | Pre-FOMC drift บนดัชนี | Lucca-Moench | 8 ครั้ง/ปี · หายไปหลัง 2015 (Kurov et al.) [S] | **KILL** |
| 19 | Month-end rebalancing | Harvey et al. 2025 | −17 bp วันถัดมา [S], ≤12 ครั้ง/ปี ⇒ ≤+2%/ปี, Sharpe เต็มที่ราว 0.5 [เลขคณิต] | **KILL** เดี่ยว · ยังไม่วัด |
| 20 | Stock CFD: reversal ข้ามหุ้น, PEAD | Nagel 2012 | ไม่ได้วัด ต้องมีข้อมูลหุ้นและค่าคอมที่ยังไม่รู้ · long −5.88% | **KILL** ความสามารถ |
| 21 | น้ำมัน, แก๊ส, พันธบัตร CFD | — | min lot 62% ถึงเกินทุน [§2] | **KILL** lot |
| 22 | ทองทุก horizon ระดับวันขึ้นไป | — | 1 oz vol 24% ของทุน, DD เกิน 15% ก่อนจะมี signal | **KILL** lot |
| 23 | **BTC long/flat trend** | Liu-Tsyvinski 2021 | ดู §5 · dead list ฆ่าคริปโตที่ horizon สั้น รอบนี้ 13 switch/ปี และคิด swap −20% ครบ | **ESCALATE แบบมีเงื่อนไข** |
| 24 | ETH long/flat | — | [M] Sharpe 0.60–0.86, plateau ไม่เรียบ, 8 ปี | **KILL** |

วรรณกรรมสอดคล้องกับ #1: trend ช้า Sharpe 0.40 ในปี 2009–2025 เทียบ 0.70 ในปี 1995–2009 (arXiv 2607.01550) [S] · **คำตอบคำถามชี้ขาดของ brief:** swap และ lot ตัดสินทั้งคู่ และยังตายก่อนจะถึงขั้นนั้นเพราะ gross Sharpe หลัง 2009 ต่ำกว่า bar 2–3 เท่า · EXP-042 ที่พบ FX trend พลิกลบก็ตรงกัน

---

## 4. Candidate #1: IBS long reversal บน USTEC

```
Mechanism   : ซื้อวันที่ปิดใกล้ low ของวัน ขายเมื่อเด้ง
              คนเสีย = ผู้ลด risk ใกล้ปิดตลาด: vol-target, dealer short gamma, leveraged ETF
              ผู้ถือคู่สัญญาได้ค่าจัดหา liquidity (Nagel 2012) และ hedging ดันราคาปิดแล้วกลับ (Baltussen 2021)
Rule        : IBS = (C-L)/(H-L) ของ cash session 09:30-16:00 NY
              เข้า long ที่ราคาปิด ถ้า IBS < 0.20 และ rv20 <= 0.30
              ออกเมื่อ close > high ของวันก่อน หรือครบ 5 session · ไม่มี stop ต่อไม้
Instrument  : USTEC · ไม่ใช้ US500 เพราะ gate เดียวกันไม่ช่วย
Frequency   : ~25 ไม้/ปี, เฉลี่ย 4.4 คืน, อยู่ในตลาด 30% ของวัน
Already     : ไม่เคยทดสอบ · EXP-049..052 ดูเฉพาะ intraday และ gap · RSI ตายแค่บนทอง M1/M5
Confidence  : 15-25% ที่ผ่าน bar เดินหน้า
```

**ตัวเลข [M]** net ของ swap r+4.4% (r=^IRX ย้อนหลัง) และ 2 bp RT ซึ่งแพงกว่าสเปรด 1 จุด (0.35 bp) ราว 5 เท่า · ไม่รวมเงินปันผล (เข้าข้างกลยุทธ์น้อยลง) · 1× notional

| ชุด | CAGR | vol | Sharpe | maxDD | R/DD |
|---|---|---|---|---|---|
| USTEC ไม่มี gate 2000→2025-10 | 11.4% | 20.6% | 0.62 | **−63.8%** | 0.18 |
| USTEC gate 0.25 | 7.8% | 10.1% | 0.80 | −14.8% | **0.53** |
| USTEC gate 0.30 | 10.0% | 11.6% | 0.88 | −19.3% | 0.52 |
| USTEC gate 0.35 / 0.40 | 11.3% / 11.6% | 13.6% / 14.6% | 0.86 / 0.83 | −19.3% / −20.4% | 0.58 / 0.57 |
| gate 0.30 เข้าที่ open วันถัดไป (มองร้าย) | 7.7% | 11.1% | 0.73 | −19.1% | 0.40 |
| **CFD H1 จริง** gate 0.30, 2010-11→2025-10 | 8.6% | 11.4% | 0.78 | −16.9% | 0.51 |
| CFD H1 จริง gate 0.25 | 7.3% | 10.2% | 0.74 | −11.7% | 0.62 |
| US500 ไม่มี gate | 6.4% | 14.3% | 0.51 | −45.9% | 0.14 |
| US500 gate 0.25 | 4.9% | 10.2% | 0.52 | −40.5% | 0.12 |

- ระดับไม้ gate 0.30: n 640, เฉลี่ย +40.7 bp, SD 205 bp, t 5.02, ชนะ 71.7%, PF 1.66, PF ไม่นับ 5 ไม้ดีสุด 1.60
- รายปี gate 0.30: ลบ 3 ปีจาก 26 (2000 −8%, 2005 −1%, 2022 −4%)
- หลักฐาน timing: วันถือ vs วันไม่ถือ USTEC 15.7 vs −3.3 bp ต่อวัน t 4.12 · US500 t 3.68 · US30 t 3.31 · US2000 t 3.25 · ทั้ง 12 เซลล์ era-ดัชนี บวก
- Plateau: threshold 0.10–0.20 × max hold 2–10 วัน Sharpe 0.59–0.74 (USTEC ไม่มี gate) ไม่มี spike · spec ใกล้เคียง (`ibs1`, `rsi2`) ทิศเดียวกัน

**จุดอ่อน (อ่านก่อนเชื่อ):**
1. **gate ป้องกัน DD ด้วยเหตุการณ์เดียว** ปี 2000–02 rv ของ NDX สูงเกิน 30% แทบตลอด จึงไม่เทรด · gate เดียวกันบน US500 ไม่ช่วยเลย (−40% ถึง −49%) · ตลาดหมีช้า vol ต่ำยังไม่ถูกทดสอบจริง
2. **beta 0.57** alpha เต็มช่วง 7.5%/ปี t 2.82 แต่ปี 2010–19 แค่ 2.1%/ปี t 0.76
3. spec นี้เลือกหลังเห็น 3 แบบ และ gate เลือกหลังเห็นผล · ดูแล้ว ~410 เซลล์ในตระกูลนี้ เกณฑ์ราว t 3.5 · ผ่านเฉพาะ in-vs-out ไม่ผ่านที่ alpha
4. ยุโรปและเอเชียไม่มีผล กลไกต้องอธิบายได้ว่าทำไมมีแค่สหรัฐ
5. ไม่มี stop: ไม้แย่สุด −8.3% ของ notional · gate 0.30 ที่ 1× วันแย่สุด −6.1% · วันขาดทุนเกิน 2% ราว 4.6 วัน/ปี · เกิน 3% ราว 1.1 วัน/ปี
6. **`cfo.daily_loss_limit_pct: 2.0` และ `risk_per_trade_pct` ใช้กับกลยุทธ์นี้ไม่ได้** ต้องออกแบบ breaker ระดับพอร์ตใหม่

## 5. Candidate #2: BTC long/flat trend (เป็นตัวกระจายเท่านั้น)

```
Mechanism   : ไม่มีคนถูกบังคับ มีแต่ momentum ของผู้เข้าตลาดช้า และ long จ่าย funding แพง
              **อ่อนกว่า #1 ตามเกณฑ์ของโปรเจกต์** · ใช้เพราะ corr กับ #1 = 0.06
Rule        : long BTCUSD เมื่อ close > SMA100 รายวัน มิฉะนั้น flat · 6.4 ไม้/ปี
Confidence  : 15-20% ที่เดินหน้าได้ Sharpe > 0.6
```

**ตัวเลข [M]** 2014-09→2025-10, swap −20%/ปี [P], สเปรด 4 bp ต่อข้าง [A] · ที่ 0.2× notional

| SMA | CAGR | vol | Sharpe | maxDD | R/DD |
|---|---|---|---|---|---|
| 50 | 11.7% | 9.7% | 1.19 | −15.6% | 0.75 |
| 100 | 10.5% | 10.2% | 1.03 | −16.3% | 0.64 |
| 200 | 9.8% | 10.6% | 0.93 | −19.8% | 0.49 |
| B&H | 10.0% | 13.5% | 0.77 | −28.9% | 0.35 |

**จุดอ่อน:** ตัวอย่าง 11 ปีของสินทรัพย์เดียวที่รอดมาได้ · SMA100 Sharpe ลดตาม era 1.57 → 0.95 → 0.69 → 0.63 · **กำไร 72% มาจาก 3 ไม้**, median ไม้ −0.4% · swap −11.6%/ปี ของ notional ต่อให้ไม่ได้กำไร · ถ้า drift BTC ลงมาต่ำกว่าราว 15%/ปี [ประมาณเอง] sleeve นี้ไม่เหลืออะไร · งาน top-20 เหรียญ Sharpe 1.57 (Zarattini et al.) [S] เป็น backtest ไม่นับเป็นหลักฐาน

## 6. พอร์ต 2 sleeve ที่ lot จริง

ต้นทุนรวมต่อปี [เลขคณิต]: USTEC 0.1 lot swap $0.68/คืน × ~110 คืน ≈ $75 · BTC 0.01 lot swap ~$0.43/คืน × ~210 คืน ≈ $90 · สเปรด ≈ $20 ⇒ **≈ $185/ปี** (6.2% ของ $3,000, 4.9% ของ $3,750) รวมอยู่ในตัวเลขด้านล่างแล้ว

| ทุน | ชุด | CAGR | maxDD | R/DD | Worst day | ลด mean 50%: CAGR / DD / R/DD | P(ผ่าน 5 ปี) เต็ม / ลด 50% |
|---|---|---|---|---|---|---|---|
| $3,000 | USTEC 0.1 + BTC 0.01 (.95× + .26×) | 24–25% | **−20 ถึง −21%** | 1.13–1.26 | −6.9% | 11% / −28% / 0.38 | 9–17% / 2–3% |
| $3,750 | เดียวกัน (.76× + .21×) | 19–20% | **−16 ถึง −17%** | 1.11–1.24 | −5.6% | 9% / −23% / 0.38 | 32–45% / 9–12% |
| $3,000 | USTEC เดี่ยว gate .25 (.95×) | 7.5% | −14.0% | 0.53 | −5.8% | — | 41% / 10% |
| $3,750 | USTEC เดี่ยว gate .30 (.76×) | 7.7% | −15.0% | 0.51 | −4.6% | — | 46% / 11% |

แถวพอร์ตครอบคลุม 2015→2025-10 (10.8 ปี) · แถว USTEC เดี่ยวครอบคลุม 2000→2025-10 · P(ผ่าน) จาก block bootstrap 30 วัน 3,000 เส้นทาง [M]

**อ่านตรง ๆ:**
- **ไม่มีชุดไหนผ่าน bar แบบสะอาด** · พอร์ตในตัวอย่างผ่าน R/DD แต่ DD เกิน 15% · USTEC เดี่ยวผ่าน DD แต่กำไรต่ำกว่า +8% นิดหน่อย
- **ที่ $3,000 พอร์ต 2 ขาทำไม่ได้** เพราะ lot ขั้นต่ำลดไม่ลง ต้องใช้ขาเดียว · ผมไม่เสนอเพิ่มทุน
- ถ้า edge จริงเหลือครึ่งเดียว ซึ่งเป็นกรณีปกติหลังเลือกจากการมองเห็นผล **ทุกชุดตก bar**

## 7. Kill conditions

| ลำดับ | การวัด | ตาย ถ้า |
|---|---|---|
| K1 | `symbol_info` บน terminal Standard จริง อ่านอย่างเดียว: USTEC, BTCUSD, QQQ.NAS | Standard ไม่มี · USTEC long swap แย่กว่า −12%/ปี · สเปรด 16:00 NY เกิน 3 จุด · BTC swap แย่กว่า −25%/ปี |
| K2 | USTEC CFD M15 2010-11→2025-10 ด้วย spec เดียวที่ pre-register | Sharpe < 0.60 หรือ in-vs-out t < 2.5 |
| K3 | Alpha เทียบ B&H หลังรวม swap | alpha t < 2 ทั้งช่วง |
| K4 | Holdout 2025-11-01→2026-10-31 อ่านครั้งเดียว | เฉลี่ยต่อไม้ net ≤ 0 (ราว 25 ไม้) |
| K5 | BTC ช่วง 2021→2025-10 หลัง swap จริงของ Standard | Sharpe < 0.4 ⇒ ตัดขา BTC |
| K6 | Forward paper ระดับพอร์ต | ครบ 12 เดือน ผลสะสม < −1 SE หรือ DD > 15% ⇒ หยุด |

## 8. งาน pre-register ให้ param-tuner

1. **K1 ก่อนทุกอย่าง** ใช้เวลาไม่กี่นาที · ถ้าตายจบงาน
2. ล็อก spec เดียว: IBS < 0.20, rv20 ≤ 0.30, exit close > prior high หรือ 5 session · neighbor 0.25/0.35 รายงานเป็น robustness ห้ามเลือกใหม่
3. ใช้ M15 CFD คำนวณ H/L cash session · รับมือ DST · เข้าไม้ 15:58 NY หรือหลังปิด 16:01–16:10 ก่อน swap 17:00 NY · **ระบุ execution ก่อนรัน**
4. ใส่ swap จริงตาม r + 4.4% ซ้อน sensitivity 3.4% และ 5.4%
5. นับสถิติระดับพอร์ต: Sharpe, maxDD, R/DD, block bootstrap · ระดับไม้: ใช้ gate PF ≥ 1.3, ≥ 200 ไม้, PF ไม่นับ 5 ไม้ดีสุด ≥ 1.0 (ในตัวอย่างผ่านหมด)
6. ตัวอย่างที่ต้องใช้: t = 2 ที่ +40 bp SD 205 bp ≈ **100 ไม้ ≈ 4 ปี** · ระดับ Sharpe 0.9 ≈ 5 ปี · Sharpe 0.7 ≈ 8 ปี · gate paper 100 ไม้จึงใช้ราว 4 ปี ต้องตัดสินใจว่าจะใช้เกณฑ์ระดับพอร์ตแทนไหม (เป็นการเปลี่ยนวิธีวัด ไม่ใช่ผ่อน gate เจ้าของต้องอนุมัติ)
7. ออกแบบ breaker ระดับพอร์ตก่อน paper เพราะ daily 2% ใช้ไม่ได้
8. ระบบต้องเพิ่ม: symbol spec ต่อตัว (contract 1, lot 0.1, swap โหมด margin_ccy), นาฬิกา NY, วันหยุดสหรัฐ

## 9. วินัยและข้อจำกัด

- **การเปรียบเทียบ ~490 เซลล์** [นับเอง]: TSMOM ~40 · IBS และครอบครัว ~410 · อื่น ๆ ~40 · ทุกตัวเลขในรายงาน in-sample เพราะผมเห็นข้อมูลหมดแล้วจนถึงวันตัด
- **Holdout ที่ยังสะอาด:** ดัชนี, BTC, สินทรัพย์อื่น 2025-11-01 เป็นต้นไป · loader ตัดที่ 2025-10-31 · ของเชื่อมกับทอง (GLD, IAU, GDX และทุกพอร์ตที่มีทอง) ตัดที่ 2024-07-21 · **ไม่ได้จำลองทองใน 2024-07-22→2026-07-21** · ใช้ราคาล่าสุดจาก Yahoo เฉพาะคำนวณขนาด lot
- **ข้อมูล:** Yahoo daily [S] ดัชนีเชื่อถือได้ ยืนยันด้วย H1 CFD corr 0.996–0.998 · **ห้ามใช้ OHLC FX จาก Yahoo** H/L ไม่ตรงกับ close (ให้ Sharpe 2+ ปลอม) · สเปรด ETF และ BTC บน Standard เป็นข้อสมมติ
- **swap ย้อนหลังเป็นโมเดล** จากการอ่านครั้งเดียว ไม่ใช่ swap จริงในอดีต
- **สมมติที่ไม่ได้วัด:** เข้าที่ราคาปิดวันเดียวกัน (ในทางปฏิบัติใกล้เคียงได้เพราะ CFD เปิดถึง 17:00 NY), ไม่มี slippage ในวันผันผวน, swap ไม่เปลี่ยน
- ใช้ค่า markup ตัวเดียวกับทุกยุค

**ข้อสังเกตนอกงาน:** `experiments/d1_trend_feasibility_2026-11-01.py` บรรทัด 28 วนหน้าต่าง `AT Val 24-25` และจำลอง long/flat ทองในช่วง 2024-07-22→2025-07-21 ซึ่งเป็นหน้าต่างห้ามจำลอง · NOTE ในล็อกไม่ได้ระบุ · ควรตรวจว่าใช้ผลนั้นตัดสินอะไรหรือไม่ (ผมไม่ได้รันสคริปต์นั้น)

## 10. ไฟล์

สคริปต์ทั้งหมดอยู่ที่ `D:\AutoTrade\experiments\scout_2026-11-01_replacement_*.py` (`lib`, `dl`, `dl2`, `m1`..`m12`) · path ข้อมูลชี้ไป scratchpad ของ session นี้ รัน `dl` ใหม่ก่อนใช้ (loader ตัด holdout ให้เอง)

## แหล่งอ้างอิง

- Moskowitz, Ooi, Pedersen (2012) https://www.sciencedirect.com/science/article/abs/pii/S0304405X11002613
- Hurst, Ooi, Pedersen, A Century of Evidence https://www.aqr.com/Insights/Research/Journal-Article/A-Century-of-Evidence-on-Trend-Following-Investing
- Is Trend Still Your Friend? (Sharpe 0.70 → 0.40) https://arxiv.org/pdf/2607.01550
- Nagel (2012) Evaporating Liquidity https://econpapers.repec.org/RePEc:nbr:nberwo:17653
- Kinlay สรุป Pagonidis (2013) IBS Effect https://jonathankinlay.com/?p=2199 (อ้อม, ไม่มี effect size, อ่านแค่สรุป)
- Baltussen et al. (2021) https://www.sciencedirect.com/science/article/abs/pii/S0304405X21001598
- Kurov, Wolfe, Gilbert, Disappearing Pre-FOMC Drift https://www.skidmore.edu/economics/documents/KurovWolfeGilbert-TheDisappearingPre-FOMC-Announce-Drift-200914.pdf
- Harvey, Mazzoleni, Melone https://www.nber.org/papers/w33554 · ตัวเลข 17 bp จาก abstract ผ่านผลค้นหา
- Liu, Tsyvinski, Risks and Returns of Cryptocurrency https://papers.ssrn.com/abstract=3226806
- Zarattini, Pagani, Barbon, Catching Crypto Trends https://ideas.repec.org/p/chf/rpseri/rp2580.html
- หน้า IC stock CFD https://ic.com/global/en/trading-markets/stocks · เงื่อนไข https://ic.com/global/en/trading-pricing/trading-conditions (ไม่ระบุค่าคอม)
