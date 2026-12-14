"""
dryrun_update.py — paper-trading dry run, imports the REAL production rules
directly from Combined.py / Smallcap.py so it can never drift from what's
actually live.

FRESH START: only fires on/after START_DATE are ever recorded as trades.
Everything before that date is scanned only far enough back to warm up each
stock's indicators (252+ bars) -- it contributes no trades. START_DATE is a
fixed constant, not "today" -- it marks when this dry run began, so re-running
it on a later date (as the daily GitHub Action will) keeps accumulating from
the same start rather than resetting.

Stateless by design: re-derives the full trade list from START_DATE forward
every run, straight from the CSVs Combined.py/Smallcap.py just updated. No
separate state file to drift or corrupt -- correctness depends only on the
CSVs being correct, same as the live scanners themselves.

QUALITY-PER-DEAL RULE (14 Dec 2026, research/quality_per_trade_2026-12/):
the goal is net profit per deal, not volume. Settings below:
  * ENTRIES: MOM + SURGE only (ENTRY_SIGNALS), the production check_mom /
    check_surge of Combined.py and Smallcap.py. REV is no longer taken:
    inside the MOM+SURGE book every REV variant lowered profit per deal.
  * EXIT: -25% stop on the close, -30% intraday backstop; the first time the
    high reaches +15% the stop jumps to +8% and a 6x ATR trail below the
    highest close takes over; 45 days if never armed; armed winners switch to
    a 10% trail at day 60 with no time limit.
  * RE-ENTRY: after a losing exit (stop, backstop or 45-day time exit) the
    stock is watched for 10 trading days; the first close above the sale price
    buys Rs 20k again at that close, as part of the SAME deal (deal P&L = sum
    of its legs). At most 1 re-buy per deal. A new fire during the watch starts
    a new deal instead.
  * ADD-ONS: rungs at +15/+20/+25/+30% above the leg's entry (max 4), sold
    with the leg, Rs 15L pot.
  Rs 10L book (50 x Rs 20k), Jul 2022 -> Dec 2026: ~132 deals/yr, avg +19%
  per deal, win 76%, ~30 of 50 slots in use on average. Since 14 Dec the
  book is Rs 15L at Rs 30k a position: the same 50 slots, so the same deals,
  1.5x the rupees.
  Older settings are kept as switches so earlier research still reproduces
  (ENTRY_SIGNALS = ("REV", "MOM"), HARD_STOP_PCT = 10, BACKSTOP_PCT = 20,
  RATCHET_LOCK_PCT = 9, RATCHET_TRAIL_ATR = 3, REENTRY_ENABLED = False,
  ADDON_START_PCT = 20, ADDON_MAX_RUNGS = None).
Exit reason keys keep their old names (hard_stop_10pct = the hard stop,
backstop_20pct = the intraday backstop) so older dashboards still read them.

Scope before 14 Dec: REV, MOM, REBOUND only (SURGE/A1/A5/SPRED were excluded;
see the note in daily_signals.yml). Combined REBOUND is NOT taken (since Dec 2026), matching
production's REBOUND_ENABLED = False: in 2026 it did worse than random entry
days (see research/exit_and_benchmark_2026-12/). COMBINED_REBOUND switches it
back on for research that reproduces older studies. Smallcap REBOUND is also
NOT taken (since 12 Dec 2026, SMALLCAP_REBOUND = False): with it off the main
book's average trade is higher (+7.50% vs +6.89%, 2022-07 -> 2026-12) and
total P&L is about level over 2022-26 and +Rs 1.5L in 2026; this changes the
dry run only, not Smallcap.py's alerts.

ALLOCATION (Dec 2026): Rs 20k per trade, at most Rs 10 lakh open at once
(50 slots); fires that don't fit are skipped, MOM first, then REV, then
REBOUND. EXIT (Dec 2026, EXIT_MODE "ratchet"): -10% stop checked on the
close plus a -20% intraday backstop; at +15% the stop locks +9% and a 3x ATR
trail below the highest close takes over; max 45 trading days if +15% is
never reached; winners are not sold at day 60 but switch to a 10% trail below
the highest close with no time limit (see the settings block and
research/exit_optimization_2026-12/).
ADD-ON BOOK (Dec 2026): +Rs 20k each time a position first closes at +20%
above its entry, then every further +5%, from a separate Rs 15L pot outside
the main budget; add-ons are sold with their position.
Each closed trade also carries two fair benchmarks: the same rupees in the
universe's equal-weight index for the same days (alpha), and the same exit
rule from random entry days in the same stock (the signal's timing edge).

Dashboard v2 additions (Dec 2026): per-universe (Combined / Smallcap / Total)
blocks now carry open-position stock names, time-weighted average capital
deployed, CAGR, avg/median return %, total return %, avg P&L per deal,
avg/median holding days, a success / failure-1 / failure-2 split (exactly the
user's own three exit buckets: trail_stop / hard_stop_10pct / day30_time), a
unified open+closed "deals" list with a status column, month-wise P&L and
trade-count series, and a buy-and-hold BASELINE comparison: an equal-weighted
basket of every stock currently in that universe, anchored at the first
available close on/after START_DATE, so "are we beating buying and
forgetting" has an actual number next to it. All of this is approximate where
noted (capital-deployed and CAGR use a calendar-day position count, not an
exact daily ledger) -- same honest-approximation standard as the rest of this
project's research.

Writes dryrun/dashboard_data.js (a plain `window.DRYRUN_DATA = {...}`
assignment, not JSON fetched over the network) so dashboard.html can be
opened by double-clicking it -- no local server, no command line. A plain
fetch() of a .json file is blocked by the browser for file:// pages; a
<script src="dashboard_data.js"> tag is not.

SAME-DAY ENTRY (per explicit request, Dec 2026): a trade enters at the fire
day's OWN close, not the next bar's open. This means a fire detected on the
most recent available bar is recorded immediately (as a fresh, 0%-unrealized
open position) rather than waiting for a following day's bar to exist to
supply an entry price. Honest caveat: entering at the same close used to
compute the signal is a small look-ahead relative to a strict walk-forward
backtest (a real order placed after the day's close can't fill at that
day's close) -- acceptable for this paper/dry-run bookkeeping tool, but
worth knowing about if these numbers are ever compared against a
stricter backtest. Exit checking still starts the following bar, so
"exit as soon as either condition is detected" is unaffected by this.

LIVE REALISM (Dec 2026, step 1 of going live -- see the settings block below
and research/live_realism_2026-12/). The book is now ONE shared account
across Combined + Smallcap, walked date by date, so a capital cap
(MAX_OPEN_POSITIONS) can be enforced: fires beyond it are skipped and
counted. Fills are realistic: stops the stock gaps through fill at the open,
lower-circuit-locked days can't sell, upper-circuit-locked entry bars can't
buy, and every trade pays Indian delivery charges (ret_pct / pnl_rs are NET;
gross_ret_pct and charges_rs are kept alongside). Still stateless: the whole
book is re-derived from START_DATE every run. With every realism switch off
and no cap, this engine reproduces the old per-stock one exactly.
"""
import os
import sys
import json
import datetime
import zlib
import statistics
from collections import defaultdict

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import Combined as C
import Smallcap as S
import live_rules as LR     # the live system's rules: shared with Combined.py / Smallcap.py

TRADE_SIZE = LR.TRADE_SIZE             # Rs per position (raised from 20k on 14 Dec 2026)
START_DATE = pd.Timestamp("2026-12-11")   # fixed go-live date -- do not change on re-runs
# History views: ONE continuous book from HISTORY_START_DATE (the first date with
# a full year of indicator warm-up) to the latest bar, shown whole ("All years")
# and sliced into one tab per calendar year (deals by their entry date).
# Re-derived every run like the go-live book.
HISTORY_START_DATE = pd.Timestamp("2022-07-01")
YTD_START_DATE = pd.Timestamp("2026-01-01")      # kept for older research scripts
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard_data.js")

