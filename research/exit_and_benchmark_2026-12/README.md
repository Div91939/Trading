# Success-exit alternatives and fair benchmarks (2026-12-12)

This study uses the dry run's current model: realistic fills, charges,
Rs 10k a trade, no cap, and split artifacts quarantined (AFCOM, PARAS,
PGIL). The −10% hard stop and 30-day timeout stay fixed, by the user's
decision. Only the **success exit** varies.

Variants were compared on 2022–2025 entries (selection) and checked on 2026
entries (holdout). Full output is in `results.txt` and `exit_variants.csv`.

## 1. Is the 2% trail too tight? Yes.

Smallcaps move about 4–5% a day (ATR), so a 2% trail sits inside normal
daily noise and sells winners on ordinary wobbles. The stocks kept rising
after trail exits: +3.6% on average over the next 20 days (Combined 2026).

| Success exit | Avg net 22–25 | Avg net 2026 (holdout) | Win % | Avg hold (days) | P&L 22–25 / 2026 (Rs k) | Return per rupee-year in positions 22–25 / 2026 |
|---|---|---|---|---|---|---|
| **Current: +7% arms, 2% trail** | 1.60% | 1.40% | 64.5 | 8.1 | 688 / 166 | 49.9% / 39.8% |
| +7%, 5% trail | 1.93% | 1.36% | 64.5 | 9.3 | 805 / 157 | 52.6% / 34.6% |
| +7%, 7% trail | 2.25% | 2.05% | 59.1 | 10.8 | 893 / 225 | 52.4% / 44.4% |
| +7%, trail 1.0× ATR (min 2%) | 2.07% | 1.61% | 62.9 | 9.6 | 843 / 183 | 54.3% / 40.0% |
| **+7%, trail 1.5× ATR (min 2%)** | **2.54%** | **2.15%** | 54.7 | 12.3 | **940 / 229** | **52.2% / 45.0%** |
| +7%, trail 2.0× ATR (min 2%) | 3.17% | 2.60% | 47.3 | 15.4 | 1043 / 250 | 52.0% / 44.9% |
| +5% arms, 3% trail | 1.40% | 1.01% | 68.3 | 6.8 | 656 / 134 | 52.5% / 35.8% |
| +10% arms, 3% trail | 1.96% | 1.72% | 58.3 | 10.6 | 751 / 182 | 46.3% / 37.9% |

"Return per rupee-year in positions" is P&L ÷ (Rs 10k × days held), scaled
to a year. It is the fair comparison when wider trails hold longer and tie up
more capital.

**Recommendation: keep +7% to arm the trail, but make the trail 1.5× the
stock's ATR% on the entry day, never less than 2%.** That is about a 6–7%
trail on a typical smallcap and 4–5% on a Combined name.
- It **beats the current rule in every year 2022–2024 and in the 2026
  holdout**; 2025 is flat for every variant.
- It makes **~37–38% more total P&L** and **better return per rupee
  employed** (52.2% vs 49.9% in selection, 45.0% vs 39.8% in holdout).
- It scales the trail to each stock's own noise, so it isn't one fixed
  number that suits large caps but not microcaps.
- The cost is a win rate of about 55% instead of 64.5%. More small give-backs
  come from wider trails, while the big winners pay for them. Holds also
  lengthen from 8 to 12 days, so about 1.5× more capital is in use at once.
- **Caveat:** this was chosen from about 15 variants, so some selection bias
  is unavoidable. The 2026 holdout agreeing is the main safeguard. Per
  signal, it hurts Smallcap MOM (+1.6% → +0.7% in 2026) and Combined REBOUND
  (which is negative anyway).
- "Ride to day 30 once armed" scores highest (+5.1% avg), but it removes
  **all** protection after +7%, including the −10% floor. It isn't
  recommended; it only shows how much winners keep running.

**Adopted the same day** as the dry run's default (`ARM_PCT = 7`,
`TRAIL_MODE = "atr"`, `TRAIL_ATR_MULT = 1.5`, `TRAIL_PCT = 2.0` as the
floor). At the same time Combined REBOUND was dropped, matching production,
and both benchmarks below were added to the dashboard. This script pins the
old defaults so it still reproduces.

## 2. A fairer benchmark than equal-weight buy-and-hold

The dashboard's buy-and-hold basket is fully invested in every stock all
year, picks up a few stocks that multiplied (E2E +131%, SWITCHTE +125%,
PARAS +124%), and uses a stock list chosen recently, partly from recent
winners. A swing strategy that is partly in cash, holding about 8 days at a
time, can't be judged fairly against that.

Two better yardsticks, both computed for the 2026 book:

- **Matched index.** Each trade's Rs 10k goes into the universe's
  equal-weight index for exactly the same days instead, with the same
  charges. The difference is **alpha per trade**. It answers: did this trade
  beat just being in the market for those same days?
- **Random entry.** The same stocks, the same exit rule and charges, but
  random entry days. The difference is the **signal's edge**. It answers: is
  the signal's timing adding anything, or is it the exit rule plus the stock
  list?

| 2026 book | Trades | Strategy avg | Matched index avg | **Alpha / trade** | Random-entry avg | **Signal edge** |
|---|---|---|---|---|---|---|
| Combined | 201 | +0.65% | +0.49% | **+0.16%** | +0.54% | **+0.11%** |
| Smallcap | 1001 | +1.48% | +0.35% | **+1.13%** | −0.01% | **+1.50%** |
| All | 1202 | +1.35% | +0.37% | **+0.97%** | +0.08% | **+1.27%** |

| By signal, 2026 | n | Alpha / trade | Strategy | Random entry |
|---|---|---|---|---|
| Combined MOM | 17 | +3.30 | +3.32 | +3.57 (no timing edge; small n) |
| Combined REBOUND | 85 | **−1.18** | −1.29 | **+0.84 (worse than random)** |
| Combined REV | 99 | +0.77 | +1.87 | −0.23 |
| Smallcap MOM | 118 | +1.44 | +1.61 | +1.38 |
| Smallcap REBOUND | 442 | +0.31 | +0.77 | −0.02 |
| Smallcap REV | 441 | +1.88 | +2.16 | −0.38 |

What this shows:
- **Smallcap has real skill:** +1.1% alpha and +1.5% signal edge per trade.
- **Combined has essentially none in 2026,** because Combined REBOUND does
  worse than random entries. Combined REV is fine.
- Alpha beats the index on only 52–53% of trades. The edge comes from the
  size of the wins, not from winning more often.

## Reproduce

```
python exits_and_benchmark.py   # ~3 min -> results.txt, exit_variants.csv
```
