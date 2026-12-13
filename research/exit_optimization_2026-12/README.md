# Exit optimisation: raising the average return per trade (2026-12-12)

**Question:** with entries fixed, which exit rules raise the average net
return per trade from about 2%, without just holding longer and leaving the
Rs 10L budget unable to take new trades?

**Answer:** check the stop and the trail **on the day's close** instead of
on intraday lows, and widen the trail to 2× ATR. Inside the real Rs 10L
budget, over 2022-07 → 2026-12:

- avg net per trade goes from **+2.24% to +4.38%**;
- total P&L from **Rs 16.5L to Rs 21.0L (+27%)**;
- return on the budget from **37.8% to 48.1% a year**;
- the worst realized drawdown is *smaller* (−Rs 2.6L vs −Rs 3.1L);
- it is better in 4 of 5 years (2022 is about level).

The stop level stays at −10%. Only *when* it is checked changes.

## Method

- `exit_lab.py` is one flexible simulator with the dry run's full realism:
  - entry at the close;
  - gap-through stop fills at the open;
  - circuit-locked days can't trade;
  - delivery charges;
  - split artifacts quarantined;
  - the budgeted book with MOM-first priority.

  With the dry run's own exit it reproduces the engine **exactly** (4,451
  trades, +2.626% uncapped; 3,686 trades, +2.2435% at 50 slots).
- **Stage 1 (`run_study.py`):** 47 scenarios, every fire taken. Then a
  **walk-forward**: for each year 2023–2026, the scenario picked is the one
  best on *earlier years only*, so the result measures what "choosing the
  exit by research" would really have earned. This was done overall and per
  signal.
- **Stage 2 (`run_stage2.py`):** splits the winner into its parts, measures
  loss depth, and runs the finalists inside the Rs 10L and Rs 5L budgets.

## Findings

**1. The intraday −10% stop and tight intraday trail are the main drag.**
Small and micro caps wick through levels intraday and recover by the close.

| Every fire taken | Avg | Median | Win % | Hold | P&L | P&L per rupee-year |
|---|---|---|---|---|---|---|
| Current (intraday stop + intraday 1.5×ATR trail) | 2.63% | 1.23% | 55.2 | 12.3d | Rs 23.4L | 53.7% |
| Trail on close only (1.5×ATR) | 3.67% | −1.03% | 46.5 | 16.9d | Rs 27.8L | 54.8% |
| Stop on close only | 3.08% | 1.79% | 58.4 | 13.6d | Rs 25.4L | 57.3% |
| **Both on close, 2×ATR trail** | **4.68%** | −0.51% | 48.6 | 20.4d | **Rs 30.5L** | 57.7% |

The trail on the close contributes the larger share; both together are best.
Blind year-by-year selection picked "both on close, 2×ATR" **in every year**,
and it beat the current rule in every year (avg 10.3 vs 5.1, 5.6 vs 3.6,
1.1 vs 0.1, 4.0 vs 2.5).

