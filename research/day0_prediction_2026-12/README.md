# Day-0 trajectory prediction: can older data make the signal stricter? (2026-12-12)

**Question:** The earlier study (ORIENTATION.md §2b) found the entry-day
snapshot can't predict which path a trade takes (AUC ≈ 0.53). This study adds
much richer day-0 information: the stock's longer history, its own past
trades, the most similar past trades on any stock, the trades already open,
and market context. The goal is a stricter, higher-quality signal.

**Answer: no.** The richer data doesn't predict the path either. A
model-based filter lowers total P&L and isn't consistent across years. Only
one thing holds up: **market stress on the fire day**. It is useful only as a
mild sizing tilt, much weaker than the day-3 sizing lever (§2c).

## Setup

- **Trades:** every trade the current production rules would have taken
  (`dryrun_update.py` loops, `START_DATE` moved back to cover all history),
  REV / MOM / REBOUND, both universes. There are 5,517 trades from
  2022-07-25 to 2026-12-08, with Combined MOM using the restored ATR and gap
  filters. Exit is the user's rule: +7% arms a 2% trail, -10% hard stop,
  30-day timeout. Rs 20k per trade, one open position per stock.
- **Path shapes:** rule-based rebuild of the 6 clustered archetypes. These
  are approximations of the original clusters, and the group sizes look
  similar:

  | Shape | n | Avg % | Rule |
  |---|---|---|---|
  | Fast Straight Climb | 2011 | +7.8 | trail exit, ret < 15%, max drawdown before arming > -4% |
  | Dip-then-Climb | 1175 | +7.9 | trail exit, ret < 15%, max drawdown before arming ≤ -4% |
  | Explosive Runner | 381 | +24.0 | trail exit, ret ≥ 15% |
  | Fast Crash to Stop | 720 | -10.0 | hard stop within 5 days |
  | Slow Bleed to Stop | 1075 | -10.0 | hard stop after day 5 |
  | Choppy/Long Grind | 155 | -1.3 | 30-day timeout |

- **Day-0 feature groups:** everything is known at the entry-day close.
  "Own memory" and "similar past trades" use only trades already **closed**
  before the entry.

  | Group | Contents |
  |---|---|
  | A. Snapshot | 1–20-day returns, gap, close position in the day's range, ATR, volume ratio, distance from 20/50-day averages |
  | B. Lead-up | 60/120/250-day returns, position in the 52-week range, 20d/120d volatility and their ratio, 60-day drawdown, trend smoothness, big down days, moving averages stacked |
  | C. Market | equal-weight universe index 5/20-day return, 60-day drawdown, 20-day volatility, % of stocks above their 50-day average |
  | D. Own memory | the stock's past trades: count, win rate, average return, last result, crash rate, same-signal stats, days since the last one closed |
  | E. Open-trade cohort | same-universe trades entered in the last 21 days, marked to today's close; number of fires today |
  | F. Similar past trades | 40 nearest closed trades with the same signal by lead-up shape (10 variables, scaled on past trades only): win rate, average return, crash rate, runner rate |

- **Validation:** walk-forward by year. Each test year (2023–2026, 5,101
  trades) uses a model trained only on trades that **closed** before Jan 1 of
  that year, retrained every year. Filter cut-offs come from training data
  only, never from the test year.

## Results

How well each group predicts a winner (0.50 = coin flip); full output in
`results_2_walkforward.txt`:

| Features | Overall | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| A. Snapshot | 0.545 | 0.49 | 0.58 | 0.54 | 0.56 |
| B. Lead-up only | 0.507 | 0.49 | 0.52 | 0.49 | 0.52 |
| C. Market only | 0.496 | 0.47 | 0.57 | 0.53 | 0.46 |
| D. Own memory only | 0.513 | 0.47 | 0.55 | 0.52 | 0.54 |
| E. Open-trade cohort only | 0.558 | 0.61 | 0.60 | 0.53 | 0.55 |
| F. Similar past trades only | 0.514 | 0.53 | 0.53 | 0.50 | 0.50 |
| All groups | 0.543 | 0.48 | 0.61 | 0.56 | 0.53 |

- A logistic regression check gave the same ranking; its best overall score
  was 0.551.
- Predicting the bad shapes directly also fails: hard stop 0.539, Fast Crash
  0.538.
- Predicting the 6 path shapes: 31.8% accuracy, **below** the 36.0% from
  always guessing the most common shape.
- As a stricter filter (skip the bottom third by score): total P&L falls from
  14,499 to 10,429 (sum of trade returns, % points), and the average trade
  goes from +2.84% to +2.73%. In 2023 and 2026 the skipped trades did
  **better** than the kept ones.

**Why it fails:** every signal fires in an extreme state by design. Stocks
that look alike at entry still split about 65/35 afterwards, whatever their
own history or their closest matches did.

### The one thing that holds up: market stress on the fire day

Three features kept the same direction in **every** training year (full
output in `results_3_market_stress.txt`):

- many fires across the universe that day (+)
- the open-trade cohort underwater (−)
- a deep 60-day drawdown in the market index (−)

These are correlated with each other: the number of fires has a correlation
of −0.58 with the 5-day market return. This is market-wide mean reversion.
When everything is washed out, the signals that fire bounce together.

A simple 3-feature score, split into thirds with cut-offs from prior years
(average return per trade, %):

| Stress | 2023 | 2024 | 2025 | 2026 | All | Win % | Stopped out % |
|---|---|---|---|---|---|---|---|
| Low | 4.42 | 3.21 | 1.19 | 0.11 | 2.68 | 63.3 | 34.1 |
| Mid | 3.01 | 1.38 | 0.52 | 3.68 | 2.16 | 61.1 | 36.9 |
| High | 4.21 | 5.67 | 1.84 | 2.95 | 3.51 | 70.4 | 28.8 |

- The high third beat the all-trade average in all 4 years.
- Low vs mid is inconsistent, so it doesn't work as a skip filter.
- As sizing (0.5x / 1x / 1.5x on the same trades): +13.7% total P&L
  (Rs 29.0L → 33.0L) on about 8% more capital, roughly +5% per rupee. It lost
  in 2023.
- High-stress trades fire on the same days, so their risk is bunched
  together.

## Conclusions

1. Don't build a stricter day-0 filter. The average trade is positive, and no
   day-0 information tested separates winners from losers well enough to
   justify skipping trades.
2. The day-3 sizing lever (ORIENTATION.md §2c, +101% total P&L, positive in
   all 9 cuts) remains the real way to use path information.
3. Optional, low priority: a mild size tilt toward high-stress days, added on
   top of day-3 sizing, not instead of it.

## Caveats

- The path shapes are rebuilt from rules, not from the original clustering.
- Entry is at the fire day's own close (the same small look-ahead as the dry
  run).
- Combined REBOUND trades are included, as in the dry run, even though
  production has it gated off.
- Combined MOM has only 57 trades, so per-signal conclusions for it are thin.

## Reproduce

Run from anywhere; `build_trades.py` switches to the repo root itself.
This study used the original frictionless dry-run model, so `build_trades.py` switches the
engine's realism off (added later in `research/live_realism_2026-12/`) and reproduces exactly.
Needs `requirements.txt` plus `scikit-learn`.

```
python build_trades.py   # ~2.5 min -> trades.pkl            (results_1_build.txt)
python analyze.py        # ~2 min   -> trades_scored.pkl     (results_2_walkforward.txt)
python deepdive.py       #          -> market-stress study   (results_3_market_stress.txt)
```

The `.pkl` files can be rebuilt and are git-ignored. Results depend on the
CSVs at run time, so re-running later adds newer trades.
