"""
live_rules.py — the ONE place the live system's rules live (since 14 Dec 2026).

Read by:
  * dryrun/dryrun_update.py  — the paper book on the dashboard
  * Combined.py / Smallcap.py — the daily alert emails

so the dashboard and the alerts can't drift apart. Change a rule here, and
both follow on the next run. Research scripts that override a setting do it
on dryrun_update's module attributes (D.HARD_STOP_PCT = ...), which still
works: dryrun_update copies these values into its own names at import.

Why these values: research/quality_per_trade_2026-12/ and
research/profit_lock_wf_2026-12/ (both READMEs, 14 Dec 2026).
"""
import numpy as np

# ── Entries ────────────────────────────────────────────────────────────────
# Signals the book takes AND the scanners alert. Everything else (REV, A1, A5,
# SPRED, REBOUND) is still computed by the scanners' code for research, but
# no longer alerted. To alert a signal again, add it here — the dry run will
# then take it too.
ENTRY_SIGNALS = ("MOM", "SURGE")

# A stock needs this much clean history before any of its fires count
# (252-bar indicators + warm-up), and fires start at this bar index.
MIN_HISTORY_BARS = 280
FIRST_SIGNAL_BAR = 252

# ── Sizing ─────────────────────────────────────────────────────────────────
TRADE_SIZE = 30000.0          # Rs per position
MAX_CAPITAL_RS = 1500000      # Rs 15L main book -> 50 slots at Rs 30k

# ── Exit (ratchet) — everything checked on the CLOSE unless noted ──────────
HARD_STOP_PCT = 25.0          # close <= entry -25% -> sell at that close
BACKSTOP_PCT = 30.0           # resting intraday order at entry -30%
RATCHET_ARM_PCT = 15.0        # day's HIGH reaches +15% -> arm:
RATCHET_LOCK_PCT = 8.0        #   stop jumps to entry +8%
RATCHET_TRAIL_ATR = 6.0       #   and a trail 6x entry-day ATR% below the highest close
RATCHET_TRAIL_MIN = 2.0       #   (never narrower than 2%)
RATCHET_ATR_FALLBACK = 4.0    # ATR% used if the entry day's ATR is missing
RATCHET_MAX_DAYS = 45         # never armed -> sell at the day-45 close
RATCHET_WINNER_DAYS = 60      # armed -> at day 60 switch to the long trail
RATCHET_LONG_TRAIL_PCT = 10.0 #   10% below the highest close, no time limit

# ── Re-entry after a losing exit (same deal) ───────────────────────────────
REENTRY_ENABLED = True
REENTRY_AFTER = ("hard_stop_10pct", "backstop_20pct", "time_exit")   # losing exits
REENTRY_DAYS = 10             # trading days watched after the sale
REENTRY_ABOVE_PCT = 0.0       # re-buy on the first close > sale price * (1 + this %)
REENTRY_MAX = 1               # re-buys per deal

# ── Add-ons (separate pot) ─────────────────────────────────────────────────
ADDON_ENABLED = True
ADDON_START_PCT = 15.0        # first rung: a close at +15% above the leg's entry
ADDON_STEP_PCT = 5.0          # then +20, +25, +30
ADDON_MAX_RUNGS = 4
ADDON_SIZE = 20000.0
ADDON_POT_RS = 1500000

# ── Unadjusted-split quarantine (data issue, see dryrun_update.py) ─────────
SPLIT_QUARANTINE = True
SPLIT_DROP, SPLIT_JUMP = 0.60, 1.80   # one-day close ratio beyond these, on an unlocked bar
SPLIT_AFTER_BARS = 252                # no fires for a year after it


def atr_pct(h, l, c):
    """14-day ATR as % of the close, per bar (the dry run's definition)."""
    h, l, c = (np.asarray(x, dtype=float) for x in (h, l, c))
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.vstack([h - l, np.abs(h - pc), np.abs(l - pc)]), axis=0)
    out = np.full(len(c), np.nan)
    if len(c) >= 14:
        out[13:] = np.convolve(tr, np.ones(14) / 14, mode="valid")
    return out / c * 100


