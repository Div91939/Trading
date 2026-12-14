# Quality per deal: entries, tiered exits, re-entry (2026-12-14)

**Goal (user, 14 Dec):** maximise net profit per deal, not volume, because
fewer trades also means fewer charges. Also try:
- other entry signals;
- tiered exits by price path;
- a 2-week re-entry watch, where a re-buy counts as the same deal.

## Answer

| | Live dry run | **Recommended** |
|---|---|---|
| Entries | REV + MOM | **MOM + SURGE only** (production signal code, both universes) |
| Hard stop | −10% on close, −20% intraday backstop | **−25% on close, −30% intraday backstop** |
| Profit lock | high ≥ +15% → stop +9%, 3× ATR trail | high ≥ +15% → stop **+8%**, **6× ATR** trail |
| Time | 45d if never +15%; armed → 10% trail from day 60 | unchanged |
| Re-entry | none | **After a losing exit (stop, backstop or 45-day timeout), watch 10 trading days. First close above the sale price → buy Rs 20k again at that close, same deal. At most 1 re-buy.** A new fire during the watch starts a new deal |
| Sizing | Rs 20k, Rs 10L cap | unchanged |

**Real Rs 10L book, Jul 2022 → now, mean of 20 random same-day tie-break
orders** (`results_G_capped.txt`). Deals are net of all charges.

| | Deals/yr | Avg per deal | Core (without best 5%) | Median | Win % | Total P&L | Avg positions open |
|---|---|---|---|---|---|---|---|
| Live | 381 | 6.7% | 1.3% | 3.6% | 54.8 | Rs 22.9L | 46 |
| Prod entries, L8\|T6 | 350 | 8.2% | 1.7% | 3.0% | 54.1 | Rs 25.5L | 46 |
| Prod entries, −25%, L8\|T6 | 266 | 10.5% | 3.5% | 5.1% | 64.7 | Rs 24.8L | 46 |
| MOM+SURGE, −25%, L8\|T6 | 149 | 15.2% | 6.9% | 6.1% | 71.9 | Rs 20.1L | 26 |
| **Recommended (+ re-entry ×1)** | **132** | **19.0%** | **9.7%** | **6.6%** | **76.1** | **Rs 22.4L** | **30** |

**Avg per deal by entry year, live → recommended:**

| Year | Live | Recommended |
|---|---|---|
| 2022 | 2.8% | 10.3% |
| 2023 | 19.1% | 37.2% |
| 2024 | 6.8% | 14.7% |
| 2025 | 1.5% | 9.2% |
| 2026 | 4.8% | 12.9% |

Core improves in every year too: −0.3/11.0/1.2/−2.3/0.2 → 4.5/23.3/6.7/2.8/5.1.
The recommended setup beats live on avg and core in **every year, in 20 of 20
orders**.

**Same rupees with a third of the trades and about two-thirds of the
capital.** Charges fall roughly in proportion to legs: about 590 deals (about
740 legs) vs about 1,700 trades.

**Blind walk-forward (no budget, yearly folds, rule picked on earlier years
only, grades excluded):**
- MOM+SURGE / wide stop / L8|T6 / loss re-entry was picked in every fold.
- Test-year avg per deal **18.4% vs 8.4% for live**; core **9.3% vs 2.9%**.
- Better in 4 of 4 years on both (`results_E_joint.txt`).

## What was tested and why each piece is in or out

### Entries (`screen_entries.py`, `grid_entries.py`, `wf_entries.py`)

No budget, new exit, net per deal:

| Entry | Deals | Avg | Core | Win % |
|---|---|---|---|---|
| Prod (REV+MOM) | 2,141 | 7.9% | 1.6% | 54.7 |
| REV only | 1,919 | 7.5% | 1.2% | 54.2 |
| **MOM only** | 612 | 11.2% | 3.9% | 61.4 |
| **SURGE only** | 578 | 12.9% | 4.4% | 60.0 |
| A5 only | 918 | 10.4% | 3.7% | 56.6 |
| A1 / SPRED only | ~520 | 8.1–8.5% | 2.5–2.8% | 55 |
| REBOUND only | 2,012 | 9.2% | 2.5% | 55.6 |
| Prod, REV only with ≥2 signals in 5 bars | 1,583 | 9.5% | 2.7% | 57.1 |
| Prod, REV only when market dd20 ≤ −4% | 1,851 | 9.2% | 2.7% | 58.2 |
| Prod, REV grade A only* | 1,517 | 10.4% | 3.5% | 60.0 |
| Prod, skip ≥2 lower-circuit days in 20 | 2,124 | 8.0% | 1.6% | 54.8 |

