# Profit lock review: final answer (2026-12-14)

## Answer

**Change two numbers in the ratchet exit. Keep everything else.**

| Setting (`dryrun_update.py`) | Live | **New** |
|---|---|---|
| `RATCHET_ARM_PCT` (the day's high reaches it → lock) | 15 | 15 (unchanged) |
| `RATCHET_LOCK_PCT` (stop jumps here, checked on the close) | 9 | **8** |
| `RATCHET_TRAIL_ATR` (trail below the highest close) | 3 | **6** |

Unchanged:
- −10% stop on the close and the −20% intraday backstop;
- 45 days if the trade never arms;
- winners switch to a 10% trail at day 60;
- add-ons from +20%, the Rs 10L book and the entries.

**The +15% lock was not the problem; the 3× ATR trail on top of it was.**
- Inside the plateau, the lock level barely matters: +6% to +9% are all
  within noise of each other.
- The 3× ATR trail is about 15% wide. Between roughly day 20 and day 60 it was
  selling trades that were still running.
- At 6× ATR (about 34% wide) it only acts as a safety net for parabolic
  moves. Winners now reach the day-60 10% trail.
- Removing the ATR trail entirely scores the same (−Rs 0.2L, noise). 6× is
  kept so a parabolic spike has some protection.

**What it's worth:**
- Main book: **+Rs 2.5–2.7L over Jul 2022 → now (about +11%)**. It beat live
  in **100%** of 30 random tie-break orders and in 21 of 22 fixed orders.
- Core avg +0.45 points; avg per trade +1.5 points.
- Win rate −1 point (still below the 60% standard, as before).
- **Blind walk-forward** (half-year folds, picked only on earlier data,
  repeated over 30 orders): **+Rs 2.2L, positive in 30 of 30**. The picks all
  come from the same plateau.

## How it was decided

- **Engine (`daybook.py`):** a day-by-day replica of the dry-run book. It
  reproduces `dryrun_update.run_book` exactly: 1,630 closed trades, the open
  positions and 1,824 add-ons (`check_daybook.py`).
  - It also lets an exit depend on the book's state, which the dry run's
    resolve-at-entry design can't do.
- **Noise floor (`noise.py`, `run_round3.py`):** the book is capacity-bound
  (about 2,400 fires skipped for lack of room).
  - The alphabetical same-day tie-break decides which fire gets a slot, and
    that shifts every later trade.
  - Shuffling only that tie-break (MOM > REV, Combined first, both kept) moves
    the live rule's main P&L by **sd ≈ Rs 0.9–1.0L**.
  - **Single-path differences under about Rs 2L are noise.** Rules were
    compared paired on the same orders.
- **Blind walk-forward:** test periods 2023H1 … 2026H2. The rule is picked
  on trades entered before the period, with open trades marked at the cutoff.
  This runs inside every random order.
- **Objectives:** main-book P&L, core (avg without the best 5%) and avg are
  reported separately. Add-on gains are **not** counted toward the decision:
  they sit in a few multibaggers (top-10 parents carry them).

## What was tried

| Round | Ideas | Result |
|---|---|---|
| 1 (`run_wf.py`, 166 rules) | Flat locks, no lock, progressive locks (peak − X pts, keep Y% of peak, ATR give-back), arm on close, ATR-scaled lock, 2-close confirmation, stale-winner exit | **Every tightening idea loses** (family median main P&L Rs 19–22L vs 25.2L) |
| 2 (`run_round2.py`) | Book-aware lock (only when the book is ≥80/90/100% full, or fires are being skipped), regime-aware lock (market vs MA50, 20-day drawdown), fine lock × trail surface | Book-aware ≈ live (+0.3L, P 0.6), regime worse; surface jagged → noise test needed |
| 3 (`run_round3.py`, 25 rules × 30 orders) | Lock 5–9 × trail 3–5× ATR, arm 15/17/20, arm on close | Live **last of 25**. Wider trail is the lever; the gain rises up to 5× |
| 4 (`run_round4.py`, 21 rules × 30 orders) | Trail 5/6/7×/none × lock 6–9, arm 13/15/17 | **Plateau**: T ≥ 5× or none with lock 6–9 all +Rs 2.1–2.7L, P ≈ 1.0. Arm 13 worse on core |
| Stress (`stress.py`, `fixed_order.py`) | Budgets, uncapped, 2026-only view, universes/signals, give-back, fixed orders | Holds; see below |

**Paired vs live, 30 orders** (`results_round4.txt`):

| Rule | Main P&L | Δ main | P(beats live) | Core | Avg | Win % |
|---|---|---|---|---|---|---|
| Live H15→L9\|T3 | 22.90L | — | — | 1.26 | 6.75 | 54.7 |
| **H15→L8\|T6** | **25.63L** | **+2.73** | **1.00** | 1.73 | 8.22 | 54.2 |
| H15→L8\|no trail | 25.42L | +2.51 | 1.00 | 1.67 | 8.15 | 54.0 |
| H15→L7\|T5 | 25.15L | +2.25 | 0.97 | 1.70 | 8.20 | 53.5 |
| H17→L7\|T5 | 25.51L | +2.60 | 1.00 | 2.05 | 8.85 | 51.5 |
| H15→L9\|no trail | 25.00L | +2.10 | 1.00 | 1.40 | 7.74 | 53.9 |

Main P&L by entry year, new − live (mean over orders; share better): 2022
−0.06 (0.10), 2023 +0.35 (0.90), 2024 +0.66 (1.00), 2025 +0.75 (1.00), 2026
+1.02 (0.93).

## Stress tests (`results_stress.txt`, `results_fixed_order.txt`)

**Budget** (20 orders each):

| Budget | Δ main | P(beats live) | Δ core |
|---|---|---|---|
| Rs 5L | +Rs 1.3L | 0.95 | +0.50 |
| Rs 10L | +Rs 2.7L | 1.00 | +0.45 |
| Rs 20L | +Rs 3.1L | 1.00 | +0.34 |

**No budget, every fire:**
- Avg per trade 6.76% → 7.93%, higher in 2023–26 and flat in 2022.
- Core better in 2023, 2024 and 2026; 2025 is −0.1.

**2026-only view** (go-live from 1 Jan 2026): main Rs 4.0L → **Rs 6.1L**;
avg 5.2% → 8.2%.

**By universe and signal** (production path only):
- Combined REV +Rs 1.0L and Smallcap MOM +Rs 0.4L.
- Smallcap REV is −Rs 2.0L, which is the whole production-path shortfall
  below. Per-signal results were not checked across orderings.

**Give-back:**
- Median give-back on armed trades is unchanged (17.8 → 18.0 points from the
  best close); the 90th percentile goes from 30.5 to 32.8.
- Trades that reached +40% and then exited under +20%: 17 → 18.

**The one adverse path is the production one.**
- On the alphabetical tie-break the dry run actually uses, the new rule trails
  live by Rs 0.8L. It is **the only one of 22 fixed orderings** where live
  wins: reverse alphabetical gives +2.4L, and 20 random fixed orders give
  +0.8 to +3.7L (mean +2.5L).
- Live's Rs 25.2L there is about 2.5 sd above its own average across
  orderings. That is path luck, not exit quality.
- **Side lesson:** the tie-break alone swings the dry-run book by about
  ±Rs 1L, so dashboard backtest differences smaller than that aren't real.

## Not changed, still open

- −15% stop + day-10 "never closed above the buy" cut (stage 27) was not
  re-tested on top of this.
- Win rate stays around 54%. No exit tested gets it past 60% without cutting
  P&L.

## Files

| File | Contents |
|---|---|
| `daybook.py`, `check_daybook.py` | Day-by-day book engine and exact-reproduction check |
| `lockwf.py`, `check_repro.py`, `run_wf.py`, `analyse.py` | Round 1 (166 rules) → `grid.csv`, `results_wf.txt` |
| `profile_lock.py`, `counterfactual.py` | Lock diagnostics → `results_counterfactual.txt` |
| `concentration.py` | Round-1 finalists → `results_finalists.txt` |
| `run_round2.py`, `analyse2.py` | Book-aware, regime-aware, surface → `grid2.csv` |
| `noise.py` | First noise test (Combined-first not kept; superseded) → `results_noise.txt` |
| `run_round3.py`, `analyse3.py`, `run_round4.py`, `analyse4.py` | 30-order paired tests + walk-forward → `results_round3.txt`, `results_round4.txt` |
| `uncapped.py`, `compose.py`, `stress.py`, `fixed_order.py` | Stress tests → `results_uncapped.txt`, `results_stress.txt`, `results_fixed_order.txt` |

Production files and `dryrun/` are untouched. Scripts use `USE_CACHE=1` with
`/tmp/stocks.pkl` (written by `profile_lock.py`); without it they rebuild the
stock data from the CSVs.