# ── Live-realism settings (Dec 2026, "step 1" of going live) ───────────────
# Each of these closes a gap between this paper book and what a real broker
# account would actually have done. Measured on the full 2022-2026 history,
# the original frictionless model overstated avg return per trade by ~40-55%
# (see research/live_realism_2026-12/).
#
# ENTRY_MODE
#   "close"     -- fill at the fire day's close. Live equivalent: run the scan
#                  ~15:15 IST on near-close prices and place limit orders
#                  before 15:30 (the plan for going live).
#   "next_open" -- fill at the next bar's open (the AMO / place-it-tomorrow
#                  fallback). A fire on the newest bar waits as "pending".
ENTRY_MODE = "close"
#
# MAX_OPEN_POSITIONS -- ONE shared book across Combined + Smallcap (one
#   brokerage account). When more fires arrive than free slots, the excess
#   is skipped (counted on the dashboard), ranked by PRIORITY. None = no cap.
# Capital budget (user's spec, Dec 2026): at most Rs 10 lakh in open positions
# at any time, Rs 20k per trade -> 50 slots. Fires that don't fit are skipped.
MAX_CAPITAL_RS = LR.MAX_CAPITAL_RS         # Rs 15L main book (14 Dec 2026): 50 slots at Rs 30k
MAX_OPEN_POSITIONS = int(MAX_CAPITAL_RS // TRADE_SIZE)
PRIORITY = "mom_first"           # MOM > SURGE > REV > REBOUND, then Combined first, then name
#
# ENTRY_SIGNALS (14 Dec 2026): which fires the book takes. When several fire on
# the same bar the label is REV, else SURGE, else MOM. ("REV", "MOM") = the
# pre-14-Dec book. REBOUND is governed by COMBINED_REBOUND / SMALLCAP_REBOUND.
ENTRY_SIGNALS = LR.ENTRY_SIGNALS
#
# RE-ENTRY WATCH (14 Dec 2026): see the module docstring.
REENTRY_ENABLED = LR.REENTRY_ENABLED
REENTRY_AFTER = LR.REENTRY_AFTER   # losing exits
REENTRY_DAYS = LR.REENTRY_DAYS                # trading days watched after the sale
REENTRY_ABOVE_PCT = LR.REENTRY_ABOVE_PCT          # re-buy on the first close > sale price * (1 + this %)
REENTRY_MAX = LR.REENTRY_MAX                  # re-buys per deal
#
# Fills -- stops are not magic:
#   * a stop (hard or trailing) that the stock GAPS THROUGH fills at that
#     day's open, not at the stop price;
#   * a stock LOCKED AT ITS LOWER CIRCUIT all day (high == low, closing down)
#     cannot be sold -- the exit waits for the first unlocked bar's open;
#   * a stock LOCKED AT ITS UPPER CIRCUIT on the entry bar cannot be bought
#     -- the fire is skipped.
# (Switches exist so research can measure each effect; keep them all True.)
GAP_AWARE_STOPS = True
CIRCUIT_LOCKS = True
CHARGES_ON = True
#
# Charges -- Indian equity DELIVERY (CNC) trade, approx. discount-broker
# schedule as of Dec 2026 (NSE rates; BSE-only names cost slightly more):
BROKERAGE_PER_ORDER = 0.0        # Rs, most discount brokers charge 0 on delivery
STT_RATE = 0.001                 # 0.1% on buy AND sell value
EXCH_TXN_RATE = 0.0000297        # NSE transaction charge, each side
SEBI_FEE_RATE = 10 / 1e7         # Rs10 per crore, each side
STAMP_RATE = 0.00015             # 0.015% on buy only
GST_RATE = 0.18                  # on brokerage + exchange + SEBI fees
DP_CHARGE_PER_SELL = 15.93       # Rs per scrip per sell day (incl. GST)
MAX_HOLD = 30
# Success exit: ARM_PCT arms the trail; the trail then sits TRAIL_PCT below
# the running peak (TRAIL_MODE "fixed"), or TRAIL_ATR_MULT x the stock's ATR%
# on the entry day (TRAIL_MODE "atr", floored at TRAIL_PCT). See
# research/exit_and_benchmark_2026-12/.
# Default since Dec 2026: 1.5x ATR trail, min 2% (beat the fixed 2% trail in
# 2022, 2023, 2024 and the 2026 holdout; ~+37% P&L, better P&L per rupee-day).
ARM_PCT = 7.0
TRAIL_MODE = "atr"
TRAIL_PCT = 2.0                  # fixed trail, and the floor of the ATR trail
TRAIL_ATR_MULT = 1.5
#
# EXIT_MODE (Dec 2026): "ratchet" is the live default; "legacy" is the
# intraday +7%-arms-a-trail exit above (kept so older research reproduces).
# RATCHET -- see research/exit_optimization_2026-12/ (stage 5):
#   * -10% stop, checked on the CLOSE (sold at that close), plus a -20%
#     intraday backstop order resting at the broker (fills at -20% or the open)
#   * nothing is sold at a target: the first time the HIGH reaches +15%, the
#     stop jumps to +9% (checked on the close) and a trail of 3x the stock's
#     entry-day ATR% (min 2%) below the highest CLOSE takes over
#   * time limit: 45 trading days if never armed, 60 once armed
# Rs 10L budget, 2022-07 -> 2026-12: avg +6.0%/trade (legacy +2.2%), +1.6%
# even without the best 5% of trades (legacy -0.0%), P&L Rs 21.8L (16.5L).
#
# 14 Dec 2026 (research/profit_lock_wf_2026-12/ and quality_per_trade_2026-12/):
# lock +8% (was +9%), trail 6x ATR (was 3x), hard stop -25% (was -10%),
# backstop -30% (was -20%). The 3x ATR trail sold runners between day ~20 and
# day 60; any lock from +6% to +9% scores the same within noise.
EXIT_MODE = "ratchet"
RATCHET_ARM_PCT = LR.RATCHET_ARM_PCT
RATCHET_LOCK_PCT = LR.RATCHET_LOCK_PCT
RATCHET_TRAIL_ATR = LR.RATCHET_TRAIL_ATR
RATCHET_TRAIL_MIN = LR.RATCHET_TRAIL_MIN
RATCHET_ATR_FALLBACK = LR.RATCHET_ATR_FALLBACK       # ATR% used if the entry day's ATR is missing
RATCHET_MAX_DAYS = LR.RATCHET_MAX_DAYS            # never reached +15%
RATCHET_WINNER_DAYS = LR.RATCHET_WINNER_DAYS         # reached +15%
# Winners are NOT sold at day 60 (Dec 2026, user's rule): a trade that has
# reached +15% switches at day 60 to a trail RATCHET_LONG_TRAIL_PCT below its
# highest close (checked on the close; the +9% lock still applies) and has no
# time limit. None = old behaviour (sell at day 60). Research stage 9: main
# book Rs 21.8L -> 23.0L, add-on book Rs 31.2L -> 38.0L (2022-07 -> 2026-12).
RATCHET_LONG_TRAIL_PCT = LR.RATCHET_LONG_TRAIL_PCT
HARD_STOP_PCT = LR.HARD_STOP_PCT             # checked on the close (was 10 before 14 Dec 2026)
BACKSTOP_PCT = LR.BACKSTOP_PCT              # resting intraday order (was 20 before 14 Dec 2026)
#
# ADD-ON BOOK (Dec 2026): adds to winners from a SEPARATE pot, outside the
# main budget. Each time an open position first CLOSES at +20% above its
# first entry price, and again at every further +5% (+25%, +30%, ...), another
# Rs 20k is bought at that close (not on a day locked at the upper circuit).
# Each add-on is sold together with its position (same day, same price).
# At most ADDON_POT_RS is open in add-ons at once; add-ons that don't fit are
# skipped (earliest first; same day: lower level, then stock name).
# Research (stage 8D, research/exit_optimization_2026-12/): from +20% every
# +5% with a Rs 10L pot made Rs 23.0L extra over 2022-07 -> 2026-12, avg
# +6.8% per add-on, positive every year even without the best 5% of add-ons.
#
# 14 Dec 2026 (research/quality_per_trade_2026-12/, follow-up 2): rungs start at
# +15% and stop after 4 (+15/+20/+25/+30%). The unlimited ladder from +20% made
# 93% of its profit from 10 parent trades (an add-on outside them averaged
# +1.7%); the capped ladder averages +6.7% outside them, positive every year.
# Add-ons are counted per LEG (a re-buy leg ladders from its own entry price).
ADDON_ENABLED = LR.ADDON_ENABLED
ADDON_START_PCT = LR.ADDON_START_PCT
ADDON_STEP_PCT = LR.ADDON_STEP_PCT
ADDON_MAX_RUNGS = LR.ADDON_MAX_RUNGS              # None = unlimited (pre-14-Dec behaviour)
ADDON_SIZE = LR.ADDON_SIZE
ADDON_POT_RS = LR.ADDON_POT_RS           # Rs 15L add-on pot (75 add-ons of Rs 20k)
ADDON_SKIP_LOCKED_UP = True
#
# Combined REBOUND is OFF, matching production (Combined.py REBOUND_ENABLED =
# False): in 2026 it did worse than random entries (-1.29% vs +0.84%/trade).
# Research scripts that reproduce older studies switch it back on.
COMBINED_REBOUND = False
#
# Smallcap REBOUND is OFF in the dry run (12 Dec 2026). Book backtest, add-ons
# included: 2022-07 -> 2026-12 total Rs 63.58L on vs 63.72L off (main book
# 23.91L -> 25.17L, add-ons 39.67L -> 38.55L); 2026 alone 7.43L -> 8.91L. It
# made money every year 2022-25 and lost only in 2026, so this is a judgment
# call, not a clear win. Smallcap.py still sends REBOUND alerts.
SMALLCAP_REBOUND = False
#
# Split artifacts: the price CSVs are appended daily and are NOT back-adjusted
# when a stock splits, so a split shows up as a fake one-day crash. Until the
# data is fixed, such stocks are quarantined: no fires from shortly before the
# artifact to a year after it (252-day indicators stay distorted that long),
# and they are dropped from the buy-and-hold basket of any view the artifact
# falls inside. Detected = a one-day close move beyond these limits on a bar
# that is NOT circuit-locked (real locked crashes like INDOTHAI are kept).
SPLIT_QUARANTINE = LR.SPLIT_QUARANTINE
SPLIT_DROP, SPLIT_JUMP = LR.SPLIT_DROP, LR.SPLIT_JUMP
SPLIT_AFTER_BARS = LR.SPLIT_AFTER_BARS
ARTIFACTS = []          # filled by collect_*(): dicts for the dashboard

EXIT_LABEL = {              # 3-bucket summary kept for older dashboards/research
    "trail_stop": "success",
    "profit_lock": "success",
    "long_trail": "success",
    "hard_stop_10pct": "failure_1",
    "backstop_20pct": "failure_1",
    "day30_time": "failure_2",
    "time_exit": "failure_2",
}
# Exit buckets shown on the dashboard, by how the trade actually ended
EXIT_BUCKETS = [
    ("long_trail", f"{RATCHET_LONG_TRAIL_PCT:g}% trail after day {RATCHET_WINNER_DAYS} (big winners)"),
    ("trail_stop", f"Trailing stop ({RATCHET_TRAIL_ATR:g}x ATR, ran past +{RATCHET_ARM_PCT:g}%)"),
    ("profit_lock", f"Profit lock (+{RATCHET_LOCK_PCT:g}% after reaching +{RATCHET_ARM_PCT:g}%)"),
    ("time_exit", f"Time limit ({RATCHET_MAX_DAYS}d, never reached +{RATCHET_ARM_PCT:g}%)"),
    ("day30_time", "30-day timeout (old exit)"),
    ("hard_stop_10pct", f"Stop loss (−{HARD_STOP_PCT:g}% on close)"),
    ("backstop_20pct", f"Backstop (−{BACKSTOP_PCT:g}% intraday)"),
    ("split_cutoff", "Closed before an unadjusted split (data issue)"),
]


def trail_pct_for(atr_pct):
    """Trail width (%) for a position, from the entry day's ATR%."""
    if EXIT_MODE == "ratchet":
        a = atr_pct if not np.isnan(atr_pct) else RATCHET_ATR_FALLBACK
        return max(RATCHET_TRAIL_MIN, RATCHET_TRAIL_ATR * a)
    if TRAIL_MODE == "atr" and not np.isnan(atr_pct):
        return max(TRAIL_PCT, TRAIL_ATR_MULT * atr_pct)
    return TRAIL_PCT


def max_days():
    return max(RATCHET_MAX_DAYS, RATCHET_WINNER_DAYS) if EXIT_MODE == "ratchet" else MAX_HOLD


def exit_rule_text():
    if EXIT_MODE == "ratchet":
        return (f"−{HARD_STOP_PCT:g}% stop checked on the close (−{BACKSTOP_PCT:g}% intraday backstop) · "
                f"at +{RATCHET_ARM_PCT:g}% the stop locks +{RATCHET_LOCK_PCT:g}% and a trail of "
                f"{RATCHET_TRAIL_ATR:g}x ATR below the highest close takes over · "
                f"max {RATCHET_MAX_DAYS} trading days if +{RATCHET_ARM_PCT:g}% is never reached · "
                + (f"winners are not sold at day {RATCHET_WINNER_DAYS}: from then a trail {RATCHET_LONG_TRAIL_PCT:g}% "
                   f"below the highest close, no time limit" if RATCHET_LONG_TRAIL_PCT is not None
                   else f"winners sold at day {RATCHET_WINNER_DAYS}"))
    trail = (f"a trail of {TRAIL_ATR_MULT:g}x ATR (min {TRAIL_PCT:g}%)" if TRAIL_MODE == "atr"
             else f"a {TRAIL_PCT:g}% trail")
    return f"+{ARM_PCT:g}% arms {trail} · −10% hard stop · {MAX_HOLD}-trading-day timeout"


def charges_rs(buy_value, sell_value):
    """Round-trip charges in Rs for one delivery trade."""
    if not CHARGES_ON:
        return 0.0
    fees = (EXCH_TXN_RATE + SEBI_FEE_RATE) * (buy_value + sell_value)
    return (STT_RATE * (buy_value + sell_value) + STAMP_RATE * buy_value + fees
            + 2 * BROKERAGE_PER_ORDER + GST_RATE * (fees + 2 * BROKERAGE_PER_ORDER)
            + DP_CHARGE_PER_SELL)


def _locked_down(o, h, l, c, j):
    return CIRCUIT_LOCKS and j > 0 and h[j] == l[j] and c[j] < c[j - 1]


def _locked_up(o, h, l, c, j):
    return CIRCUIT_LOCKS and j > 0 and h[j] == l[j] and c[j] > c[j - 1]


def simulate_ratchet(o, h, l, c, dates, entry_idx, entry_price, trail_pct):
    """Ratchet exit (EXIT_MODE "ratchet", see settings). Close-based stop/lock/
    trail sell at that day's close; the -20% backstop is a resting order (fills
    at its level, or the open on a gap). A lower-circuit-locked day can't sell:
    the exit waits for the next unlocked open. Returns the live open-position
    state if it can't resolve yet."""
    n = len(c)
    tw = trail_pct / 100
    stop = entry_price * (1 - HARD_STOP_PCT / 100)
    lock_lvl = entry_price * (1 + RATCHET_LOCK_PCT / 100)
    arm_lvl = entry_price * (1 + RATCHET_ARM_PCT / 100)
    backstop = entry_price * (1 - BACKSTOP_PCT / 100)
    armed, peak, pending, extended = False, entry_price, None, False
    k = 0
    while True:
        k += 1
        j = entry_idx + k
        if j >= n:
            last = n - 1
            return dict(status="open", days_held=last - entry_idx, mark_date=dates[last],
                        mark_price=c[last], trailing_active=armed, peak=peak,
                        stop_level=max(stop, peak * (1 - tw)) if armed else stop,
                        exit_blocked=pending is not None)
        locked = _locked_down(o, h, l, c, j)
        if pending is not None:
            if locked:
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=o[j],
                        exit_reason=pending, circuit_delayed=True)
        if l[j] <= backstop:
            if locked:
                pending = "backstop_20pct"
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j],
                        exit_price=min(backstop, o[j]) if GAP_AWARE_STOPS else backstop,
                        exit_reason="backstop_20pct", circuit_delayed=False)
        tlev = peak * (1 - tw) if armed else -np.inf
        if c[j] <= max(stop, tlev):
            reason = (("long_trail" if extended else "trail_stop") if tlev > stop else
                      "profit_lock" if stop > entry_price else "hard_stop_10pct")
            if locked:
                pending = reason
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j],
                        exit_reason=reason, circuit_delayed=False)
        if not armed and h[j] >= arm_lvl:
            armed, peak = True, c[j]
        elif armed and c[j] > peak:
            peak = c[j]
        if h[j] >= arm_lvl:
            stop = max(stop, lock_lvl)
        if extended:
            continue
        if armed and k >= RATCHET_WINNER_DAYS and RATCHET_LONG_TRAIL_PCT is not None:
            extended, tw = True, RATCHET_LONG_TRAIL_PCT / 100
            continue
        if k >= (RATCHET_WINNER_DAYS if armed else RATCHET_MAX_DAYS):
            if locked:
                pending = "time_exit"
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j],
                        exit_reason="time_exit", circuit_delayed=False)