\* `grading.py` was fitted in Sept 2026 on these same years, so this result is
in-sample. Grades were excluded from all blind selection.

- REV is about 90% of the volume and the weakest per deal.
- The near-high momentum signals are the quality signals.
- **Blind walk-forward over 96 compositions** picked momentum-led books every
  year (better in 3 of 4 on entries alone; 2026 was a decent REV year).
- With the wide stop and re-entry, **MOM+SURGE** won every fold.
- Adding A5 or a filtered REV adds volume and lowers per-deal quality.

### Tiered exits by path state (`grid_tiers.py`, 810 runs)

Tiers were judged on the close since purchase: never above entry / has been
above / fell back below / recovered.

**Every tier rule lowers avg and core per deal.** Factor means on prod entries
(avg; the base row is the matching no-tier setting):

| Tier rule | With the rule | Base |
|---|---|---|
| Breakeven stop once above entry | 5.6% | 7.5% |
| Cut at day 10 if never above entry | 6.6% | 7.0% |
| Stop −3% after falling back below entry | 6.5% | 7.1% |
| Stop at entry after recovering | 6.6% | 7.2% |

The same pattern holds on the momentum books. Early weakness doesn't predict
the finish well enough, so cutting early throws away the recoveries. This
matches stages 6/12/13/16 of the exit-optimisation research. **Not adopted.**

### Hard stop (`grid_stop_reentry.py`)

- **Wider is monotonically better per deal:** prod entries −10% → −25% take
  avg 7.9% → 10.8%, core 1.6% → 4.0% and win 55% → 65%.
- Return per rupee-day is flat (24.2 → 24.6 per 100 days). The gain comes from
  recoveries, not volume.
- −20/−25/−30% form a plateau. **−25%** is chosen, matching the earlier
  stop-loss sweep. The backstop sits at −30%.

### Re-entry watch (`grid_stop_reentry.py`, `reentry_legs.py`, `final_check.py`)

**Which exits to watch:**
- Watching after **profit** exits hurts.
- Watching after **stop-outs only** helps a little.
- Watching after **any losing exit (stop or 45-day timeout)** helps most and
  was picked by walk-forward.

**Re-buy legs on their own** (MOM+SURGE, −25%, 1 re-buy):
- 155 legs, avg **+14.4%**, median +5.3%, win 63%, making Rs 4.5L. The
  net book gain is **+Rs 2.8L** after the deals they displace.
- By year: 2022 −12.0%, 2023 +27.0%, 2024 +24.7%, 2025 −3.7%, 2026 +9.1%. It
  is a momentum-regime bet that loses in weak years.

**Per deal:** avg 14.9% → 19.0%. Part of that is stitching legs into one deal;
the average per *leg* is unchanged (about 15%).

**Tail cost:**
- Worst deal −35% → −58%; 1st percentile −29% → −44%.
- **Max 1 re-buy:** a second re-buy adds +0.4 points, but 3-leg deals average
  −15% and the worst deal reaches −64%.
- Neighbours (5/10/15 days; >0% vs >3%; stop −20/−25/−30) are all within about
  1 point of each other.

## Caveats

- **Thin sample.** About 590 deals over 4.5 years; 2023 (the microcap boom)
  is the biggest year. Core is positive in every year (lowest: 2025 +2.8%).
- **The book is under-used.** About 30 of 50 slots open on average, and the
  cap binds on about 10% of days (peak 68 wanted).
- **Bigger single-deal losses.** With a −25% stop and 1 re-buy, the 5% worst
  deals lose about 25% or more.
