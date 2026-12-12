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

Scope: REV, MOM, REBOUND only (matches the research this dry run is built on
-- SURGE/A1/A5/SPRED are intentionally excluded here; see the note in
daily_signals.yml). Combined REBOUND is tracked even though
Combined.py's own REBOUND_ENABLED flag is False in production (REBOUND isn't
actually live-alerting on Combined) -- this dry run includes it anyway,
consistent with how it was researched and validated all session. Flagged in
the dashboard footer, not hidden.

Writes dryrun/dashboard_data.js (a plain `window.DRYRUN_DATA = {...}`
assignment, not JSON fetched over the network) so dashboard.html can be
opened by double-clicking it -- no local server, no command line. A plain
fetch() of a .json file is blocked by the browser for file:// pages; a
<script src="dashboard_data.js"> tag is not.
"""
import os
import sys
import json
import datetime
import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import Combined as C
import Smallcap as S

TRADE_SIZE = 20000.0
START_DATE = pd.Timestamp("2026-12-11")   # fixed go-live date -- do not change on re-runs
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard_data.js")


def simulate_live(high, low, close, dates, entry_idx, entry_price):
    """User's exit rule: +7% arms a 2% trailing stop, else -10% hard stop,
    else 30-trading-day timeout. Walks as far as data allows; if it can't
    resolve yet, returns the live open-position state instead."""
    n = len(close)
    trailing_active = False
    peak = entry_price
    stop_level = entry_price * 0.90
    max_hold = 30

    last_k = min(max_hold, n - 1 - entry_idx)
    for k in range(1, last_k + 1):
        day_low = low[entry_idx + k]
        day_high = high[entry_idx + k]

        if day_low <= stop_level:
            reason = "trail_stop" if trailing_active else "hard_stop_10pct"
            return dict(status="closed", exit_day=k, exit_date=dates[entry_idx + k],
                        exit_price=stop_level, exit_reason=reason)

        if not trailing_active:
            if day_high >= entry_price * 1.07:
                trailing_active = True
                peak = day_high
                stop_level = peak * 0.98
        else:
            if day_high > peak:
                peak = day_high
                stop_level = peak * 0.98

        if k == max_hold:
            return dict(status="closed", exit_day=k, exit_date=dates[entry_idx + k],
                        exit_price=close[entry_idx + k], exit_reason="day30_time")

    days_held = last_k
    mark_price = close[entry_idx + last_k] if last_k >= 0 else entry_price
    mark_date = dates[entry_idx + last_k] if last_k >= 0 else dates[entry_idx]
    return dict(status="open", days_held=days_held, mark_date=mark_date,
                mark_price=mark_price, trailing_active=trailing_active,
                peak=peak, stop_level=stop_level)


def _load_csv(path):
    df = pd.read_csv(path)
    df["Date"] = pd.to_datetime(df["Date"], format="%d-%m-%Y", errors="coerce")
    df = df.dropna(subset=["Date", "Open", "High", "Low", "Close"]).reset_index(drop=True)
    return df


def run_combined():
    closed, open_pos = [], []
    for name, cfg in C.STOCKS.items():
        path = os.path.join(REPO, cfg["csv_path"])
        if not os.path.exists(path):
            continue
        df = _load_csv(path)
        if len(df) < 280:
            continue
        ind = C.compute_indicators(df)
        close, high, low = ind["close"], ind["high"], ind["low"]
        dates = df["Date"].values
        n = len(close)

        sigs = cfg.get("Signals", "BOTH")
        allow_rev = sigs in ("REV", "BOTH")
        allow_mom = sigs in ("MOM", "BOTH")

        in_pos_until = -1
        i = 252
        while i < n - 1:
            if i <= in_pos_until:
                i += 1
                continue
            fire_date = df["Date"].iloc[i]
            fired = None
            if allow_rev and C.check_rev(ind, i):
                fired = "REV"
            elif allow_mom and C.check_mom(ind, i):
                fired = "MOM"
            else:
                reb, _p = C.check_rebound(ind, i)
                # Combined.py's own REBOUND_ENABLED gate returns False always --
                # bypass it here on purpose, see module docstring.
                if not reb and C.REBOUND_ENABLED is False:
                    if (ind["dd_20d"][i] <= C.REBOUND_TRIGGER_DD20
                            and not np.isnan(ind["dd_20d"][i])):
                        p = C.rebound_probability(ind, i)
                        if not np.isnan(p) and p >= C.REBOUND_THRESHOLD:
                            fired = "REBOUND"
                elif reb:
                    fired = "REBOUND"
            if fired is None or fire_date < START_DATE:
                i += 1
                continue

            entry_idx = i + 1
            if entry_idx >= n:
                i += 1
                continue
            entry_price = df["Open"].iloc[entry_idx]
            if entry_price <= 0 or np.isnan(entry_price):
                i += 1
                continue

            entry_date = df["Date"].iloc[entry_idx]
            res = simulate_live(high, low, close, dates, entry_idx, entry_price)
            if res["status"] == "closed":
                ret_pct = (res["exit_price"] / entry_price - 1) * 100
                closed.append(dict(
                    universe="combined", stock=name, signal=fired,
                    fire_date=fire_date, entry_date=entry_date, entry_price=entry_price,
                    exit_date=res["exit_date"], exit_day=res["exit_day"],
                    exit_reason=res["exit_reason"], exit_price=res["exit_price"],
                    ret_pct=ret_pct, pnl_rs=ret_pct / 100 * TRADE_SIZE,
                ))
                in_pos_until = entry_idx + res["exit_day"]
                i += 1
            else:
                mark_pct = (res["mark_price"] / entry_price - 1) * 100
                open_pos.append(dict(
                    universe="combined", stock=name, signal=fired,
                    fire_date=fire_date, entry_date=entry_date, entry_price=entry_price,
                    days_held=res["days_held"], mark_date=res["mark_date"],
                    mark_price=res["mark_price"], unrealized_pct=mark_pct,
                    unrealized_pnl_rs=mark_pct / 100 * TRADE_SIZE,
                    trailing_active=res["trailing_active"], peak=res["peak"],
                    stop_level=res["stop_level"],
                ))
                break
    return closed, open_pos


def run_smallcap():
    closed, open_pos = [], []
    universe = S.load_universe()
    for name, cfg in universe.items():
        if name in S.EXCLUDE:
            continue
        path = cfg["csv_path"] if os.path.isabs(cfg["csv_path"]) else os.path.join(REPO, cfg["csv_path"])
        if not os.path.exists(path):
            continue
        df = _load_csv(path)
        ok, _reason = S.data_quality_ok(df)
        if not ok:
            continue
        if len(df) < 280:
            continue
        F = S.compute_indicators(df)
        close, high, low = F["close"], F["high"], F["low"]
        dates = df["Date"].values
        n = len(close)

        in_pos_until = -1
        i = 252
        while i < n - 1:
            if i <= in_pos_until:
                i += 1
                continue
            fire_date = df["Date"].iloc[i]
            fired = None
            if S.check_rev(F, i):
                fired = "REV"
            elif S.check_mom(F, i):
                fired = "MOM"
            elif S.check_rebound(F, i):
                fired = "REBOUND"
            if fired is None or fire_date < START_DATE:
                i += 1
                continue

            entry_idx = i + 1
            if entry_idx >= n:
                i += 1
                continue
            entry_price = df["Open"].iloc[entry_idx]
            if entry_price <= 0 or np.isnan(entry_price):
                i += 1
                continue

            entry_date = df["Date"].iloc[entry_idx]
            res = simulate_live(high, low, close, dates, entry_idx, entry_price)
            if res["status"] == "closed":
                ret_pct = (res["exit_price"] / entry_price - 1) * 100
                closed.append(dict(
                    universe="smallcap", stock=name, signal=fired,
                    fire_date=fire_date, entry_date=entry_date, entry_price=entry_price,
                    exit_date=res["exit_date"], exit_day=res["exit_day"],
                    exit_reason=res["exit_reason"], exit_price=res["exit_price"],
                    ret_pct=ret_pct, pnl_rs=ret_pct / 100 * TRADE_SIZE,
                ))
                in_pos_until = entry_idx + res["exit_day"]
                i += 1
            else:
                mark_pct = (res["mark_price"] / entry_price - 1) * 100
                open_pos.append(dict(
                    universe="smallcap", stock=name, signal=fired,
                    fire_date=fire_date, entry_date=entry_date, entry_price=entry_price,
                    days_held=res["days_held"], mark_date=res["mark_date"],
                    mark_price=res["mark_price"], unrealized_pct=mark_pct,
                    unrealized_pnl_rs=mark_pct / 100 * TRADE_SIZE,
                    trailing_active=res["trailing_active"], peak=res["peak"],
                    stop_level=res["stop_level"],
                ))
                break
    return closed, open_pos


def summarize(closed, open_pos):
    n_closed, n_open = len(closed), len(open_pos)
    realized = sum(t["pnl_rs"] for t in closed)
    unrealized = sum(t["unrealized_pnl_rs"] for t in open_pos)
    win = (sum(1 for t in closed if t["ret_pct"] > 0) / n_closed * 100) if n_closed else 0.0
    return dict(
        trades_closed=n_closed, trades_open=n_open, win_rate_pct=round(win, 2),
        realized_pnl_rs=round(realized, 2), unrealized_pnl_rs=round(unrealized, 2),
        total_pnl_rs=round(realized + unrealized, 2),
        capital_deployed_now_rs=n_open * TRADE_SIZE,
        capital_deployed_all_time_rs=(n_closed + n_open) * TRADE_SIZE,
    )


def _dt(v):
    return pd.Timestamp(v).strftime("%Y-%m-%d")


def records(trades, date_fields):
    out = []
    for t in trades:
        r = dict(t)
        for f in date_fields:
            if f in r:
                r[f] = _dt(r[f])
        for k, v in r.items():
            if isinstance(v, (np.floating, np.integer)):
                r[k] = float(v)
            elif isinstance(v, (np.bool_,)):
                r[k] = bool(v)
        out.append(r)
    return out


def equity_curve(closed):
    if not closed:
        return []
    by_day = {}
    for t in closed:
        d = _dt(t["exit_date"])
        by_day[d] = by_day.get(d, 0.0) + t["pnl_rs"]
    days = sorted(by_day)
    cum, out = 0.0, []
    for d in days:
        cum += by_day[d]
        out.append(dict(exit_date=d, cum_pnl=round(cum, 0)))
    return out


def main():
    c_closed, c_open = run_combined()
    s_closed, s_open = run_smallcap()

    out = {
        "generated_at": datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "start_date": START_DATE.strftime("%Y-%m-%d"),
        "trade_size": TRADE_SIZE,
    }
    grand = dict(trades_closed=0, trades_open=0, realized_pnl_rs=0.0,
                 unrealized_pnl_rs=0.0, capital_deployed_now_rs=0.0,
                 capital_deployed_all_time_rs=0.0)

    for uni, closed, openp in (("combined", c_closed, c_open), ("smallcap", s_closed, s_open)):
        summ = summarize(closed, openp)
        for k in grand:
            grand[k] += summ[k]
        out[uni] = dict(
            summary=summ,
            closed=records(closed, ["fire_date", "entry_date", "exit_date"]),
            open=records(openp, ["fire_date", "entry_date", "mark_date"]),
            equity_curve=equity_curve(closed),
        )

    total_closed = len(c_closed) + len(s_closed)
    wins = sum(1 for t in c_closed + s_closed if t["ret_pct"] > 0)
    grand["win_rate_pct"] = round(wins / total_closed * 100, 2) if total_closed else 0.0
    grand["total_pnl_rs"] = round(grand["realized_pnl_rs"] + grand["unrealized_pnl_rs"], 2)
    out["grand_total"] = grand

    with open(OUT_PATH, "w") as f:
        f.write("window.DRYRUN_DATA = ")
        json.dump(out, f)
        f.write(";\n")

    print(f"dry run updated: combined {len(c_closed)}c/{len(c_open)}o, "
          f"smallcap {len(s_closed)}c/{len(s_open)}o, as of {out['generated_at']}")


if __name__ == "__main__":
    main()