**2. The cost: stop-outs are deeper.** A close-based −10% stop exits at that
day's close, which can be below −10%.
- Average stop-out is −12.2% instead of −10.7%.
- 5th-percentile trade is −13.4% instead of −10.3%.
- 0.3% of trades lose more than 20%, against 0.16% now.
- The worst case (about −72%, INDOTHAI's circuit-locked collapse) is the
  same either way.

**3. An intraday backstop at −20% costs nothing.** It is a resting broker
order for when the system is down or a stock collapses intraday (P&L Rs 21.06L
vs 21.04L). At −15% it starts to cost.

**4. In the Rs 10L budget (50 slots):**

| | Avg / trade | Trades | P&L | Return on budget / yr | Max DD | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| Current | 2.24% | 3,686 | Rs 16.5L | 37.8% | −3.14L | 1.03 | 6.72 | 4.67 | 0.24 | 3.87 |
| **Both on close 2×ATR + −20% backstop** | **4.38%** | 2,406 | **Rs 21.1L** | **48.1%** | **−2.63L** | 0.98 | 9.30 | 5.41 | 1.36 | 4.00 |

There are fewer trades, because holds lengthen from 12 to 20 days, but each
one is worth about twice as much.

At a Rs 5L budget the gain is smaller and less consistent: +13% P&L, but
2026 is worse (1.17 vs 2.81). Longer holds crowd out more fires when slots
are scarce. At Rs 5L, "intraday stop, trail on close 2×ATR" is the better
pick (Rs 12.9L vs 9.7L).

**5. What did *not* help:**

| Idea | Effect | Detail |
|---|---|---|
| Take-profit targets | Worse | +7/+10/+15/+20% or 2–3×ATR, no trail: avg +1.2% to +2.8%; they cap the winners that pay for everything |
| Partial profit | Worse | Half at +7 or +10, the rest trailing |
| Breakeven stops | Flat to worse | Normal pullbacks knock the trade out before it runs |
| Mean-reversion exits | Much worse | Close back at the 10- or 20-day average: +0.6–0.7% |
| Earlier "stale" exits | Lower avg | Day 5 / 10 / 15. They raise P&L per rupee-day slightly, but not the average |
| Tighter stop (−7%) | Worse | |
| Wider stops | Partly | −20/−25%/none raise the avg to about +4%, but close-based −10% beats them and keeps the −10% level |
| Per-signal exits | Not robust | MOM's blind year-by-year pick changed every year. REV and REBOUND both pick "both on close 2×ATR" anyway, so one rule for all |

## Living with it

- A close-based exit means checking positions near the close (~15:15 IST)
  and selling before 15:30, the same routine as the planned entry scan.
  Using last-traded price at 15:15 instead of the true close will add a
  little noise.
- Keep the −20% backstop as a broker-held GTT order. It is the only exit that
  works without the system running.
- Win rate drops from about 54% to 46%. More trades end slightly red, and
  the winners are much bigger. Median trade is about 0%; the average is
  +4.4%.

## Files

| File | Contents |
|---|---|
| `exit_lab.py` | Simulator and budgeted book |
| `run_study.py` | Validation, the 47-scenario grid, walk-forward selection → `results_stage1.txt`, `scenarios.csv` |
| `run_stage2.py` | Decomposition, loss depth, budgets → `results_stage2.txt`, `budget_50.csv`, `budget_25.csv` |

## Stage 3: exit rebuilt from the user's goals (`run_stage3.py`, `stage3_grid.csv`)

The goals:
1. don't hold losers;
2. don't tie up money in flat trades;
3. let winners run;
4. profit per trade, not volume.

Rather than tuning the old exit, the exit is rebuilt in three phases.

**Fixed in every variant:**
- −10% hard stop checked on the close;
- −20% intraday backstop.

**The 1,008 combinations varied:**

| Phase | Options |
|---|---|
| Loser cut | at day 3/5/7/10 if below −5/−3/0% |
| Flat cut | out if +5% not reached by day 10 or 15, or +7% by day 20 |
| Trail | 2, 2.5 or 3× ATR on closes |
| Time limit for armed winners | 30, 60 or 90 days |
| Profit floor | none, or +5% once +10% is reached |
| Tighten after +25% | yes or no |

All were judged inside the Rs 10L budget.

**What each component does** (averaged over all combinations sharing it):

| Component | Effect |
|---|---|
| **Letting armed winners run past day 30** | The strongest lever: 30d 3.59% → 60d 4.41% → 90d 4.91% avg, with P&L also up |
| **Wider trail** | 3× ATR > 2.5× > 2× for avg per trade |
| Tightening after +25% | Hurts (4.61% → 3.99%). Let winners run |
| Flat cut and early loser cut | Slightly lower avg per trade, but more P&L per rupee-day and fewer days in losers: they recycle capital, as intended |
| Profit floor | Win rate 38% → 51%, but about −1pp avg per trade (it caps some runners) |

**Honest estimate (walk-forward, each year picked using only earlier years):**

| | Mean test-year avg / trade | Total test P&L, 2023–26 |
|---|---|---|
| Current exit | 2.43% | Rs 15.5L |
| Previous recommendation | 4.23% | Rs 20.0L |
| **Picked by avg** | **6.48%** | Rs 19.2L |
| **Picked by P&L per rupee-day** | **6.33%** | **Rs 21.4L** |

Every blind pick used a 3× ATR (or 2× ATR) close-based trail, a 60–90 day
limit for winners, and in most years an early loser cut.

**Recommended:**
- −10% stop on the close, −20% intraday backstop;
- **out on day 5 if below −5%**;
- **out on day 10 if +5% was never reached**;
- arm at +7%, then **trail 3× ATR on closes**;
- **armed winners may run to day 90**;
- no floor, no tightening.

It ranks #11 by avg, #12 by P&L and #26 by P&L per rupee-day out of 1,008
combinations: near the top on all three, not a single-metric outlier.

| Rs 10L budget, 2022-07 → 2026-12 | Current | Recommended | Recommended + floor (+10→+5) |
|---|---|---|---|
| Trades | 3,686 | 1,664 | 2,346 |
| Avg net / trade | 2.24% | **7.57%** | 5.28% |
| Median | +0.83% | −3.87% | +0.53% |
| Win rate | 53.8% | 36.4% | 51.7% |
| Avg winner / avg loser | +11.2% / −8.1% | **+34.4% / −7.8%** | +17.7% / −8.0% |
| Avg hold (days) | 12.3 | 30.7 | 21.4 |
| Total P&L | Rs 16.5L | **Rs 25.2L** | Rs 24.8L |
| P&L per rupee-year in positions | 45.9% | **62.1%** | 62.3% |
| Avg / trade excluding 2023 | 1.66% | **4.08%** | 3.23% |
| Avg / trade by year 22/23/24/25/26 | 1.7 / 4.8 / 2.4 / 0.1 / 2.4 | 1.7 / 23.3 / 7.8 / 2.6 / 4.2 | 2.1 / 14.9 / 6.1 / 0.9 / 3.9 |
| P&L by year, Rs L | 1.0 / 6.7 / 4.7 / 0.2 / 3.9 | 0.7 / 13.3 / 5.8 / 2.2 / 3.4 | 1.1 / 12.1 / 6.2 / 1.1 / 4.3 |

**Caveats:**
- 2023 (the microcap boom) carries a large share of the P&L under every rule.
  Excluding it, the recommended rule still roughly 2.5× the current avg per
  trade.
- 2022 and 2026 P&L are slightly below the current exit's in absolute
  rupees, because fewer trades are taken.
- Positions still open at the data end are excluded from the averages, and
  with 90-day holds there are more of them.

## Stage 4: consistency first (`run_stage4.py`, `stage4_grid.csv`)

The user's requirement: no situation where a few trades carry most of the
profit. The grid (288 combinations) leans to steady profit-taking: fixed
targets (+7/10/12/15%, 2× or 3× ATR), partial profits, profit floors, the
5-point trail, early loser cuts, flat cuts, and 30- or 45-day holds. All use
the −10% stop on the close, a −20% intraday backstop and the Rs 10L budget.

New yardsticks:
- **core avg**: average net % per trade with the best 5% of trades removed;
- **top-5% share**: share of total P&L made by the best 5% of trades;
- median trade, win rate, and % of months with a profit.

**Profit is already concentrated under the current exit:**

| Rs 10L budget, 2022-07 → 2026-12 | Avg | Core avg | Top-5% share | Median | Win % | P&L |
|---|---|---|---|---|---|---|
| Current exit | 2.24% | **−0.01%** | **101%** | +0.83% | 53.8 | Rs 16.5L |
| Stage-3 rec (3× ATR, 90d winners) | 7.57% | 1.07% | 87% | −3.87% | 36.4 | Rs 25.2L |
| Stage-3 rec + floor | 5.28% | −0.13% | 102% | +0.53% | 51.7 | Rs 24.8L |
| **Target +12%, day-5 cut, 45d** | 2.38% | **1.42%** | **44%** | **+11.7%** | **56.5** | **Rs 16.1L** |
| Target +15%, day-5 cut, 45d | 2.67% | 1.55% | 45% | +4.0% | 51.8 | Rs 15.6L |

Under the current exit, the other 95% of trades net out to about zero.

**Component effects:**
- Fixed targets give by far the best core avg (0.6–1.2%) and the lowest
  top-5% share (48–58%).
- Trails, floors and the 5-point trail all leave 80–97% of profit in the top 5%.
- +12% to +15% targets are the sweet spot.
- Loser and flat cuts slightly lower the core avg.

**Walk-forward (each year picked on its typical-trade result, using only
earlier years):**
- Every pick was a fixed +10% to +15% target (or 3× ATR) with a 30–45 day hold.
- Test-year core avg was **1.2–1.6% against 0.1% for the current exit**.
- But test-year total P&L was **Rs 11.6–12.4L against Rs 15.5L**.
- Consistency costs some total profit under blind selection.

**By year** (core avg % / P&L Rs L):

| Year | Current | Target +12%, day-5 cut, 45d |
|---|---|---|
| 2022 | 0.4 / 1.03 | 1.30 / 1.15 |
| 2023 | 2.6 / 6.72 | 4.11 / 6.28 |
| 2024 | 0.3 / 4.67 | 1.51 / 4.14 |
| 2025 | −1.8 / 0.24 | −0.40 / 0.50 |
| 2026 | −0.6 / 3.87 | 0.81 / 4.00 |

**Caveats:**
- 2025 has a negative core under every exit. That's the signals in that
  market, not the exit.
- Months with a profit are about 70% under every rule. Exits barely change
  month-to-month steadiness.

## Stage 5: keep the +12–15% for the typical trade AND let runners run

Three ways tested, all inside the Rs 10L budget with a −10% stop on the close
and a −20% intraday backstop.

**5A. Ratchet, the same rule for every trade (`run_stage5.py`, 162 combinations).**
Nothing is sold at +T%. The first time the high reaches +T%, the stop jumps
to +L% and a wide ATR trail on closes takes over. Winners may run N days.

| Rs 10L budget, 2022-07 → 2026-12 | Avg | Core | Median | Win % | Top-5% share | Trades > +20% | P&L |
|---|---|---|---|---|---|---|---|
| Current exit | 2.24% | −0.01% | +0.8% | 53.8 | 101% | 8.2% | Rs 16.5L |
| Fixed +12% target, d5 cut | 2.38% | 1.42% | +11.7% | 56.5 | 44% | 0.2% | Rs 16.1L |
| **Ratchet +15% → lock +9%, 3× ATR, 60d** | **6.03%** | **1.56%** | +3.7% | 54.7 | 75% | 14.9% | **Rs 21.8L** |

Core = avg net % per trade excluding the best 5% of trades.

Walk-forward (each year picked on earlier years only), 2023–26:

| | Avg / trade | Core | P&L |
|---|---|---|---|
| Ratchet picks | ≈6.0–6.2% | ≈1.0–1.2% | ≈Rs 21L |
| Current exit | 2.4% | 0.1% | Rs 15.5L |
| Fixed +12% target | 2.5% | 1.5% | Rs 14.9L |

Weakness: in weak years the ratchet's typical trade is negative.

| Core avg by year | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| Ratchet | −2.0 | 9.8 | 1.3 | −1.6 | 0.8 |
| Fixed +12% target | 1.3 | 4.1 | 1.5 | −0.4 | 0.8 |

**5B. Decide per trade at +T% (`run_stage5b.py`).** On the first +12% or +15%
day, bank or run, judged by facts known at that close: speed, close location,
volume, ATR, distance above MA20, signal, universe and market trend.
- Close location, how far the close is above the target, the day's return
  and distance above MA20 separate future runners from faders in every year.
- But running beats banking **on average** in every group and every year, so
  walk-forward always chose "always run".
- For weak hit days, running's median is +7.9% against +13.2% for banking.

**5C. Bank weak hit days, run strong ones (`run_stage5c.py`).** Inside the
budget this raised the median but lowered avg, core and P&L against always
running. Banked capital is recycled into weaker marginal trades. Not adopted.

**5D. Lock as a resting broker stop order instead of on the close
(`run_stage5d.py`; `lock_intraday` in `exit_lab.py`).** It raises the median,
but intraday wicks stop out future runners, so avg, core and P&L fall
(mean avg 5.19% → 4.31%). Not adopted.

**Conclusions:**
- The ratchet is the best way found to keep the typical trade profitable
  without the big winners (pooled core 1.56%, equal to the fixed target)
  while keeping runners (avg 6%, P&L +32% against the current exit).
- No rule that lets runners run gets the top-5% share much below 75%.
- In weak years (2022, 2025) the typical trade is negative under every
  runner-friendly exit. The fixed target is steadier there.
- The losing side (avg loser about −11% with close-based stops) is what makes
  weak years fragile. That's a loss-side and entry problem, not an upside-exit
  problem.

## Stage 6: cutting the losers (`run_stage6a.py`, `run_stage6b.py`, `stage6b_grid.csv`)

Base exit is the live ratchet. Every fire since 2022-07 (18,419, no budget)
was studied, then 252 combinations were run inside the Rs 10L budget.

**6A. Can entry facts predict a stop-out?** Mostly no.
- Stop-outs are 39–47% across quintiles of volatility, 5/20/60-day returns,
  distance from the 20/50/200-day averages and the 52-week high, the fire-day
  candle, volume and market trend.
- Where a fact separates them, the direction flips between years.
- Blind year-by-year skip rules did not improve avg or stop-out rate.

**The exception:** stocks with **2 or more lower-circuit days in the last 20**
(about 300 fires).

| Year | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| Avg net % | −1.9 | −2.1 | −3.1 | −3.1 | −3.7 |
| Stopped | 54% | 56% | 52% | 69% | 64% |

Negative every year.

**Early path:** trades below −7% on day 3 end at the stop 86% of the time.
But trades at −5% to −7% still average about −2% if held, so cutting
them at −6% saves stop-outs without saving money.

**6B. Inside the budget:**

| Rs 10L, 2022-07 → 2026-12 | Stop-outs | All losing trades | Avg loser | Avg | Core | P&L |
|---|---|---|---|---|---|---|
| Live ratchet | 40.6% | 45.3% | −11.2% | 6.03% | 1.56% | Rs 21.8L |
| **+ skip ≥2 lower-circuit days in 20** | 39.8% | 44.5% | −11.3% | **6.33%** | **1.61%** | **Rs 22.9L** |
| + day-7 cut below −5% | **32.1%** | 46.7% | −10.4% | 5.85% | 1.21% | Rs 22.7L |
| + both | 31.8% | 47.2% | −10.2% | 5.78% | 1.27% | Rs 22.3L |
| Max 20 days if never +15% | 28.8% | 46.7% | −9.1% | 4.31% | 0.09% | Rs 20.3L |
| Day-10 flat cut | 28.8% | 49.2% | −9.0% | 5.40% | 0.71% | Rs 23.4L |

**Findings:**
- Early, flat and time cuts **turn −10% stop-outs into smaller losses**, but
  the share of losing trades stays at about 45–50%, and avg and core fall.
- Walk-forward picks cut stop-outs from 40% to 28–36%, but test-year P&L and
  core were below the plain ratchet's.
- Only the lower-circuit skip improves avg, core and P&L together, and its
  losing group is negative in every year.
- A cooldown after a losing exit helped avg at 60 days but cost P&L.
- The losing rate (~45%) is set by the signals. The exit can only make
  losses smaller, not fewer.

## Stage 7: per-stock kill switch after n losses in a row (`run_stage7.py`, `stage7_grid.csv`)

After n losing trades in a row a stock is switched off, from that loser's
exit date. Ways back on:
- never;
- after 90, 180 or 365 calendar days;
- "paper winner": while off, its fires are paper-traded, and it is back on
  after a paper trade would have won.

Setup: live ratchet exit, Rs 10L budget, n = 2–5.

**A stock's past losses say little about its next trade:**

| Losses in a row just before | 0 | 1 | 2 | 3 | 4 | 5+ |
|---|---|---|---|---|---|---|
| Next trade avg net % | 6.8 | 5.0 | 4.2 | 4.7 | 11.7 | 2.3 |
| Next trade win % | 56 | 53 | 54 | 51 | 58 | 54 |

After a losing streak the next trade is somewhat weaker, but still clearly
profitable on average, so switching the stock off mostly gives up profitable
trades.

| Rs 10L, 2022-07 → 2026-12 | Losing % | Avg | Core | P&L | Switch-offs |
|---|---|---|---|---|---|
| No kill switch | 45.3 | 6.03 | 1.56 | Rs 21.8L | 0 |
| 2 in a row → off forever | 43.1 | 6.83 | 2.10 | **Rs 12.5L** | 114 stocks |
| 2 in a row → paper winner | 44.7 | 6.21 | 1.59 | Rs 22.1L | 224 |
| 3 in a row → off 90 days | 45.1 | 6.41 | 1.70 | Rs 22.7L | 91 |
| 3 in a row → off 180 days | 46.0 | 5.93 | 1.29 | Rs 21.1L | 92 |
| 3 in a row → paper winner | 45.2 | 6.22 | 1.62 | Rs 22.1L | 93 |
| 4 in a row → off 90 days | 45.2 | 6.03 | 1.50 | Rs 21.7L | 41 |
| 5 in a row → off 90 days | 45.2 | 6.11 | 1.66 | Rs 22.3L | 13 |

**Findings:**
- No setting reduces the losing rate in a meaningful way (43–47% everywhere).
- "Off forever" settings shrink the universe and cost a lot of P&L.
- "3 in a row → off 90 days" is level or better in P&L every year, but its
  neighbours (180 or 365 days, 2 or 4 losses) are not, so it looks like noise.
- Walk-forward pick, 2023–26: avg 6.9–7.1% against 7.0%, core 2.5% against
  2.6%, P&L Rs 18.2–21.3L against Rs 21.1L. No reliable gain.

**Not adopted.**

## Stage 8: add to winners, outside the budget (`run_stage8.py`, `stage8_grid.csv`)

The live system runs unchanged: 1,810 trades, Rs 21.8L. When an open
position closes at or above +X%, a second Rs 20k is bought at that close,
once per position, from separate capital outside the Rs 10L budget.

The add-on exits either with the position, or the same but with its own −10%
stop on its buy price (checked on the close). Results are for the add-on legs
alone.

| Add-on rule, 2022-07 → 2026-12 | Add-ons | Avg | Core | Median | Win % | P&L | Peak / avg extra capital | Return on extra capital |
|---|---|---|---|---|---|---|---|---|
| +5%, exit with position | 1,257 | 5.61% | 1.23% | −0.4% | 48 | Rs 14.1L | 9.8L / 6.0L | 54%/yr |
| +10%, exit with position | 995 | 5.77% | 1.37% | −3.4% | 33 | Rs 11.5L | 9.4L / 4.0L | 65%/yr |
| +15%, own −10% stop | 682 | 7.37% | 2.92% | −5.9% | 42 | Rs 10.1L | 8.8L / 3.0L | 78%/yr |
| **+20%, own −10% stop** | **505** | **8.52%** | **4.06%** | −1.1% | 49 | **Rs 8.6L** | 8.2L / 2.4L | 82%/yr |
| +25%, own −10% stop | 414 | 8.44% | 4.06% | +0.9% | 52 | Rs 7.0L | 7.0L / 1.8L | 86%/yr |
| "Within 10 days" versions | | | | | | Smaller P&L, weaker core, 2025 negative | | |

Core = avg excluding the best 5% of add-ons.

**Add at +20% with its own −10% stop, by year:**

| | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| Avg % | 7.2 | 15.2 | 5.9 | 5.0 | 7.2 |
| Core % | 2.8 | 9.7 | 0.9 | 1.9 | 3.7 |
| P&L, Rs L | 0.39 | 4.05 | 1.62 | 1.00 | 1.55 |

Positive avg and core in every year. Its neighbours (+15% and +25%) are also
positive in most years, so +20% isn't a one-off.

Walk-forward picking by add-on P&L chose +5% or +7% (the most volume):
Rs 11.1L of add-on P&L over 2023–26.

**Caveats:**
- Add-ons double the exposure to the same stock at its most extended point.
- Peak extra capital reaches about Rs 8L in strong rallies (average about
  Rs 2.4L), because many positions are above +20% at once.
- The add-on's median trade is about 0%, so it depends on continued runs.

### Stage 8B: add-on ladder, +Rs 20k at every +5% above the first entry (`run_stage8b.py`, `stage8b_grid.csv`)

Each level (+5%, +10%, +15%, …) is bought once, at the first close at or
above it, from capital outside the budget. Results are for the add-on legs
alone (Rs L = lakh).

| Ladder | Add-ons | Max in one stock | Avg | Core | Win % | P&L | Peak / avg extra capital | Return on extra capital |
|---|---|---|---|---|---|---|---|---|
| Max 2 (+5, +10) | 2,252 | 2 | 5.7% | 1.3% | 41 | Rs 25.6L | 19L / 10L | 58%/yr |
| Max 4 (to +20%) | 3,439 | 4 | 6.4% | 2.0% | 43 | Rs 44.0L | 36L / 15L | 65%/yr |
| Max 6 (to +30%) | 4,203 | 6 | 6.7% | 2.3% | 45 | Rs 56.5L | 48L / 19L | 68%/yr |
| Max 8 (to +40%) | 4,739 | 8 | 6.9% | 2.5% | 46 | Rs 65.1L | 57L / 21L | 70%/yr |
| Unlimited | 6,174 | **80** | 7.3% | 2.8% | 48 | Rs 89.6L | **71L / 26L** | 79%/yr |

(These rows exit with the position. Own −10% stops are slightly worse
everywhere.)

**By level** (unlimited, own stop):

| Level | +5% | +10% | +15% | +20% | +25% | +30% to +50% |
|---|---|---|---|---|---|---|
| Avg % | 4.6 | 5.4 | 7.4 | 8.5 | 8.4 | 7.0–7.4 |

Every level is profitable on average. Higher levels are better per add-on and
more consistent; +5% and +10% have a negative core in 2022 and 2025.

**Caveat:** this is leverage on winners. Extra capital is several times the Rs
10L main budget (peak Rs 19L at max 2, Rs 71L uncapped), and it concentrates
up to Rs 1.6L per stock at max 8 (Rs 16L uncapped). It works because positions
that have risen tend to keep rising under this exit.

### Stages 8C/8D: the ladder with a fixed add-on pot, and higher starting points (`run_stage8c.py`, `run_stage8d.py`)

With a fixed pot (add-ons skipped while it's full), the early +5%/+10% rungs
fill the pot first and crowd out the better, higher rungs.

| Ladder, exit with position | Pot | Add-ons | Avg | Core | Win % | P&L | Avg capital used | Return on it | Core by year 22/23/24/25/26 |
|---|---|---|---|---|---|---|---|---|---|
| Every +5% from +5%, uncapped | Rs 10L | 2,028 | 5.7% | 1.7% | 45 | Rs 23.0L | 8.8L | 60%/yr | −0.8 / 7.5 / 2.8 / −1.0 / −0.3 |
| Every +5% from +15%, uncapped | Rs 10L | 1,808 | 7.0% | 3.1% | 50 | Rs 25.3L | 7.4L | 78%/yr | 4.1 / 7.7 / 2.5 / 1.5 / 0.7 |
| **Every +5% from +20%, uncapped** | Rs 10L | 1,682 | 6.8% | 3.1% | 53 | Rs 23.0L | 6.7L | 78%/yr | **5.3 / 7.0 / 2.1 / 2.2 / 0.6** |
| Every +5% from +20%, max 4 | Rs 10L | 1,181 | 7.6% | 3.5% | 52 | Rs 17.9L | 5.5L | 74%/yr | 2.4 / 7.8 / 0.2 / 3.3 / 2.5 |
| Every +5% from +20%, max 4 | Rs 5L | 742 | 7.6% | 3.8% | 53 | Rs 11.2L | 3.6L | 72%/yr | 4.5 / 5.0 / 1.8 / 5.3 / 3.4 |

**Findings:**
- Starting the ladder at +20% (or +15%) keeps the same total P&L inside a
  Rs 10L pot as the from-+5% ladder, with better avg and core and a positive
  core in every year.
- These starting points were chosen after seeing the per-level results, so
  they're in-sample; the per-level pattern (higher rungs better) holds in
  most years.

## Stage 9: don't sell a still-rising winner at day 60 (`run_stage9.py`)

At an armed trade's 60-day limit, if it's "still rising", switch to a trail
10% below the highest close (on the close; +9% lock kept; no time limit).
Judged on the whole system: main book (Rs 10L) plus the add-on ladder (from
+20%, Rs 15L pot).

| Day-60 rule | Main avg | Main core | Main P&L | Held past 60d (avg) | Add-on avg | Add-on core | Add-on P&L | **System P&L** |
|---|---|---|---|---|---|---|---|---|
| Sell at day 60 (live) | 6.03% | 1.56% | Rs 21.8L | — | 7.09% | 3.17% | Rs 31.2L | **Rs 53.0L** |
| Continue always | 6.84% | 1.12% | Rs 23.0L | 199 (+64%) | 10.28% | 3.77% | Rs 38.0L | Rs 61.0L |
| If close > 20-day avg | 6.68% | 1.04% | Rs 22.8L | 139 (+74%) | 10.53% | 4.26% | Rs 39.5L | Rs 62.4L |
| If close > 10 days ago | 6.49% | 1.02% | Rs 22.4L | 131 (+73%) | 9.80% | 3.84% | Rs 36.2L | Rs 58.6L |
| **If within 5% of peak** | 6.61% | 1.06% | Rs 22.8L | 121 (+75%) | **11.32%** | **4.37%** | **Rs 42.7L** | **Rs 65.5L** |

**System P&L by year** (Rs L):

| Year | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| Live | 3.6 | 25.0 | 11.6 | 6.0 | 6.9 |
| Within 5% of peak | 3.0 | 35.0 | 15.7 | 7.3 | 4.5 |

**Findings:**
- Every version raises system P&L (+11–24%) and add-on quality.
- The main book's core falls from 1.56% to about 1.05%: more of its profit
  comes from the long runners, and long holds block budget slots.
- 2022 and 2026 are lower. 2026 is understated because extended trades still
  open at the data end aren't counted.

## Stage 10: stop-loss sensitivity of the live system (`run_stage10.py`, uses the dry-run engine)

Main book plus add-on book, P&L including open positions at the latest close.

| Change (one at a time) | Window | Stopped | Main avg | Main core | Main win % | Main P&L | Add-on avg | Add-on P&L | System P&L |
|---|---|---|---|---|---|---|---|---|---|
| **Live** (10% trail after day 60, −10% stop) | 2022-07 → | 40.9% | 6.89% | 1.14% | 54.0 | Rs 23.9L | 10.5% | Rs 39.7L | **Rs 63.6L** |
| | 2026 | 45.5% | 4.44% | −0.32% | 49.7 | Rs 3.8L | 4.1% | Rs 3.6L | **Rs 7.4L** |
| Trail 5% after day 60 | 2022-07 → | 40.9% | 6.49% | 1.16% | 53.5 | Rs 23.8L | 9.2% | Rs 40.0L | Rs 63.8L |
| | 2026 | 48.5% | 3.86% | −0.74% | 46.4 | Rs 3.5L | 5.6% | Rs 4.6L | Rs 8.0L |
| Trail 20% after day 60 | 2022-07 → | 41.1% | 8.33% | 0.81% | 53.9 | Rs 26.0L | 9.4% | Rs 26.5L | Rs 52.5L |
| | 2026 | 46.3% | 2.92% | −1.08% | 49.5 | Rs 4.1L | 1.9% | Rs 7.2L* | Rs 11.4L* |
| Hard stop −5% | 2022-07 → | 59.1% | 4.52% | −0.56% | 39.4 | Rs 23.2L | 12.5% | Rs 44.2L | Rs 67.3L |
| | 2026 | 64.8% | 2.35% | −1.78% | 33.7 | Rs 3.4L | 6.0% | Rs 4.8L | Rs 8.1L |
| Hard stop −20% | 2022-07 → | 19.0% | 8.03% | 2.20% | 62.7 | Rs 22.2L | 12.3% | Rs 44.2L | Rs 66.3L |
| | 2026 | 23.6% | 3.92% | −0.51% | 57.2 | Rs 2.5L | 3.7% | Rs 3.1L | Rs 5.7L |

\* Mostly unrealized gains on positions still open; realized 2026 P&L under
the 20% trail is the lowest of all (Rs 2.6L against Rs 5.7L live).

**Realized system P&L by entry year** (Rs L):

| Change | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| Live | 1.5 | 33.5 | 14.5 | 6.9 | 5.7 |
| Trail 5% | 1.5 | 30.9 | 17.6 | 5.0 | 7.4 |
| Trail 20% | 1.2 | 26.6 | 10.6 | 3.5 | 2.6 |
| Stop −5% | 2.3 | 34.3 | 16.9 | 7.6 | 4.9 |
| Stop −20% | 0.9 | 32.1 | 14.2 | 14.0 | 4.4 |

## Stage 11: hard stop −10% vs −20% / −25% (`run_stage11.py`, live engine)

The backstop moves 10 points below the stop (−30% / −35%).

**Same trades replayed.** 688 live trades ended at the −10% stop or backstop
(avg −12.25%, −Rs 16.9L).

| Stop | Became profitable | Lost more than before | Avg result | Net on these trades | Avg days held |
|---|---|---|---|---|---|
| −20% | 169 (24.6%), avg +17.1% | 347 (avg −20.0%) | −7.7% | +Rs 6.3L | 16 → 38 |
| −25% | 182 (26.5%), avg +16.8% | 307 (avg −20.8%) | −6.9% | +Rs 7.4L | 16 → 42 |

**Whole system** (budget, add-ons; P&L including open positions):

| Stop | Window | Trades | Win % | Stopped | Main avg | Main core | Avg loss | Main P&L | Add-on P&L | System P&L |
|---|---|---|---|---|---|---|---|---|---|---|
| −10% (live) | 2022-07 → | 1,682 | 54.0 | 40.9% | 6.89% | 1.14% | −11.4% | Rs 23.9L | Rs 39.7L | **Rs 63.6L** |
| −20% | 2022-07 → | 1,297 | 62.9 | 15.2% | 8.89% | 2.71% | −13.9% | Rs 23.2L | Rs 38.6L | Rs 61.7L |
| −25% | 2022-07 → | 1,248 | 63.0 | 7.9% | 8.38% | 2.68% | −13.5% | Rs 20.9L | Rs 42.4L | Rs 63.3L |
| −10% (live) | 2026 | 356 | 49.7 | 45.5% | 4.44% | −0.32% | −11.1% | Rs 3.8L | Rs 3.6L | **Rs 7.4L** |
| −20% | 2026 | 249 | 57.8 | 17.3% | 7.46% | 0.81% | −13.6% | Rs 3.9L | Rs 1.1L | Rs 5.0L |
| −25% | 2026 | 250 | 58.4 | 9.6% | 6.96% | 0.04% | −14.7% | Rs 3.5L | Rs 1.7L | Rs 5.2L |

**Findings:**
- A wider stop rescues about a quarter of stopped trades, and on those trades
  alone it's +Rs 6–7L.
- But losers are held 2.5× longer and block budget slots, so about 25% fewer
  trades are taken. System P&L is flat to slightly lower.
- Per-trade quality improves clearly: win rate 54% → 63%, core 1.1% → 2.7%.

## Stage 12: confirmation entries, and why stop-outs can't be screened out (`run_stage12.py`)

Same live exit; the entry moves to the day a condition is met (else skipped).
Results inside the budget, with add-ons:

| Entry | Trades | Stopped | Losing % | Avg | Core | System P&L |
|---|---|---|---|---|---|---|
| Fire-day close (live) | 1,681 | **41.1%** | 45.8 | 6.84% | 1.12% | **Rs 61.0L** |
| Next day closes up | 1,662 | 43.5% | 48.9 | 6.21% | 0.60% | Rs 60.5L |
| Next day closes above fire-day high | 1,378 | 43.9% | 48.3 | 6.23% | 1.02% | Rs 49.2L |
| Close above fire-day high within 3 days | 1,544 | 45.2% | 49.6 | 6.21% | 0.66% | Rs 58.9L |
| Close 3% below fire close within 3 days | 1,415 | 41.6% | 45.8 | 6.82% | 0.93% | Rs 55.7L |

Confirmation makes stop-outs slightly MORE common: buying higher puts the
−10% stop closer to the next normal pullback.

**Why:** with the same stocks and the same exit, random entry days (every 5th
bar, 20,918 entries) are stopped out **42.6%** of the time, exactly the rate
for the signal entries (42.6%). It's about 40–47% in every volatility band.

| | Stopped | Avg net |
|---|---|---|
| Signal entries | 42.6% | **+7.25%** |
| Random entries | 42.6% | +5.32% |

The stop-out rate is a property of these stocks' volatility (median ATR about
5.6% a day for signal entries) against a −10% stop, not of the signals. The
signals' edge is in how far the winners run, not in avoiding stop-outs.

**The only levers that change the stop-out rate:**
- stop distance (−20% → 15% stopped, Stage 11);
- converting stop-outs into earlier, smaller cuts (day-7 cut, Stage 6);
- trading less volatile stocks.

## Stage 13: day-2/3 review: sell at that close if it isn't worth keeping (`run_stage13.py`)

**Per trade (no budget):** for trades still open at day 2 or 3, holding beats
selling on average in every quintile of every fact (gain so far, best/worst
since entry, vs market, candle, volume, vs MA20, ATR), by +4 to +10 points.
Walk-forward per-trade review rules lose (2023–26: 7.0% against 7.6% at
day 2). But the facts strongly predict stop-outs: the bottom quintile of
"gain so far" at day 3 is later stopped 67% of the time, the top quintile 13%.

**Whole system (budget always full, plus add-ons):** selling weak trades early
frees slots for new fires, so the system gains even though each sold trade,
held, would have done slightly better.

| Review rule | Trades | Sold at review (avg) | Stopped | Losing % | Main avg | Main core | System P&L |
|---|---|---|---|---|---|---|---|
| Live (no review) | 1,681 | — | **41.1%** | 45.8 | 6.84% | 1.12% | **Rs 61.0L** |
| **Day 2: sell if down ≥5%** | 1,776 | 145 (−7.8%) | **34.8%** | 47.5 | 6.45% | 0.79% | **Rs 67.8L** |
| Day 3: sell if down ≥5% | 1,807 | 168 (−7.1%) | 34.1% | 47.5 | 6.42% | 0.99% | Rs 64.9L |
| Day 3: sell if down ≥3% | 1,972 | 369 (−5.6%) | 29.1% | 52.0 | 5.56% | 0.22% | Rs 61.4L |
| **Day 3: sell if it dipped ≥5% at any point** | 2,203 | 586 (−2.8%) | **27.4%** | 51.6 | 5.60% | 0.07% | **Rs 67.6L** |
| Day 2: sell if fire-day drop ≥4.9% | 1,735 | 73 (−7.4%) | 37.8% | 46.9 | 6.55% | 0.92% | Rs 63.0L |

**System P&L by year** (Rs L):

| Rule | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| Live | 1.8 | 34.0 | 14.2 | 7.0 | 4.0 |
| Day 2, down ≥5% | 1.8 | 35.3 | 18.4 | 7.8 | 4.5 |
| Day 3, dipped ≥5% | 2.5 | 34.3 | 17.2 | 8.8 | 4.9 |

Both are at least as good as live in every year.

**Caveats:**
- The gain depends on the budget being full; it comes from recycling capital.
- Per-trade quality (core) falls and there are more small losses.
- Day-3 "dipped ≥5%" thresholds come from full-sample quantiles; the day-2 −5%
  rule is a plain round number.

## Stages 14–23: summary

Short write-ups; each stage's full tables are in `results_stageNN.txt`
(script `run_stageNN.py`). Baseline everywhere is the live system: ratchet
exit, Rs 20k a trade, Rs 10L book, add-ons from +20% with a Rs 15L pot,
Jul 2022 → now: **avg +7.50%/trade, core +1.53%, system Rs 63.7L** (2026 alone
Rs 8.9L).

| Stage | Test | Result |
|---|---|---|
| 14 | Stop at the second-to-last add-on's buy price (A: whole position, B: add-ons only) | Every variant loses: system Rs 24–46L. It cuts the multibaggers that make the add-on book |
| 15 | Ladder stops between −10% and the +15% lock | Avg and core fall in every variant (avg 4.9–6.9%). The one system gain (+3 → −5, +7 → 0, +10 → +4 on the high: Rs 70.3L) has core +0.12% |
| 16 | Separate rules for trades that drop in days 1–3 | Droppers are worse (53–75% stopped), but every rule lowers avg and core. System gains come only from add-ons |
| 17 | Facts at the buy that predict stop-outs; walk-forward entry filters | Spreads exist (market breadth, fires that day, market return), but walk-forward filters don't hold up year to year |
| 18 | Stake by market regime (HIGH = washed out, LOW = lone signal) | HIGH 1.5x / LOW 0.5x: Rs 72.6L vs 61.4L (2023 →), gains every year except 2026 main book. Per-trade avg falls |
| 19 | Rs 10k trades, and/or add-ons from +10% | Rs 10k is worse on every measure. Add-ons from +10%: Rs 67.5L vs 63.7L, add-on core falls 3.85% → 2.95% |
| 20 | Tight stop −3/−5/−7% | −3%: stopped 73%, avg falls. Not adopted (the −10% stop stays) |
| 21 | Hold back budget for washed-out days | Reserving part of the Rs 10L doesn't help. An extra Rs 5L pot only for washed-out days: Rs 71.8L vs 61.4L on more capital |
| 22 | Buy at the NEXT day's open (signal at the close) | Avg 7.50% → 6.42%, core 1.53% → 0.72%. The open is on average 0.46% above the fire close. **Stay with the close** |
| 23 | Signals decided AT the open (9:15 view: the day's open stands in for its close, high and low), bought at that open | Avg 7.08%, core 1.08%. 2026 avg 1.6% vs 4.8%, system Rs 2.3L vs 8.9L. **Stay with the close** |

**Stage 22/23 detail.** Only Combined MOM's gap filter uses the open; every
other REV/MOM input is a close, so no live signal is known at 9:15. Stage 23
re-evaluates the live rules on a 9:15 snapshot of each day (`morning_fires.py`,
validated: with the real bar it reproduces the dry run's fires exactly). Only
about half the REV fires are the same day both ways; MOM fires half as often.
Stage 23's higher total (Rs 71.1L) is entirely the add-on book (Rs 48.6L vs
38.6L), and that is luck of entry date on three multibaggers: outside the top
10 parent trades the add-on books are equal (Rs 9.3L vs 9.1L). CUPID 2023 was
bought at Rs 2.64 (open book) vs Rs 4.24 (close book), so many more +5% add-on
levels were crossed. Decision (13 Dec 2026): keep signal and buy at the close
(the 15:15 scan).

**Lesson for future tests:** the add-on book is concentrated (top 5 parent
trades = 60–70% of add-on P&L), so a system gain that comes from add-ons
needs a per-parent check before it is believed.

## Stages 24–27 (13 Dec 2026): reducing stop-outs

The user's goal is fewer trades that go green, then fall to the −10% stop.
**Part A of stage 25:** 70% of live stop-outs closed above the buy first, but
most were only 0–5% up (40% of all stop-outs). Only 7% closed at +10–15%.

| Stage | Test | Result (Jul 2022 →, live = avg 7.50%, core 1.53%, main Rs 25.2L, system Rs 63.7L) |
|---|---|---|
| 24 | Early 2% trail from +3% (live rules from +15%), re-buy within 5 days on a close above the sale price | Stop-outs 40% → 24%, but avg 3.59%, core −0.18%. It cuts the big winners (63 of 186 live +30% winners sold early; re-buys at higher prices get shaken out again: TITAGARH Sep-23 +31% → −8%). System gain is add-on luck (STLTECH Rs 9.9L). Two bugs fixed: watch started at the buy, and repeat MOM fires erased the watch |
| 25 | Arm the lock/trail at +10% or +12% instead of +15% | +10% → +9% lock: 51% of trades end at the lock, avg 4.46%, 2026 main Rs 2.0L vs 4.0L. +12% → +9% is the closest (2026 better, full period worse). Not adopted |
| 26 | Wider stop on the current system (backstop 10 points below) | −15%: stopped 25%, avg 8.33%, core 2.08%, main Rs 24.0L, system Rs 68.2L, losers held 30 vs 19 days. −20%/−25%: more time exits at −4% to −6% |
| 27 | Time cut: sell at day Y if +X% not made (NEVER = best close, NOW = day-Y close), on −10% and −15% stops | On −10% every cut lowers avg/core. **−15% stop + sell at day 10 if never closed above the buy:** stopped 19.4%, avg 8.06%, core 2.19%, main Rs 24.8L; core beats live in 4 of 5 years (2025 slightly lower); day-15 version beats live in all 5. Picked from a 60-rule grid: in-sample |

**Open question (to resume):** walk-forward check of the −15% stop + day-10/15
"never closed above the buy" cut (pick using earlier years only, test on the
next year). If it holds up, consider it for the dry run (the user decided on
12 Dec to keep −10%; this is new evidence, the user's call).