def simulate_live(o, h, l, c, dates, entry_idx, entry_price, trail_pct=None):
    """Dispatches on EXIT_MODE; below is the LEGACY exit. User's exit rule: +7% arms a 2% trailing stop, else -10% hard stop,
    else 30-trading-day timeout -- with realistic fills (gap-through stops
    fill at the open; lower-circuit-locked days can't sell). Walks as far as
    data allows; if it can't resolve yet, returns the live open-position
    state instead."""
    if EXIT_MODE == "ratchet":
        return simulate_ratchet(o, h, l, c, dates, entry_idx, entry_price,
                                trail_pct if trail_pct is not None else trail_pct_for(np.nan))
    n = len(c)
    keep = 1 - (TRAIL_PCT if trail_pct is None else trail_pct) / 100
    armed, peak = False, entry_price
    stop_level = entry_price * 0.90
    pending = None                      # exit triggered but blocked by a circuit lock
    k = 0
    while True:
        k += 1
        j = entry_idx + k
        if j >= n:
            last = n - 1
            return dict(status="open", days_held=last - entry_idx, mark_date=dates[last],
                        mark_price=c[last], trailing_active=armed, peak=peak,
                        stop_level=stop_level, exit_blocked=pending is not None)
        locked = _locked_down(o, h, l, c, j)
        if pending is not None:
            if locked:
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=o[j],
                        exit_reason=pending, circuit_delayed=True)
        if l[j] <= stop_level:
            reason = "trail_stop" if armed else "hard_stop_10pct"
            if locked:
                pending = reason
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j],
                        exit_price=min(stop_level, o[j]) if GAP_AWARE_STOPS else stop_level,
                        exit_reason=reason,
                        circuit_delayed=False)
        if not armed:
            if h[j] >= entry_price * (1 + ARM_PCT / 100):
                armed, peak = True, h[j]
                stop_level = peak * keep
        elif h[j] > peak:
            peak = h[j]
            stop_level = peak * keep
        if k >= MAX_HOLD:
            if locked:
                pending = "day30_time"
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j],
                        exit_reason="day30_time", circuit_delayed=False)


def _dt(v):
    return pd.Timestamp(v).strftime("%Y-%m-%d")


def _load_csv(path):
    df = pd.read_csv(path)
    df["Date"] = pd.to_datetime(df["Date"], format="%d-%m-%Y", errors="coerce")
    df = df.dropna(subset=["Date", "Open", "High", "Low", "Close"]).reset_index(drop=True)
    return df


def _stock(universe, name, df, fired):
    o, h, l, c = (df[k].values.astype(float) for k in ("Open", "High", "Low", "Close"))
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.vstack([h - l, np.abs(h - pc), np.abs(l - pc)]), axis=0)
    atr_pct = pd.Series(tr).rolling(14).mean().values / c * 100
    # quarantine split artifacts (see SPLIT_* settings)
    ratio = c / pc
    bad = (np.where(((ratio < SPLIT_DROP) | (ratio > SPLIT_JUMP)) & (h != l))[0]
           if SPLIT_QUARANTINE else [])
    quar = np.zeros(len(c), bool)
    for j in bad:
        ARTIFACTS.append(dict(universe=universe, stock=name, date=_dt(df["Date"].iloc[j]),
                              ratio=round(float(pc[j] / c[j]), 2)))
        for i in range(max(0, j - MAX_HOLD - 10), min(len(c), j + SPLIT_AFTER_BARS + 1)):
            fired[i] = None
            quar[i] = True
    return dict(universe=universe, name=name, dates=df["Date"].values, o=o, h=h, l=l, c=c,
                atr_pct=atr_pct, fired=fired, quar=quar,
                artifact_dates=[pd.Timestamp(df["Date"].iloc[j]) for j in bad])


def collect_combined():
    """Per-bar fired signal for every Combined stock (ENTRY_SIGNALS, then
    REBOUND if switched on; first match wins). Position-independent: the book decides what's taken."""
    ARTIFACTS[:] = [a for a in ARTIFACTS if a["universe"] != "combined"]
    stocks, stock_series = [], {}
    for name, cfg in C.STOCKS.items():
        path = os.path.join(REPO, cfg["csv_path"])
        if not os.path.exists(path):
            continue
        df = _load_csv(path)
        if len(df) < LR.MIN_HISTORY_BARS:
            continue
        stock_series[name] = (df["Date"].values, df["Close"].values.astype(float))
        ind = C.compute_indicators(df)
        sigs = cfg.get("Signals", "BOTH")
        allow_rev, allow_mom = sigs in ("REV", "BOTH"), sigs in ("MOM", "BOTH")
        fired = [None] * len(df)
        take_rev, take_mom, take_surge = ("REV" in ENTRY_SIGNALS, "MOM" in ENTRY_SIGNALS, "SURGE" in ENTRY_SIGNALS)
        for i in range(252, len(df)):
            if take_rev and allow_rev and C.check_rev(ind, i):
                fired[i] = "REV"
            elif take_surge and C.check_surge(ind, i):
                fired[i] = "SURGE"
            elif take_mom and allow_mom and C.check_mom(ind, i):
                fired[i] = "MOM"
            elif COMBINED_REBOUND:
                reb, _p = C.check_rebound(ind, i)
                # Combined.py's own REBOUND_ENABLED gate returns False always --
                # bypass it here on purpose, see module docstring.
                if not reb and C.REBOUND_ENABLED is False:
                    if (ind["dd_20d"][i] <= C.REBOUND_TRIGGER_DD20
                            and not np.isnan(ind["dd_20d"][i])):
                        p = C.rebound_probability(ind, i)
                        if not np.isnan(p) and p >= C.REBOUND_THRESHOLD:
                            fired[i] = "REBOUND"
                elif reb:
                    fired[i] = "REBOUND"
        stocks.append(_stock("combined", name, df, fired))
    return stocks, stock_series