def split_artifacts(h, l, c):
    """Bar indices that look like an unadjusted split (see SPLIT_*)."""
    if not SPLIT_QUARANTINE:
        return []
    h, l, c = (np.asarray(x, dtype=float) for x in (h, l, c))
    pc = np.r_[np.nan, c[:-1]]
    ratio = c / pc
    return list(np.where(((ratio < SPLIT_DROP) | (ratio > SPLIT_JUMP)) & (h != l))[0])


def live_eligible(h, l, c, i):
    """Can a fire on bar i (the latest bar, in a live scan) be taken? Same
    gates as the dry run: enough history, and no split artifact within the
    last SPLIT_AFTER_BARS bars."""
    if len(c) < MIN_HISTORY_BARS or i < FIRST_SIGNAL_BAR:
        return False, f"only {len(c)} bars of history (need {MIN_HISTORY_BARS})"
    recent = [j for j in split_artifacts(h, l, c) if i - SPLIT_AFTER_BARS <= j <= i]
    if recent:
        return False, f"unadjusted split-like move {i - recent[-1]} bars ago (quarantined)"
    return True, ""


def trail_pct(atr):
    """Trail width (%) once armed, from the entry day's ATR%."""
    a = atr if atr is not None and not np.isnan(atr) else RATCHET_ATR_FALLBACK
    return max(RATCHET_TRAIL_MIN, RATCHET_TRAIL_ATR * a)


def exit_plan_lines(entry, atr):
    """The concrete levels for a buy at `entry` (for the alert email)."""
    tw = trail_pct(atr)
    rungs = [ADDON_START_PCT + k * ADDON_STEP_PCT for k in range(ADDON_MAX_RUNGS)]
    lines = [
        f"  Buy       : Rs {TRADE_SIZE:,.0f} at ~{entry:.2f} (today's close)",
        f"  Stop      : close <= {entry * (1 - HARD_STOP_PCT / 100):.2f} (-{HARD_STOP_PCT:g}%) -> sell at the close; "
        f"resting backstop order at {entry * (1 - BACKSTOP_PCT / 100):.2f} (-{BACKSTOP_PCT:g}%)",
        f"  Arm       : high >= {entry * (1 + RATCHET_ARM_PCT / 100):.2f} (+{RATCHET_ARM_PCT:g}%) -> stop to "
        f"{entry * (1 + RATCHET_LOCK_PCT / 100):.2f} (+{RATCHET_LOCK_PCT:g}%) and trail {tw:.1f}% below the highest close",
        f"  Time      : sell at the day-{RATCHET_MAX_DAYS} close if never armed; armed -> "
        f"{RATCHET_LONG_TRAIL_PCT:g}% trail from day {RATCHET_WINNER_DAYS}",
    ]
    if ADDON_ENABLED:
        lines.append(f"  Add-ons   : Rs {ADDON_SIZE:,.0f} on the first close at "
                     + ", ".join(f"{entry * (1 + r / 100):.2f} (+{r:g}%)" for r in rungs)
                     + " — sold with the position")
    if REENTRY_ENABLED:
        lines.append(f"  Re-entry  : if it exits at a loss, re-buy on the first close above the sale price "
                     f"within {REENTRY_DAYS} trading days (max {REENTRY_MAX})")
    return lines


def rules_summary():
    """One paragraph for email headers."""
    return (f"Entries: {' + '.join(ENTRY_SIGNALS)} only, Rs {TRADE_SIZE:,.0f} each, "
            f"Rs {MAX_CAPITAL_RS / 1e5:g}L book. Exit: -{HARD_STOP_PCT:g}% stop on the close "
            f"(-{BACKSTOP_PCT:g}% intraday backstop); high +{RATCHET_ARM_PCT:g}% -> lock "
            f"+{RATCHET_LOCK_PCT:g}% + {RATCHET_TRAIL_ATR:g}x ATR trail; {RATCHET_MAX_DAYS}d if never armed; "
            f"{RATCHET_LONG_TRAIL_PCT:g}% trail from day {RATCHET_WINNER_DAYS}. Same rules as the dry-run dashboard.")
