# Live realism re-baseline: step 1 of going live (2026-12-12)

**Goal:** before connecting a broker, make the dry run model what a real
account would do. That means a capital cap, realistic stop fills, circuit
locks, trading charges and the entry timing that is actually possible live.
Then re-measure the strategy under those conditions.

**Result:** the frictionless model overstated profit by about 44%.
- Avg net return per trade falls from **+2.87% to +1.62%** with entry at the
  close, or **+1.28%** with entry at the next open.
- It is still positive, but 2025 is roughly flat once realism is added.
- A cap of 30–40 positions (Rs 6–8L) earns about **33–39% a year on
  committed capital**, against 21% uncapped on Rs 19L.

## What changed in `dryrun/dryrun_update.py`

> **Update, same day:** the user then removed the cap (`MAX_OPEN_POSITIONS = None`) and cut the
> trade size to Rs 10k. At Rs 10k the fixed DP charge weighs more: about Rs 38 a round trip,
> roughly 0.38% instead of 0.30%. Everything below is the study as run, at Rs 20k.


| Change | Detail |
|---|---|
| One shared book | Combined + Smallcap walked date by date as one account, so a cap can be enforced. |
| `MAX_OPEN_POSITIONS = 40` | **Placeholder** (Rs 8L at Rs 20k a trade). Set it to the real budget. Fires beyond the cap are skipped and counted on the dashboard. |
| `PRIORITY = "signal"` | When fires exceed free slots: REV > MOM > REBOUND, then Combined first (more liquid), then name. |
| `ENTRY_MODE = "close"` | Live plan: scan ~15:15 IST and place limit orders before 15:30. `"next_open"` is the fallback (place the order for the next morning). |
| Gap-through stops | A hard or trailing stop the stock opens below fills **at the open**, not at the stop. |
| Circuit locks | Lower-circuit-locked day (high == low, closing down): can't sell, so the exit waits for the next unlocked open. Upper-circuit-locked entry bar: can't buy, so the fire is skipped. |
| Charges | Delivery trade: STT 0.1% each side, stamp 0.015% on the buy, NSE transaction + SEBI fees + GST, DP charge Rs 15.93 per sell, brokerage Rs 0. That is about Rs 60, or 0.30%, per Rs 20k round trip. `ret_pct` and `pnl_rs` are now **net**; `gross_ret_pct` and `charges_rs` are kept alongside. |
| Dashboard | New cards for **Charges paid** and **Fires skipped (book full)** (including unbuyable and stuck-exit counts); the header and footer describe the new assumptions. |

The engine is still stateless and re-derives everything from `START_DATE`.
With every realism switch off and no cap, it reproduces the old engine
**exactly** (5,517 trades, +2.87%), which is checked in section 1 of
`results_rebaseline.txt`.

## What each effect costs (full history 2022-07 → 2026-12, no cap)

| Model | Trades | Avg net / trade | Win % | Total P&L |
|---|---|---|---|---|
| Frictionless (old dry run) | 5,517 | +2.87% | 65.7 | Rs 31.7L |
| + gap-through stops fill at the open | 5,517 | +2.01% | 64.2 | Rs 22.2L |
| + circuit locks | 5,508 | +1.93% | 64.1 | Rs 21.2L |
| **+ charges = realistic, close entry** | 5,508 | **+1.62%** | 63.9 | **Rs 17.9L** |
| Realistic, next-open entry | 5,364 | +1.28% | 62.5 | Rs 13.7L |

- **Gap-through stops are the biggest single effect (−0.86pp per trade).**
  The old model assumed every stop filled at exactly -10% or exactly at the
  trailing level.
- Charges cost 0.31pp per trade, Rs 3.35L in total.
- Circuit locks are rare but real: 38 exits were delayed and 32 entries
  couldn't be bought.

## Capital cap × crowded-day priority (full realism, close entry)

"Return on capital" is total P&L per year ÷ (cap × Rs 20k). That's
conservative, since the book isn't always full. For "none" it is divided by
the peak capital actually used.

| Cap | Capital | Priority | Trades | Avg net | P&L | Return on capital / yr | Worst year |
|---|---|---|---|---|---|---|---|
| none | Rs 19.2L (peak) | — | 5,508 | +1.62% | Rs 17.9L | 21.3% | +0.17L (2025) |
| 80 | Rs 16L | signal | 5,460 | +1.62% | Rs 17.7L | 25.3% | +0.02L |
| 60 | Rs 12L | signal | 5,150 | +1.44% | Rs 14.8L | 28.2% | −0.67L |
| **40** | **Rs 8L** | **signal** | 4,249 | +1.36% | Rs 11.6L | **33.1%** | −0.16L |
| **30** | **Rs 6L** | **signal** | 3,420 | +1.49% | Rs 10.2L | **38.9%** | −0.04L |
| 20 | Rs 4L | signal | 2,410 | +1.19% | Rs 5.7L | 32.7% | −0.17L |

- **Capping helps return on capital**, because an uncapped book needs Rs 19L
  only for rare pile-ups and leaves most of it idle. 30–40 positions is the
  best range. Below about 20 it gets worse again, because too many good
  crowded-day fires are skipped.
- **Priority rule (full grid in `cap_priority_grid.csv`):** no rule
  consistently beats the simple `signal` order. "Deepest drop first" and
  "strongest 5-day move first" each win at one cap and lose badly at others
  (e.g. 2026 at cap 40: Rs 2.9L for `signal` vs Rs 0.6–1.1L for those two).
  That is noise, not an edge, so the default stays `signal`.
- **2025 is about flat or slightly negative at every cap** once realism is
  in. The frictionless model hid that.
- "Skipped" counts fire-*days*, not unique opportunities. A skipped stock
  often fires again the next day and gets taken then, which is why trades
  fall far less than skips rise.

## Caveats

- Daily bars only: intraday order (did the high come before the low?) and
  intraday slippage on non-gap stop fills are not modelled. Live fills will
  be somewhat worse again.
- The circuit-lock test (high == low with the close moving against you) is a
  heuristic. It can't see bands or partially locked days.
- Max drawdown in `cap_priority_grid.csv` is on realized P&L by exit date, so
  the mark-to-market drawdown is deeper.
- Taxes (STCG 20%, or business income) are not included.

## Reproduce

```
python rebaseline.py   # ~3 min -> results_rebaseline.txt, cap_priority_grid.csv
```