def collect_smallcap():
    ARTIFACTS[:] = [a for a in ARTIFACTS if a["universe"] != "smallcap"]
    stocks, stock_series = [], {}
    for name, cfg in S.load_universe().items():
        if name in S.EXCLUDE:
            continue
        path = cfg["csv_path"] if os.path.isabs(cfg["csv_path"]) else os.path.join(REPO, cfg["csv_path"])
        if not os.path.exists(path):
            continue
        df = _load_csv(path)
        ok, _reason = S.data_quality_ok(df)
        if not ok or len(df) < LR.MIN_HISTORY_BARS:
            continue
        stock_series[name] = (df["Date"].values, df["Close"].values.astype(float))
        F = S.compute_indicators(df)
        fired = [None] * len(df)
        take_rev, take_mom, take_surge = ("REV" in ENTRY_SIGNALS, "MOM" in ENTRY_SIGNALS, "SURGE" in ENTRY_SIGNALS)
        for i in range(252, len(df)):
            if take_rev and S.check_rev(F, i):
                fired[i] = "REV"
            elif take_surge and S.check_surge(F, i):
                fired[i] = "SURGE"
            elif take_mom and S.check_mom(F, i):
                fired[i] = "MOM"
            elif SMALLCAP_REBOUND:
                # check_rebound returns (bool, prob): unpack, never test the tuple
                reb, _p = S.check_rebound(F, i)
                if reb:
                    fired[i] = "REBOUND"
        stocks.append(_stock("smallcap", name, df, fired))
    return stocks, stock_series


_SIG_RANK = {"REV": 0, "MOM": 1, "REBOUND": 2, "SURGE": 3}


def _rank(cands, priority):
    """Order same-day candidates when the book can't take them all."""
    if priority == "mom_first":         # MOM > SURGE > REV > REBOUND, Combined first, then name
        order = {"MOM": 0, "SURGE": 1, "REV": 2, "REBOUND": 3}
        key = lambda x: (order[x["signal"]], x["universe"] != "combined", x["name"])
    elif priority == "signal":          # REV > MOM > REBOUND, Combined first, then name
        key = lambda x: (_SIG_RANK[x["signal"]], x["universe"] != "combined", x["name"])
    elif priority == "combined_first":
        key = lambda x: (x["universe"] != "combined", _SIG_RANK[x["signal"]], x["name"])
    elif priority == "deepest_drop":    # most negative 5-day return first
        key = lambda x: (x["ret5"], x["name"])
    elif priority == "strongest_up":    # most positive 5-day return first
        key = lambda x: (-x["ret5"], x["name"])
    elif priority == "alpha":
        key = lambda x: (x["name"],)
    else:
        raise ValueError(priority)
    return sorted(cands, key=key)


def _cut_at_split(s, entry_idx, res):
    """A position still open when its stock's split artifact appears (the CSV
    price drops/jumps because history wasn't re-adjusted) is closed at the last
    clean close before it, reason 'split_cutoff', instead of booking a fake
    crash. Matters now that big winners can be held past day 60."""
    for d in s.get("artifact_dates", []):
        a = int(np.searchsorted(s["dates"], np.datetime64(d)))
        if a <= entry_idx:
            continue
        end = (int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(res["exit_date"]))))
               if res["status"] == "closed" else len(s["c"]))
        if end >= a:
            return dict(status="closed", exit_day=a - 1 - entry_idx, exit_date=s["dates"][a - 1],
                        exit_price=s["c"][a - 1], exit_reason="split_cutoff", circuit_delayed=False)
        break
    return res


def _leg_record(s, deal_id, leg_no, signal, fire_date, entry_idx, entry_price, res):
    """One position (leg) as the old engine reported a trade."""
    base = dict(universe=s["universe"], stock=s["name"], signal=signal, fire_date=pd.Timestamp(fire_date),
                deal_id=deal_id, leg=leg_no, entry_date=pd.Timestamp(s["dates"][entry_idx]), entry_price=entry_price)
    if res["status"] == "closed":
        gross_pct = (res["exit_price"] / entry_price - 1) * 100
        sell_value = TRADE_SIZE * res["exit_price"] / entry_price
        ch = charges_rs(TRADE_SIZE, sell_value)
        pnl = sell_value - TRADE_SIZE - ch
        return dict(base, status="closed", exit_date=pd.Timestamp(res["exit_date"]), exit_day=res["exit_day"],
                    exit_reason=res["exit_reason"], exit_price=res["exit_price"],
                    circuit_delayed=res["circuit_delayed"], gross_ret_pct=gross_pct, charges_rs=ch,
                    ret_pct=pnl / TRADE_SIZE * 100, pnl_rs=pnl)
    mark_value = TRADE_SIZE * res["mark_price"] / entry_price
    ch = charges_rs(TRADE_SIZE, mark_value)          # estimated round trip
    upnl = mark_value - TRADE_SIZE - ch
    return dict(base, status="open", days_held=res["days_held"], mark_date=res["mark_date"],
                mark_price=res["mark_price"], charges_rs=ch,
                unrealized_pct=upnl / TRADE_SIZE * 100, unrealized_pnl_rs=upnl,
                trailing_active=res["trailing_active"], peak=res["peak"],
                stop_level=res["stop_level"], exit_blocked=res["exit_blocked"])


def _deal_from_legs(legs, watching):
    """Merge a deal's legs (each Rs TRADE_SIZE, in order) into one record with
    the old trade fields, so everything downstream works per DEAL:
    ret_pct / pnl_rs = sum over legs on Rs TRADE_SIZE; entry = first leg;
    exit = last leg; exit_day = trading days actually held (sum over legs)."""
    first, last = legs[0], legs[-1]
    closed_legs = [x for x in legs if x["status"] == "closed"]
    realized = sum(x["pnl_rs"] for x in closed_legs)
    leg_view = [dict(leg=x["leg"], entry_date=x["entry_date"], entry_price=x["entry_price"], status=x["status"],
                     exit_date=x.get("exit_date"), exit_price=x.get("exit_price"), exit_reason=x.get("exit_reason"),
                     ret_pct=x.get("ret_pct", x.get("unrealized_pct")), trail_pct=x.get("trail_pct"),
                     days=x.get("exit_day", x.get("days_held")))
                for x in legs]
    base = dict(universe=first["universe"], stock=first["stock"], signal=first["signal"],
                fire_date=first["fire_date"], deal_id=first["deal_id"], entry_date=first["entry_date"],
                entry_price=first["entry_price"], legs=leg_view, n_legs=len(legs),
                rebought=len(legs) > 1, _legs=legs)
    if last["status"] == "closed":
        gross = sum((x["exit_price"] / x["entry_price"] - 1) * 100 for x in legs)
        ch = sum(x["charges_rs"] for x in legs)
        return dict(base, status="closed", exit_date=last["exit_date"], exit_price=last["exit_price"],
                    exit_reason=last["exit_reason"], exit_day=sum(x["exit_day"] for x in legs),
                    circuit_delayed=any(x["circuit_delayed"] for x in legs), gross_ret_pct=gross,
                    charges_rs=ch, ret_pct=realized / TRADE_SIZE * 100, pnl_rs=realized,
                    reentry_watch=watching)
    upnl = realized + last["unrealized_pnl_rs"]
    return dict(base, status="open", days_held=sum(x["exit_day"] for x in closed_legs) + last["days_held"],
                mark_date=last["mark_date"], mark_price=last["mark_price"],
                charges_rs=sum(x["charges_rs"] for x in legs),
                unrealized_pct=upnl / TRADE_SIZE * 100, unrealized_pnl_rs=upnl,
                trailing_active=last["trailing_active"], peak=last["peak"], stop_level=last["stop_level"],
                exit_blocked=last["exit_blocked"], leg_entry_price=last["entry_price"],
                leg_entry_date=last["entry_date"])


def run_book(stocks, start_date=None, max_open="default", priority=None, entry_mode=None):
    """One shared book across all universes, walked trading day by trading day.
    Each position (leg) is resolved by simulate_live when it is opened; a slot
    is busy from its entry close until its exit day. After a losing exit
    (REENTRY_AFTER) the stock is watched for REENTRY_DAYS bars and re-bought
    at the first close above the sale price (same deal), before that day's new
    fires are ranked. Returns (closed_deals, open_deals, pending_entries,
    skipped); every deal carries its legs (deal["_legs"])."""
    start_date = START_DATE if start_date is None else pd.Timestamp(start_date)
    max_open = MAX_OPEN_POSITIONS if max_open == "default" else max_open   # None = no cap
    priority = priority or PRIORITY
    entry_mode = entry_mode or ENTRY_MODE

    by_date, all_dates = defaultdict(list), set()
    pos_of = {}
    for s in stocks:
        start_i = int(np.searchsorted(s["dates"], np.datetime64(start_date)))
        pos_of[(s["universe"], s["name"])] = {d: k for k, d in enumerate(s["dates"])}
        for i in range(max(252, start_i), len(s["c"])):
            all_dates.add(s["dates"][i])
            if s["fired"][i] is not None:
                ret5 = s["c"][i] / s["c"][i - 5] * 100 - 100 if i >= 5 else 0.0
                by_date[s["dates"][i]].append(dict(stock=s, i=i, signal=s["fired"][i],
                                                   universe=s["universe"], name=s["name"], ret5=ret5))

    legs_by_deal = defaultdict(list)
    deal_meta = {}
    pending, skipped = [], []
    busy_until = {}        # (universe, name) -> last busy date (inclusive); None = still open
    active = []            # exit dates of legs occupying a slot (None = open)
    watch = {}             # (universe, name) -> dict(deal, sell_px, x_idx, until_idx, stock)
    next_deal = [0]

    def open_leg(s, entry_idx, entry_price, deal_id, signal, fire_date):
        res = simulate_live(s["o"], s["h"], s["l"], s["c"], s["dates"], entry_idx, entry_price,
                            trail_pct=trail_pct_for(s["atr_pct"][entry_idx]))
        res = _cut_at_split(s, entry_idx, res)
        leg_no = len(legs_by_deal[deal_id]) + 1
        rec = _leg_record(s, deal_id, leg_no, signal, fire_date, entry_idx, entry_price, res)
        legs_by_deal[deal_id].append(rec)
        key = (s["universe"], s["name"])
        if res["status"] == "closed":
            busy_until[key] = pd.Timestamp(res["exit_date"]).to_datetime64()
            active.append(busy_until[key])
            if (REENTRY_ENABLED and res["exit_reason"] in REENTRY_AFTER
                    and deal_meta[deal_id]["rebuys"] < REENTRY_MAX):
                x = entry_idx + res["exit_day"]
                watch[key] = dict(deal=deal_id, sell_px=res["exit_price"], x_idx=x,
                                  until_idx=x + REENTRY_DAYS, stock=s)
        else:
            busy_until[key] = None
            active.append(None)

    for d in sorted(all_dates):
        active = [x for x in active if x is None or x > d]
        # 1) re-entry watches (same deal), before new fires
        for key in list(watch):
            w = watch[key]; s = w["stock"]
            j = pos_of[key].get(d)
            if j is None or j <= w["x_idx"]:
                continue
            if j > w["until_idx"] or busy_until.get(key, 0) is None:
                del watch[key]
                continue
            c = s["c"]
            if (c[j] > w["sell_px"] * (1 + REENTRY_ABOVE_PCT / 100) and not s["quar"][j]
                    and not _locked_up(s["o"], s["h"], s["l"], c, j)):
                if max_open is not None and len(active) >= max_open:
                    continue                        # no slot today: keep watching
                del watch[key]
                deal_meta[w["deal"]]["rebuys"] += 1
                m = deal_meta[w["deal"]]
                open_leg(s, j, c[j], w["deal"], m["signal"], m["fire_date"])
        # 2) new fires
        eligible = []
        for cand in by_date.get(d, []):
            key = (cand["universe"], cand["name"])
            if key in busy_until and (busy_until[key] is None or busy_until[key] >= d):
                continue
            eligible.append(cand)
        for cand in _rank(eligible, priority):
            s, i = cand["stock"], cand["i"]
            base = dict(universe=s["universe"], stock=s["name"], signal=cand["signal"],
                        fire_date=pd.Timestamp(d))
            if max_open is not None and len(active) >= max_open:
                skipped.append(dict(base, reason="book_full"))
                continue
            entry_idx = i if entry_mode == "close" else i + 1
            if entry_idx >= len(s["c"]):
                pending.append(base)                    # next_open, no next bar yet
                continue
            if _locked_up(s["o"], s["h"], s["l"], s["c"], entry_idx):
                skipped.append(dict(base, reason="upper_circuit"))
                continue
            entry_price = s["c"][entry_idx] if entry_mode == "close" else s["o"][entry_idx]
            if not entry_price > 0:
                continue
            key = (s["universe"], s["name"])
            watch.pop(key, None)                        # a fresh fire starts a new deal
            next_deal[0] += 1
            deal_meta[next_deal[0]] = dict(rebuys=0, signal=cand["signal"], fire_date=pd.Timestamp(d))
            open_leg(s, entry_idx, entry_price, next_deal[0], cand["signal"], pd.Timestamp(d))

    watching = {w["deal"] for w in watch.values()}
    closed, openp = [], []
    for deal_id in sorted(legs_by_deal):
        dl = _deal_from_legs(legs_by_deal[deal_id], deal_id in watching)
        (closed if dl["status"] == "closed" else openp).append(dl)
    return closed, openp, pending, skipped