- **Two signals carry the book.**
  - Smallcap MOM runs without its ATR/gap filters (removed Sept 2026, never
    walk-forward validated).
  - Combined SURGE is new (added 12 Dec).
- **Add-on ladder not re-tested** with these rules. It is left as is, outside
  this decision.
- **Production alerts are untouched.** This changes only what the dry-run
  book takes; REV/A1/A5/SPRED/REBOUND alerts still go out.

## Files

| File | Contents |
|---|---|
| `fires.py` | Fire table: every bar's signals (REV, MOM, SURGE, A1, A5, SPRED, REBOUND), REV grade, circuit and market features |
| `qbook.py`, `check_qbook.py` | Engine with entry rules, path tiers, re-entry and deal accounting. Reproduces the dry run exactly with defaults |
| `common.py` | Metrics and train views |
| `screen_entries.py`, `grid_entries.py`, `wf_entries.py` | Entries → `results_A_entries.txt`, `results_B_entry_grid.txt`, `results_B_entry_wf.txt` |
| `grid_tiers.py`, `an_tiers.py` | Tiered exits → `results_C_tiers.txt` |
| `grid_stop_reentry.py` | Stop sweep, re-entry variants → `results_D_stop_reentry.txt` |
| `grid_joint.py`, `an_joint.py` | Joint grid + blind walk-forward → `gridE.csv`, `results_E_joint.txt` |
| `final_check.py`, `reentry_legs.py` | Robustness, tail, re-entry legs → `results_F_*.txt` |
| `capped_seeds.py` | Rs 10L book, 20 tie-break orders → `results_G_capped.txt` |

Run order: `fires.py` (writes `/tmp/fires.pkl`), then any stage. The `/tmp`
stocks cache comes from `../profit_lock_wf_2026-12/profile_lock.py`; it is
needed only by `check_qbook.py`.

## Follow-up: does the new system catch the old system's big winners? (`big_winners.py`, `results_H_big_winners.txt`)

Both books run with **no main-book cap and no add-on pot cap**.

**Old trades above +20%: 311.** The new system holds a position in the same
stock during the trade's window for **246 (79%)**:
- **every one above +100%** (37 of 37);
- 86% of those at +50–100%;
- 71% of those at +20–50%.

| Old winners | Count | Old avg | New system's deal on them |
|---|---|---|---|
| MOM | 61 | 68.8% | Same day, same entry; avg **91.0%**, because the wider stop and trail ride further |
| REV, caught | 185 | 71.3% | Enters later via a MOM/SURGE fire (median 14 days after the REV entry), or was already in; avg **34.3%** |
| REV, missed | 65 | 37.0% | No position. Main + add-on P&L on them was only Rs 5.2L |

**No caps, whole system:**

| | Old | New |
|---|---|---|
| Main book | Rs 30.8L (2,280 deals) | Rs 23.0L (605 deals) |
| Add-ons | Rs 98.6L | Rs 129.1L |
| Total | **Rs 129.4L** | **Rs 152.1L** |

The new add-on profit is extremely concentrated: the top 10 parent trades
carry Rs 115.9L (90%), against 70% in the old system. Uncapped add-on capital
is also unbounded.

## Follow-up 2 (14 Dec): capital, REV, add-on rules

All on the recommended rule: MOM+SURGE, −25%/−30% stop, +15% → +8% lock with
a 6×ATR trail, 1 re-entry, Rs 20k per position.

### Capital (`capital.py`, `results_I_capital.txt`)

**With no cap:**
- Main book averages **31 positions (Rs 6.1L)**: median 28, 90th percentile
  50, maximum **67 (Rs 13.4L)**.
- Busiest year 2024 (average 47); quietest 2022 (16).

| Cap | Avg used | Utilisation | Days at cap | Deals | Avg per deal | P&L |
|---|---|---|---|---|---|---|
| Rs 10L | Rs 6.0L | 60% | 6.3% | 587 (−18) | 19.1% | Rs 22.4L |
| Rs 15L | Rs 6.1L | 41% | 0% | 605 | 19.0% | Rs 23.0L |
| Rs 20L | Rs 6.1L | 31% | 0% | 605 | 19.0% | Rs 23.0L |

