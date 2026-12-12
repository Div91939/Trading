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