def all_legs(closed, openp):
    """Flatten deals back into their legs (positions), in entry order."""
    out = [x for d in closed + openp for x in d.get("_legs", [d])]
    return sorted(out, key=lambda x: (pd.Timestamp(x["entry_date"]), x["stock"]))


def ratchet_stop_path(s, entry_idx, end_idx, entry_price, trail_pct):
    """Display only (dashboard trade charts): the level each day's CLOSE was
    judged against under the ratchet exit, entry_idx..end_idx inclusive (the
    entry day shows the starting -10% stop). Mirrors simulate_ratchet's
    stop/lock/trail updates; the -20% intraday backstop is separate."""
    h, c = s["h"], s["c"]
    tw = trail_pct / 100
    stop = entry_price * (1 - HARD_STOP_PCT / 100)
    lock_lvl = entry_price * (1 + RATCHET_LOCK_PCT / 100)
    arm_lvl = entry_price * (1 + RATCHET_ARM_PCT / 100)
    armed, peak, extended = False, entry_price, False
    out = [stop]
    for k, j in enumerate(range(entry_idx + 1, end_idx + 1), 1):
        out.append(max(stop, peak * (1 - tw)) if armed else stop)
        if not armed and h[j] >= arm_lvl:
            armed, peak = True, c[j]
        elif armed and c[j] > peak:
            peak = c[j]
        if h[j] >= arm_lvl:
            stop = max(stop, lock_lvl)
        if (not extended and armed and k >= RATCHET_WINNER_DAYS
                and RATCHET_LONG_TRAIL_PCT is not None):
            extended, tw = True, RATCHET_LONG_TRAIL_PCT / 100
    return out


def attach_chart_info(stocks, closed, openp):
    """Adds trail_pct and stop_path to each deal for the dashboard's
    click-a-trade candlestick chart. stop_path runs from the deal's first
    entry day to its last exit (or the latest bar); days between a sale and a
    re-buy are None. Doesn't change any result."""
    by_key = {(s["universe"], s["name"]): s for s in stocks}
    for t, is_open in [(t, False) for t in closed] + [(t, True) for t in openp]:
        s = by_key[(t["universe"], t["stock"])]
        e0 = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(t["entry_date"]))))
        fire = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(t["fire_date"]))))
        t["trail_pct"] = trail_pct_for(s["atr_pct"][fire])
        legs = t.get("_legs", [t])
        last_end = e0
        paths = []
        for lg in legs:
            e = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(lg["entry_date"]))))
            end = len(s["c"]) - 1 if lg["status"] == "open" else int(np.searchsorted(
                s["dates"], np.datetime64(pd.Timestamp(lg["exit_date"]))))
            tp = trail_pct_for(s["atr_pct"][e])
            lg["trail_pct"] = tp
            paths.append((e, end, ratchet_stop_path(s, e, end, lg["entry_price"], tp) if EXIT_MODE == "ratchet" else None))
            last_end = max(last_end, end)
        for lv, lg in zip(t.get("legs", []), legs):
            lv["trail_pct"] = lg["trail_pct"]
        if EXIT_MODE != "ratchet":
            t["stop_path"] = None
            continue
        sp = [None] * (last_end - e0 + 1)
        for e, end, path in paths:
            for k, v in enumerate(path):
                sp[e - e0 + k] = round(float(v), 2)
        t["stop_path"] = sp


def _sig4(x):
    """4 significant figures (finer than a chart pixel), as int when whole."""
    x = float(x)
    if not np.isfinite(x) or x == 0:
        return 0
    v = float(f"{x:.4g}")
    return int(v) if v == int(v) else v


def chart_prices(stocks, views, pad_bars=25):
    """OHLC for every stock with a deal in any view, from pad_bars before its
    first entry to the latest bar: {"universe:NAME": {d, o, h, l, c}}."""
    first = {}
    for v in views.values():
        for t in v["total"]["deals"]:
            k = (t["universe"], t["stock"])
            first[k] = min(first.get(k, t["entry_date"]), t["entry_date"])
    out = {}
    for s in stocks:
        k = (s["universe"], s["name"])
        if k not in first:
            continue
        a = max(0, int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(first[k])))) - pad_bars)
        r = lambda arr: [_sig4(x) for x in arr[a:]]
        ds = pd.DatetimeIndex(s["dates"][a:])
        # compact: first date + day gaps (the dashboard rebuilds the date list)
        out[f"{k[0]}:{k[1]}"] = dict(d0=ds[0].strftime("%Y-%m-%d"),
                                     dd=[int(x) for x in np.diff(ds.values).astype("timedelta64[D]").astype(int)],
                                     o=r(s["o"]), h=r(s["h"]), l=r(s["l"]), c=r(s["c"]))
    return out


def run_all(start_date=None, **kw):
    """Collect both universes and run the shared book. Returns
    (closed, open, pending, skipped, combined_series, smallcap_series)."""
    c_stocks, c_series = collect_combined()
    s_stocks, s_series = collect_smallcap()
    closed, openp, pending, skipped = run_book(c_stocks + s_stocks, start_date=start_date, **kw)
    return closed, openp, pending, skipped, c_series, s_series


def run_addons(stocks, closed, openp):
    """Add-on book for one main book's positions (see ADD-ON BOOK settings).
    Returns (closed_addons, open_addons, skipped) -- skipped = list of the
    add-ons not bought because the pot was full (buy_date, universe, stock)."""
    if not ADDON_ENABLED:
        return [], [], 0
    by_key = {(s["universe"], s["name"]): s for s in stocks}
    events = []
    # one ladder per LEG (a re-buy leg ladders from its own entry price);
    # rungs at ADDON_START_PCT, +ADDON_STEP_PCT, ... (at most ADDON_MAX_RUNGS)
    for pos in all_legs(closed, openp):
        is_open = pos["status"] == "open"
        s = by_key[(pos["universe"], pos["stock"])]
        c = s["c"]
        e = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(pos["entry_date"]))))
        end = len(c) if is_open else int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(pos["exit_date"]))))
        entry, n = pos["entry_price"], 0
        level = ADDON_START_PCT
        for j in range(e + 1, end):
            if ADDON_SKIP_LOCKED_UP and _locked_up(s["o"], s["h"], s["l"], c, j):
                continue
            while (c[j] >= entry * (1 + level / 100)
                   and (ADDON_MAX_RUNGS is None or n < ADDON_MAX_RUNGS)):
                events.append((pd.Timestamp(s["dates"][j]), level, pos["stock"], c[j], pos, is_open, s))
                level += ADDON_STEP_PCT
                n += 1
    events.sort(key=lambda x: (x[0], x[1], x[2]))
    deal_entry_of = {(d["stock"], d.get("deal_id")): d["entry_date"] for d in closed + openp}
    slots = int(ADDON_POT_RS // ADDON_SIZE)
    active, a_closed, a_open, skipped = [], [], [], []
    for buy_date, level, _name, buy_px, pos, is_open, s in events:
        active = [x for x in active if x is None or x > buy_date]
        if len(active) >= slots:
            skipped.append(dict(buy_date=buy_date, universe=pos["universe"], stock=pos["stock"]))
            continue
        deal_entry = deal_entry_of.get((pos["stock"], pos.get("deal_id")), pos["entry_date"])
        base = dict(universe=pos["universe"], stock=pos["stock"], signal=pos["signal"],
                    level_pct=level, parent_entry_date=pd.Timestamp(pos["entry_date"]),
                    deal_entry_date=pd.Timestamp(deal_entry),
                    parent_entry_price=pos["entry_price"], buy_date=buy_date, buy_price=buy_px)
        if is_open:
            mark = s["c"][-1]
            mv = ADDON_SIZE * mark / buy_px
            ch = charges_rs(ADDON_SIZE, mv)
            a_open.append(dict(base, mark_date=pd.Timestamp(s["dates"][-1]), mark_price=mark, charges_rs=ch,
                               unrealized_pct=(mv - ADDON_SIZE - ch) / ADDON_SIZE * 100,
                               unrealized_pnl_rs=mv - ADDON_SIZE - ch))
            active.append(None)
        else:
            sv = ADDON_SIZE * pos["exit_price"] / buy_px
            ch = charges_rs(ADDON_SIZE, sv)
            pnl = sv - ADDON_SIZE - ch
            a_closed.append(dict(base, exit_date=pd.Timestamp(pos["exit_date"]), exit_price=pos["exit_price"],
                                 exit_reason=pos["exit_reason"], charges_rs=ch,
                                 ret_pct=pnl / ADDON_SIZE * 100, pnl_rs=pnl))
            active.append(pd.Timestamp(pos["exit_date"]))
    return a_closed, a_open, skipped


def addon_block(a_closed, a_open, n_skipped, main_realized, main_unrealized):
    rets = sorted((t["ret_pct"] for t in a_closed), reverse=True)
    k = max(1, int(round(len(rets) * 0.05))) if rets else 0
    realized = sum(t["pnl_rs"] for t in a_closed)
    unrealized = sum(t["unrealized_pnl_rs"] for t in a_open)
    by_level = defaultdict(list)
    for t in a_closed:
        by_level[t["level_pct"]].append(t["ret_pct"])
    rows = []
    for t in a_closed:
        r = {k2: _native(v) for k2, v in t.items()}
        r.update(status="closed", return_pct=r["ret_pct"], pnl=r["pnl_rs"])
        rows.append(r)
    for t in a_open:
        r = {k2: _native(v) for k2, v in t.items()}
        r.update(status="open", return_pct=r["unrealized_pct"], pnl=r["unrealized_pnl_rs"], exit_reason="open")
        rows.append(r)
    for r in rows:
        for f in ("parent_entry_date", "deal_entry_date", "buy_date", "exit_date", "mark_date"):
            if r.get(f) is not None:
                r[f] = _dt(r[f])
    rows.sort(key=lambda r: r["buy_date"])
    return dict(
        summary=dict(
            closed=len(a_closed), open=len(a_open), skipped_pot_full=n_skipped,
            pot_rs=ADDON_POT_RS, in_use_now_rs=len(a_open) * ADDON_SIZE,
            realized_pnl_rs=round(realized, 2), unrealized_pnl_rs=round(unrealized, 2),
            total_pnl_rs=round(realized + unrealized, 2),
            avg_return_pct=round(float(np.mean(rets)), 2) if rets else None,
            median_return_pct=round(float(statistics.median(rets)), 2) if rets else None,
            avg_ex_top5_pct=round(float(np.mean(rets[k:])), 2) if len(rets) > k else None,
            win_rate_pct=round(sum(1 for x in rets if x > 0) / len(rets) * 100, 1) if rets else None,
            charges_paid_rs=round(sum(t["charges_rs"] for t in a_closed), 2),
            combined_total_pnl_rs=round(main_realized + main_unrealized + realized + unrealized, 2),
            by_level=[dict(level_pct=_native(lv), n=len(v), avg_pct=round(float(np.mean(v)), 2),
                           win_pct=round(sum(1 for x in v if x > 0) / len(v) * 100, 1))
                      for lv, v in sorted(by_level.items())],
        ),
        deals=rows,
    )


def _native(v):
    if isinstance(v, (np.floating,)):
        return None if np.isnan(v) else float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, float) and np.isnan(v):
        return None
    return v