Return on capital actually in use: about 84% a year. On the Rs 10L cap: about
50% a year.

### REV: discard from the capital book (`rev_features.py`, `rev_quantiles.py`, `rev_wf.py`, `rev_book2.py`)

**REV alone under the new rule:** 1,311 deals, +13.1% per deal, core 5.2%,
win 67%. Weak years: 2022 +4.5%, 2025 +5.5%.

**What separates good REV fires:**
- Only **market-wide capitulation features** keep their direction in all 5
  years: the market's 20-day drawdown, the market's 10-day return, the number
  of REV fires that day, and the stock's ATR.
- Stock-level features (distance below MAs, return depth, z5, volume, candle)
  flip direction between years.

**Blind walk-forward** picked **market dd20 ≤ −4/−5% and ATR ≥ 4.5%** in
2024–26.
- Test-year averages: 15.0 / 6.3 / 22.2%, against 10.8 / 5.5 / 12.9% for all
  REV.
- Alone, that subset gives +20% per deal with a 78% win rate.

**Inside the MOM+SURGE book every REV variant lowers profit per deal.** REV
positions also take slots and stocks away from MOM/SURGE.

| Book | Per deal | Core | P&L |
|---|---|---|---|
| MOM+SURGE only, Rs 10L | **19.3%** | 9.7% | Rs 22.5L |
| + all REV, Rs 10L | 13.6% | 5.7% | Rs 25.2L |
| + REV gated (dd20 ≤ −5 & ATR ≥ 4.5), Rs 10L | 16.6% | 8.6% | Rs 28.0L |

**Verdict:** drop REV from the capital book. The gated version is the only one
worth considering, and only if extra rupees matter more than profit per deal:
+Rs 5.6L at −2.6 points per deal.

### Add-on rules (`addons.py`, `an_addons.py`, `addons_final.py`, `results_K_addons.txt`)

**192 rules tested:**
- start +10/15/20/25/30/40%;
- step 5/10%;
- max 1/2/4/unlimited rungs;
- own close-stop none/10/15/20%.

**Findings:**
- **Own stops hurt everywhere.** They cut the add-ons on multibaggers.
- **The current ladder is a multibagger lottery.** Unlimited rungs from +20%
  with a Rs 15L pot: Rs 54.6L.
  - 93% of that comes from 10 parent trades.
  - Median add-on is +0.4%.
  - Outside the top 10 parents an add-on averages **+1.7%**, and loses money
    in 2025–26.
- **Blind walk-forward picks a different rule every year.** Add-on results are
  path- and luck-driven, so no rule is walk-forward validated.

**Capping rungs makes the typical add-on worth having.** Rs 15L pot:

| Ladder | Add-ons | Per add-on | Outside top-10 parents | P&L | Outside top-10 P&L | Peak capital |
|---|---|---|---|---|---|---|
| Current: +20%, every +5%, unlimited | 1,429 | 19.1% | 1.7% | Rs 54.6L | Rs 3.9L | Rs 15L (needs Rs 80L uncapped) |
| **+15%, every +5%, max 4** | 1,011 | 15.0% | **6.7%** | Rs 30.3L | **Rs 13.1L** | Rs 15L (Rs 25.6L uncapped) |
| +20%, every +5%, max 4 | 888 | 15.3% | 6.9% | Rs 27.2L | Rs 11.7L | Rs 15L (Rs 22.8L uncapped) |
| +15%, every +5%, max 2 | 673 | 15.7% | 7.9% | Rs 21.2L | Rs 10.4L | Rs 13.8L |

**Recommendation (a robustness judgment, not a walk-forward pick):**
- **Rungs at +15/20/25/30% above entry (max 4), exiting with the position, no
  own stop, Rs 15L pot.**
- Outside the top 10 parents it is positive in every year (0.9 / 8.1 / 2.7 /
  0.2 / 1.1 L).
- Keep the unlimited ladder only to keep the multibagger lottery: about
  Rs 24L more, almost all from a handful of stocks.