def records(trades, date_fields):
    out = []
    for t in trades:
        r = dict(t)
        for f in date_fields:
            if f in r:
                r[f] = _dt(r[f])
        for k, v in r.items():
            r[k] = _native(v)
        out.append(r)
    return out


def deal_records(closed, openp):
    """Unified open+closed list, one row per deal, with a status column and
    display-friendly aliases (return_pct / pnl / hold_days / exit_reason) so
    the dashboard can render both kinds in one table."""
    def legs_view(r):
        r.pop("_legs", None)
        r["legs"] = [{k: (_dt(v) if k in ("entry_date", "exit_date") and v is not None else _native(v))
                      for k, v in lg.items()} for lg in r.get("legs", [])]
        for f in ("leg_entry_date",):
            if r.get(f) is not None:
                r[f] = _dt(r[f])
    out = []
    for t in closed:
        r = dict(t)
        legs_view(r)
        r["status"] = "closed"
        r["return_pct"] = r["ret_pct"]
        r["pnl"] = r["pnl_rs"]
        r["hold_days"] = r["exit_day"]
        r["fire_date"] = _dt(r["fire_date"])
        r["entry_date"] = _dt(r["entry_date"])
        r["exit_date"] = _dt(r["exit_date"])
        for k, v in list(r.items()):
            r[k] = _native(v)
        out.append(r)
    for t in openp:
        r = dict(t)
        legs_view(r)
        r["status"] = "open"
        r["return_pct"] = r["unrealized_pct"]
        r["pnl"] = r["unrealized_pnl_rs"]
        r["hold_days"] = r["days_held"]
        r["exit_reason"] = "open"
        r["fire_date"] = _dt(r["fire_date"])
        r["entry_date"] = _dt(r["entry_date"])
        r["mark_date"] = _dt(r["mark_date"])
        for k, v in list(r.items()):
            r[k] = _native(v)
        out.append(r)
    out.sort(key=lambda r: r["entry_date"])
    return out


def equity_curve(closed):
    if not closed:
        return []
    by_day = defaultdict(float)
    for t in closed:
        by_day[_dt(t["exit_date"])] += t["pnl_rs"]
    days = sorted(by_day)
    cum, out = 0.0, []
    for d in days:
        cum += by_day[d]
        out.append(dict(exit_date=d, cum_pnl=round(cum, 0)))
    return out


def avg_capital_deployed_rs(closed, openp, start_date, end_date):
    """Time-weighted average number of concurrently-open positions * trade
    size, over calendar days from start_date to end_date. Same calendar-day
    approximation used earlier this session for peak-capital estimates --
    not an exact daily ledger, but a fair ballpark for CAGR's capital base."""
    if not closed and not openp:
        return 0.0
    start, end = pd.Timestamp(start_date), pd.Timestamp(end_date)
    if end <= start:
        return 0.0
    delta = defaultdict(int)
    for t in all_legs(closed, openp):          # legs: a re-entry gap holds no capital
        delta[pd.Timestamp(t["entry_date"])] += 1
        if t["status"] == "closed":
            delta[pd.Timestamp(t["exit_date"])] -= 1
    events = sorted(delta.items())
    days = pd.date_range(start, end, freq="D")
    running, ei, total = 0, 0, 0
    for d in days:
        while ei < len(events) and events[ei][0] <= d:
            running += events[ei][1]
            ei += 1
        total += running
    return (total / len(days)) * TRADE_SIZE if len(days) else 0.0


def monthly_series(closed, avg_cap_rs):
    """Month-wise realized P&L and trade count, plus a running cumulative
    return (%) on the average capital this book has kept deployed."""
    if not closed:
        return []
    by_month = defaultdict(lambda: [0.0, 0])
    for t in closed:
        m = pd.Timestamp(t["exit_date"]).strftime("%Y-%m")
        by_month[m][0] += t["pnl_rs"]
        by_month[m][1] += 1
    months = sorted(by_month)
    cum = 0.0
    out = []
    for m in months:
        pnl, n = by_month[m]
        cum += pnl
        cum_return_pct = (cum / avg_cap_rs * 100) if avg_cap_rs > 0 else None
        out.append(dict(month=m, pnl_rs=round(pnl, 0), trades=n,
                         cum_pnl_rs=round(cum, 0),
                         cum_return_pct=(round(cum_return_pct, 2) if cum_return_pct is not None else None)))
    return out


def baseline_basket(stock_series, start_date, end_date):
    """Equal-weighted buy-and-hold of every stock in the universe, anchored
    at the first available close on/after start_date (or, if none exists yet
    -- a fresh-start book with no new bar since go-live -- anchored at the
    latest close, which correctly reports 0% until new data arrives)."""
    start_date = pd.Timestamp(start_date)
    monthly_cols = {}
    final_pct = {}
    for name, (dates, closes) in stock_series.items():
        s = pd.Series(closes, index=pd.DatetimeIndex(dates))
        s = s[~s.index.duplicated(keep="last")].sort_index()
        s = s[s.index <= pd.Timestamp(end_date)]
        if s.empty:
            continue
        on_or_after = s[s.index >= start_date]
        if len(on_or_after):
            anchor_val, anchor_idx = float(on_or_after.iloc[0]), on_or_after.index[0]
        else:
            anchor_val, anchor_idx = float(s.iloc[-1]), s.index[-1]
        if anchor_val <= 0:
            continue
        final_pct[name] = (float(s.iloc[-1]) / anchor_val - 1) * 100
        monthly = s.resample("ME").last().ffill()
        pct = (monthly / anchor_val - 1) * 100
        pct = pct[pct.index >= anchor_idx]
        if len(pct):
            monthly_cols[name] = pct

    n_stocks = len(final_pct)
    if n_stocks == 0:
        return dict(stocks_used=0, total_return_pct=None, cagr_pct=None, monthly=[])

    total_return_pct = float(np.mean(list(final_pct.values())))
    days_elapsed = max(1, (pd.Timestamp(end_date) - start_date).days)
    cagr_pct = ((1 + total_return_pct / 100) ** (365.0 / days_elapsed) - 1) * 100

    monthly_out = []
    if monthly_cols:
        wide = pd.concat(monthly_cols, axis=1)
        basket = wide.mean(axis=1, skipna=True)
        monthly_out = [dict(month=idx.strftime("%Y-%m"), basket_return_pct=round(float(v), 3))
                        for idx, v in basket.items() if not np.isnan(v)]

    return dict(stocks_used=n_stocks, total_return_pct=round(total_return_pct, 2),
                cagr_pct=round(cagr_pct, 2), monthly=monthly_out)


def signal_breakdown(closed):
    out = []
    for sig in ("MOM", "SURGE", "REV", "REBOUND"):
        trades = [t for t in closed if t["signal"] == sig]
        n = len(trades)
        if n == 0:
            continue
        wins = sum(1 for t in trades if t["ret_pct"] > 0)
        out.append(dict(signal=sig, n=n, win_rate_pct=round(wins / n * 100, 2),
                         avg_return_pct=round(float(np.mean([t["ret_pct"] for t in trades])), 2),
                         total_pnl_rs=round(sum(t["pnl_rs"] for t in trades), 2)))
    return out


def build_summary(closed, openp, start_date, end_date, pending=(), skipped=()):
    n_closed, n_open = len(closed), len(openp)
    realized = sum(t["pnl_rs"] for t in closed)
    unrealized = sum(t["unrealized_pnl_rs"] for t in openp)
    total_pnl = realized + unrealized

    returns = [t["ret_pct"] for t in closed]
    hold_days = [t["exit_day"] for t in closed]
    win = (sum(1 for r in returns if r > 0) / n_closed * 100) if n_closed else 0.0

    bucket_n = defaultdict(int)
    for t in closed:
        bucket_n[EXIT_LABEL.get(t["exit_reason"], t["exit_reason"])] += 1

    avg_cap = avg_capital_deployed_rs(closed, openp, start_date, end_date)
    days_elapsed = max(1, (pd.Timestamp(end_date) - pd.Timestamp(start_date)).days)
    if avg_cap > 0:
        frac = max(total_pnl / avg_cap, -0.99)
        cagr_pct = ((1 + frac) ** (365.0 / days_elapsed) - 1) * 100
    else:
        cagr_pct = None

    return dict(
        trades_closed=n_closed, trades_open=n_open,
        open_stock_names=sorted({t["stock"] for t in openp}),
        win_rate_pct=round(win, 2),
        realized_pnl_rs=round(realized, 2), unrealized_pnl_rs=round(unrealized, 2),
        total_pnl_rs=round(total_pnl, 2),
        capital_deployed_now_rs=n_open * TRADE_SIZE,
        capital_deployed_all_time_rs=len(all_legs(list(closed), list(openp))) * TRADE_SIZE,
        n_legs=len(all_legs(list(closed), list(openp))),
        n_rebought=sum(1 for t in list(closed) + list(openp) if t.get("rebought")),
        rebought_avg_ret_pct=(round(float(np.mean([t["ret_pct"] for t in closed if t.get("rebought")])), 2)
                              if any(t.get("rebought") for t in closed) else None),
        n_in_reentry_watch=sum(1 for t in closed if t.get("reentry_watch")),
        avg_ex_top5_pct=(round(float(np.mean(sorted(returns, reverse=True)[max(1, int(round(len(returns) * 0.05))):])), 2)
                         if len(returns) >= 20 else None),
        avg_capital_deployed_rs=round(avg_cap, 0),
        cagr_pct=(round(cagr_pct, 2) if cagr_pct is not None else None),
        days_elapsed=days_elapsed,
        avg_return_pct=(round(float(np.mean(returns)), 2) if returns else None),
        median_return_pct=(round(float(statistics.median(returns)), 2) if returns else None),
        total_return_pct=(round(float(np.sum(returns)), 2) if returns else None),
        avg_pnl_per_deal_rs=(round(float(np.mean([t["pnl_rs"] for t in closed])), 2) if closed else None),
        avg_hold_days=(round(float(np.mean(hold_days)), 1) if hold_days else None),
        median_hold_days=(round(float(statistics.median(hold_days)), 1) if hold_days else None),
        pct_success=(round(bucket_n["success"] / n_closed * 100, 1) if n_closed else 0.0),
        pct_failure_1=(round(bucket_n["failure_1"] / n_closed * 100, 1) if n_closed else 0.0),
        pct_failure_2=(round(bucket_n["failure_2"] / n_closed * 100, 1) if n_closed else 0.0),
        n_success=bucket_n["success"], n_failure_1=bucket_n["failure_1"], n_failure_2=bucket_n["failure_2"],
        exit_buckets=[dict(key=key, label=label, n=len(g),
                           pct=round(len(g) / n_closed * 100, 1),
                           avg_ret_pct=round(float(np.mean([t["ret_pct"] for t in g])), 2),
                           win_pct=round(sum(1 for t in g if t["ret_pct"] > 0) / len(g) * 100, 1),
                           pnl_rs=round(sum(t["pnl_rs"] for t in g), 2))
                      for key, label in EXIT_BUCKETS
                      for g in [[t for t in closed if t["exit_reason"] == key]] if g],
        # live-realism bookkeeping
        charges_paid_rs=round(sum(t["charges_rs"] for t in closed), 2),
        gross_realized_pnl_rs=round(realized + sum(t["charges_rs"] for t in closed), 2),
        n_circuit_delayed_exits=sum(1 for t in closed if t.get("circuit_delayed")),
        n_exit_blocked_now=sum(1 for t in openp if t.get("exit_blocked")),
        n_pending_entries=len(pending),
        n_skipped_book_full=sum(1 for x in skipped if x["reason"] == "book_full"),
        n_skipped_upper_circuit=sum(1 for x in skipped if x["reason"] == "upper_circuit"),
    )


def capital_stats(positions, start_date, end_date, cap_rs, size_rs, entry_key="entry_date"):
    """Day-by-day (calendar) use of a capital pot over [start_date, end_date]:
    positions are dicts with an entry date (entry_key) and exit_date (None or
    missing = still open). A position holds size_rs from its entry day until
    the day before its exit. Returns Rs figures:
      in_use_now / unused_now   at end_date
      avg_in_use / avg_unused   time-weighted over the window
      peak_in_use, pct_days_full (days with less than one position's room left)
      bought   = every buy made in the window (re-buys and add-ons count)
      recycled = bought - peak_in_use: buys paid for with money freed by
                 earlier sales (never more than bought)
      turnover = bought / avg_in_use (times each average rupee was reused)"""
    start, end = pd.Timestamp(start_date).normalize(), pd.Timestamp(end_date).normalize()
    days = pd.date_range(start, end, freq="D")
    if len(days) == 0:
        return None
    delta = np.zeros(len(days) + 1)
    bought = 0.0
    for p in positions:
        e = pd.Timestamp(p[entry_key]).normalize()
        x = p.get("exit_date")
        x = pd.Timestamp(x).normalize() if x is not None and not pd.isna(x) else None
        if start <= e <= end:
            bought += size_rs
        if (x is not None and x <= start) or e > end:
            continue
        i0 = max(0, int(days.searchsorted(e)))
        i1 = len(days) if x is None else int(days.searchsorted(x))
        if i1 > i0:
            delta[i0] += size_rs
            delta[i1] -= size_rs
    use = np.cumsum(delta[:-1])
    avg, peak = float(use.mean()), float(use.max())
    return dict(cap_rs=cap_rs, in_use_now_rs=round(float(use[-1]), 0), unused_now_rs=round(cap_rs - float(use[-1]), 0),
                avg_in_use_rs=round(avg, 0), avg_unused_rs=round(cap_rs - avg, 0),
                avg_utilisation_pct=round(avg / cap_rs * 100, 1) if cap_rs else None,
                peak_in_use_rs=round(peak, 0), pct_days_full=round(float((use > cap_rs - size_rs).mean() * 100), 1),
                bought_rs=round(bought, 0), recycled_rs=round(max(0.0, bought - peak), 0),
                turnover=round(bought / avg, 2) if avg > 0 else None, days=len(days))


def build_block(closed, openp, stock_series, start_date, end_date, pending=(), skipped=(), addons=None,
                book_legs=None, addon_positions=None):
    summ = build_summary(closed, openp, start_date, end_date, pending, skipped)
    a_closed, a_open, a_skipped = addons if addons is not None else ([], [], None)
    legs = book_legs if book_legs is not None else all_legs(list(closed), list(openp))
    summ["capital"] = capital_stats(legs, start_date, end_date, MAX_CAPITAL_RS, TRADE_SIZE)
    summ["n_closed_deals"] = len(closed)
    ab = addon_block(a_closed, a_open, a_skipped, summ["realized_pnl_rs"], summ["unrealized_pnl_rs"])
    apos = addon_positions if addon_positions is not None else list(a_closed) + list(a_open)
    ab["summary"]["capital"] = capital_stats(apos, start_date, end_date, ADDON_POT_RS, ADDON_SIZE, entry_key="buy_date")
    return dict(
        addons=ab,
        summary=summ,
        deals=deal_records(closed, openp),
        equity_curve=equity_curve(closed),
        monthly=monthly_series(closed, summ["avg_capital_deployed_rs"]),
        baseline=baseline_basket(stock_series, start_date, end_date),
        signal_breakdown=signal_breakdown(closed),
        skipped=records(skipped, ["fire_date"]),
        benchmarks=benchmark_summary(closed),
    )


_IDX_CACHE = {}


def _universe_index(stocks, universe):
    """Equal-weight index of a universe (split-quarantined stocks left out)."""
    key = (id(stocks), universe)
    if key not in _IDX_CACHE:
        tainted = {a["stock"] for a in ARTIFACTS if a["universe"] == universe}
        px = pd.DataFrame({s["name"]: pd.Series(s["c"], index=pd.DatetimeIndex(s["dates"]))
                           for s in stocks if s["universe"] == universe and s["name"] not in tainted})
        px = px[~px.index.duplicated()].sort_index()
        _IDX_CACHE[key] = (1 + px.pct_change(fill_method=None).mean(axis=1).fillna(0)).cumprod()
    return _IDX_CACHE[key]


def _random_entry_net(stock, start_date, seed_key, draws=20):
    """Avg net % of the SAME exit rule from random entry days in this stock
    within the view's period -- what the stock + exit rule give with no
    signal timing. Seeded per trade so the number is stable run to run."""
    dates = stock["dates"]
    lo = int(np.searchsorted(dates, np.datetime64(pd.Timestamp(start_date))))
    hi = len(stock["c"]) - max_days() - 2
    if hi - lo < 5:
        return None
    rng = np.random.default_rng(zlib.crc32(seed_key.encode()))
    vals = []
    for i in rng.choice(np.arange(lo, hi), size=min(draws, hi - lo), replace=False):
        e = stock["c"][i]
        res = simulate_live(stock["o"], stock["h"], stock["l"], stock["c"], dates, i, e,
                            trail_pct=trail_pct_for(stock["atr_pct"][i]))
        if res["status"] == "closed":
            sv = TRADE_SIZE * res["exit_price"] / e
            vals.append((sv - TRADE_SIZE - charges_rs(TRADE_SIZE, sv)) / TRADE_SIZE * 100)
    return float(np.mean(vals)) if vals else None


def add_benchmarks(closed, stocks, start_date):
    """Per closed trade: matched-index net % (same rupees in the universe
    index for the same days, same charges), alpha, and random-entry net %."""
    by = {(s["universe"], s["name"]): s for s in stocks}
    for t in closed:
        idx = _universe_index(stocks, t["universe"])
        ir = (idx.asof(t["exit_date"]) / idx.asof(t["entry_date"]) - 1) * 100
        t["index_net_pct"] = ir - (t["gross_ret_pct"] - t["ret_pct"])
        t["alpha_pct"] = t["ret_pct"] - t["index_net_pct"]
        t["random_entry_pct"] = _random_entry_net(by[(t["universe"], t["stock"])], start_date,
                                                  f'{t["universe"]}|{t["stock"]}|{_dt(t["entry_date"])}')


def benchmark_summary(closed):
    def agg(rows):
        if not rows:
            return None
        rnd = [r["random_entry_pct"] for r in rows if r.get("random_entry_pct") is not None]
        strat = float(np.mean([r["ret_pct"] for r in rows]))
        return dict(n=len(rows), strategy_avg_pct=round(strat, 2),
                    index_avg_pct=round(float(np.mean([r["index_net_pct"] for r in rows])), 2),
                    alpha_avg_pct=round(float(np.mean([r["alpha_pct"] for r in rows])), 2),
                    alpha_hit_pct=round(float(np.mean([r["alpha_pct"] > 0 for r in rows])) * 100, 1),
                    random_avg_pct=(round(float(np.mean(rnd)), 2) if rnd else None),
                    signal_edge_pct=(round(strat - float(np.mean(rnd)), 2) if rnd else None))
    out = dict(all=agg(closed), by_signal=[])
    for sig in ("MOM", "SURGE", "REV", "REBOUND"):
        a = agg([t for t in closed if t["signal"] == sig])
        if a:
            out["by_signal"].append(dict(signal=sig, **a))
    return out


def run_full(stocks, start_date):
    """Run one book from start_date to the latest bar, with everything the
    dashboard needs attached (benchmarks, chart info, add-on book)."""
    closed, openp, pending, skipped = run_book(stocks, start_date=start_date)
    add_benchmarks(closed, stocks, start_date)
    attach_chart_info(stocks, closed, openp)
    a_closed, a_open, a_skipped = run_addons(stocks, closed, openp)   # one shared pot across universes
    return dict(start=pd.Timestamp(start_date), closed=closed, openp=openp, pending=pending, skipped=skipped,
                a_closed=a_closed, a_open=a_open, a_skipped=a_skipped, legs=all_legs(closed, openp))


def _data_end(c_series, s_series):
    ends = [pd.Timestamp(d[-1]) for ser in (c_series, s_series) for _n, (d, _c) in ser.items() if len(d)]
    return max(ends) if ends else pd.Timestamp.utcnow().normalize()


def build_view(stocks, c_series, s_series, book, start_date=None, end_date=None, label="", desc=""):
    """Everything the dashboard shows for one tab. `book` is a run_full()
    result; the tab shows the deals ENTERED in [start_date, end_date] (with
    their full outcome, even if it came later) and capital use inside it."""
    data_end = _data_end(c_series, s_series)
    start = pd.Timestamp(start_date) if start_date is not None else book["start"]
    end = min(pd.Timestamp(end_date), data_end) if end_date is not None else data_end
    is_current = end >= data_end
    inwin = lambda d: start <= pd.Timestamp(d) <= end
    closed = [t for t in book["closed"] if inwin(t["entry_date"])]
    openp = [t for t in book["openp"] if inwin(t["entry_date"])]
    pending = book["pending"] if is_current else []
    skipped = [x for x in book["skipped"] if inwin(x["fire_date"])]
    a_closed = [x for x in book["a_closed"] if inwin(x["deal_entry_date"])]
    a_open = [x for x in book["a_open"] if inwin(x["deal_entry_date"])]
    a_skipped = [x for x in book["a_skipped"] if inwin(x["buy_date"])]
    a_all = book["a_closed"] + book["a_open"]
    pick = lambda rows, u: [r for r in rows if r["universe"] == u]

    # buy-and-hold basket: leave out stocks whose split artifact falls inside this view
    tainted = {(a["universe"], a["stock"]) for a in ARTIFACTS if start <= pd.Timestamp(a["date"]) <= end}
    c_ser = {k: v for k, v in c_series.items() if ("combined", k) not in tainted}
    s_ser = {k: v for k, v in s_series.items() if ("smallcap", k) not in tainted}
    total_series = {f"C:{k}": v for k, v in c_ser.items()}
    total_series.update({f"S:{k}": v for k, v in s_ser.items()})

    def block(u):
        if u == "total":
            return build_block(closed, openp, total_series, start, end, pending, skipped,
                               (a_closed, a_open, len(a_skipped)), book["legs"], a_all)
        ser = c_ser if u == "combined" else s_ser
        return build_block(pick(closed, u), pick(openp, u), ser, start, end, pick(pending, u), pick(skipped, u),
                           (pick(a_closed, u), pick(a_open, u), None), pick(book["legs"], u), pick(a_all, u))

    return {
        "view_label": label,
        "view_desc": desc,
        "is_current": bool(is_current),
        "data_exclusions": [dict(a, baseline_dropped=(a["universe"], a["stock"]) in tainted) for a in ARTIFACTS],
        "generated_at": datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "start_date": start.strftime("%Y-%m-%d"),
        "end_date": end.strftime("%Y-%m-%d"),
        "data_as_of": data_end.strftime("%Y-%m-%d"),
        "trade_size": TRADE_SIZE,
        "addon_size": ADDON_SIZE,
        "realism": dict(entry_mode=ENTRY_MODE, max_open_positions=MAX_OPEN_POSITIONS,
                        max_capital_rs=MAX_CAPITAL_RS, addon_pot_rs=ADDON_POT_RS, priority=PRIORITY,
                        entry_signals=list(ENTRY_SIGNALS),
                        hard_stop_pct=HARD_STOP_PCT, backstop_pct=BACKSTOP_PCT, arm_pct=RATCHET_ARM_PCT,
                        lock_pct=RATCHET_LOCK_PCT, trail_atr=RATCHET_TRAIL_ATR,
                        reentry=(f"after a losing exit, watch {REENTRY_DAYS} trading days; first close above the "
                                 f"sale price{'' if not REENTRY_ABOVE_PCT else f' +{REENTRY_ABOVE_PCT:g}%'} buys again, "
                                 f"same deal; max {REENTRY_MAX} re-buy" + ("s" if REENTRY_MAX > 1 else ""))
                                if REENTRY_ENABLED else None,
                        exit=exit_rule_text(), exit_mode=EXIT_MODE,
                        combined_rebound=COMBINED_REBOUND, smallcap_rebound=SMALLCAP_REBOUND, gap_aware_stops=True, circuit_locks=True,
                        charges="delivery: STT 0.1% each side, stamp 0.015% buy, NSE txn + SEBI + GST, "
                                f"DP Rs{DP_CHARGE_PER_SELL}/sell, brokerage Rs{BROKERAGE_PER_ORDER:g}/order"),
        "addon_rule": (f"+Rs {ADDON_SIZE:,.0f} each time a position first closes at +{ADDON_START_PCT:g}% above its "
                       f"entry, then every further +{ADDON_STEP_PCT:g}%"
                       + (f", at most {ADDON_MAX_RUNGS} per position (+{ADDON_START_PCT:g}% to "
                          f"+{ADDON_START_PCT + (ADDON_MAX_RUNGS - 1) * ADDON_STEP_PCT:g}%)" if ADDON_MAX_RUNGS else "")
                       + f"; sold with the position (a re-buy leg ladders from its own entry); separate pot of "
                       f"Rs {ADDON_POT_RS:,.0f} (outside the main budget)") if ADDON_ENABLED else None,
        "combined": block("combined"),
        "smallcap": block("smallcap"),
        "total": block("total"),
    }


def main():
    c_stocks, c_series = collect_combined()
    s_stocks, s_series = collect_smallcap()
    stocks = c_stocks + s_stocks
    data_end = _data_end(c_series, s_series)
    live = run_full(stocks, START_DATE)
    hist = run_full(stocks, HISTORY_START_DATE)
    views = {
        "live": build_view(stocks, c_series, s_series, live, START_DATE, None,
                           f"Since go-live ({START_DATE:%d %b %Y})",
                           f"Live since go-live on {START_DATE:%d %b %Y} -- nothing before this date counts"),
        "all": build_view(stocks, c_series, s_series, hist, HISTORY_START_DATE, None,
                          f"All years ({HISTORY_START_DATE:%b %Y} onwards)",
                          f"Backtest: one continuous book from {HISTORY_START_DATE:%d %b %Y} with the same rules and "
                          f"realistic fills, re-derived every run"),
    }
    for y in range(HISTORY_START_DATE.year, data_end.year + 1):
        a = max(pd.Timestamp(f"{y}-01-01"), HISTORY_START_DATE)
        b = min(pd.Timestamp(f"{y}-12-31"), data_end)
        views[f"y{y}"] = build_view(stocks, c_series, s_series, hist, a, b, str(y) + (" (to date)" if b >= data_end else ""),
                                    f"Backtest year {y} ({a:%d %b} to {b:%d %b %Y}): deals entered in {y} from the "
                                    f"continuous book, each followed to its real exit even if that came later; capital "
                                    f"use is within the year")

    prices = chart_prices(stocks, views)
    deals_store = _dedupe_deals(views)
    with open(OUT_PATH, "w") as f:
        # DRYRUN_VIEWS holds every tab; deals and add-ons are stored once in
        # DRYRUN_DEALS and each tab lists their keys (the dashboard joins them
        # back on load). DRYRUN_DATA stays = the live view.
        f.write("window.DRYRUN_DEALS = ")
        json.dump(_round_floats(deals_store), f, separators=(",", ":"))
        f.write(";\nwindow.DRYRUN_VIEWS = ")
        json.dump(_round_floats(views), f, separators=(",", ":"))
        f.write(";\nwindow.DRYRUN_DATA = window.DRYRUN_VIEWS.live;\n")
        # daily bars for the click-a-trade candlestick charts
        f.write("window.DRYRUN_PRICES = ")
        json.dump(prices, f, separators=(",", ":"))
        f.write(";\n")


def _round_floats(o, nd=4):
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, dict):
        return {k: _round_floats(v, nd) for k, v in o.items()}
    if isinstance(o, list):
        return [_round_floats(v, nd) for v in o]
    return o


def _dedupe_deals(views):
    """Move every deal / add-on record into one store; blocks keep key lists
    (deal_keys / addons.deal_keys). Keys are book-qualified, so the go-live
    book and the history book never share records."""
    store = {}
    for vk, v in views.items():
        book = "live" if vk == "live" else "hist"
        for u in ("combined", "smallcap", "total"):
            blk = v[u]
            keys = []
            for d in blk["deals"]:
                k = f'{book}|D|{d["universe"]}|{d["stock"]}|{d["entry_date"]}'
                store[k] = d
                keys.append(k)
            blk["deal_keys"] = keys
            del blk["deals"]
            akeys = []
            for a in blk["addons"]["deals"]:
                k = f'{book}|A|{a["universe"]}|{a["stock"]}|{a["buy_date"]}|{a["level_pct"]}|{a.get("parent_entry_date")}'
                store[k] = a
                akeys.append(k)
            blk["addons"]["deal_keys"] = akeys
            del blk["addons"]["deals"]
    return store


if __name__ == "__main__":
    main()
