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
"""
import os
import sys
import json
import datetime
import statistics
from collections import defaultdict

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import Combined as C
import Smallcap as S

TRADE_SIZE = 20000.0
START_DATE = pd.Timestamp("2026-12-11")   # fixed go-live date -- do not change on re-runs
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard_data.js")

EXIT_LABEL = {
    "trail_stop": "success",
    "hard_stop_10pct": "failure_1",
    "day30_time": "failure_2",
}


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
    closed, open_pos, stock_series = [], [], {}
    for name, cfg in C.STOCKS.items():
        path = os.path.join(REPO, cfg["csv_path"])
        if not os.path.exists(path):
            continue
        df = _load_csv(path)
        if len(df) < 280:
            continue
        stock_series[name] = (df["Date"].values, df["Close"].values.astype(float))

        ind = C.compute_indicators(df)
        close, high, low = ind["close"], ind["high"], ind["low"]
        dates = df["Date"].values
        n = len(close)

        sigs = cfg.get("Signals", "BOTH")
        allow_rev = sigs in ("REV", "BOTH")
        allow_mom = sigs in ("MOM", "BOTH")

        in_pos_until = -1
        i = 252
        while i < n:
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

            # Same-day entry: fills at the fire day's own close (see module
            # docstring). entry_idx == i, so this is valid even when i is the
            # most recent available bar -- no next-day bar is required.
            entry_idx = i
            entry_price = df["Close"].iloc[entry_idx]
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
    return closed, open_pos, stock_series


def run_smallcap():
    closed, open_pos, stock_series = [], [], {}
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
        stock_series[name] = (df["Date"].values, df["Close"].values.astype(float))

        F = S.compute_indicators(df)
        close, high, low = F["close"], F["high"], F["low"]
        dates = df["Date"].values
        n = len(close)

        in_pos_until = -1
        i = 252
        while i < n:
            if i <= in_pos_until:
                i += 1
                continue
            fire_date = df["Date"].iloc[i]
            fired = None
            if S.check_rev(F, i):
                fired = "REV"
            elif S.check_mom(F, i):
                fired = "MOM"
            else:
                reb, _p = S.check_rebound(F, i)
                if reb:
                    fired = "REBOUND"
            if fired is None or fire_date < START_DATE:
                i += 1
                continue

            # Same-day entry: fills at the fire day's own close (see module
            # docstring). entry_idx == i, so this is valid even when i is the
            # most recent available bar -- no next-day bar is required.
            entry_idx = i
            entry_price = df["Close"].iloc[entry_idx]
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
    return closed, open_pos, stock_series


def _dt(v):
    return pd.Timestamp(v).strftime("%Y-%m-%d")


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
    out = []
    for t in closed:
        r = dict(t)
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
    for t in closed:
        delta[pd.Timestamp(t["entry_date"])] += 1
        delta[pd.Timestamp(t["exit_date"])] -= 1
    for t in openp:
        delta[pd.Timestamp(t["entry_date"])] += 1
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
    for sig in ("REV", "MOM", "REBOUND"):
        trades = [t for t in closed if t["signal"] == sig]
        n = len(trades)
        if n == 0:
            continue
        wins = sum(1 for t in trades if t["ret_pct"] > 0)
        out.append(dict(signal=sig, n=n, win_rate_pct=round(wins / n * 100, 2),
                         avg_return_pct=round(float(np.mean([t["ret_pct"] for t in trades])), 2),
                         total_pnl_rs=round(sum(t["pnl_rs"] for t in trades), 2)))
    return out


def build_summary(closed, openp, start_date, end_date):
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
        capital_deployed_all_time_rs=(n_closed + n_open) * TRADE_SIZE,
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
    )


def build_block(closed, openp, stock_series, start_date, end_date):
    summ = build_summary(closed, openp, start_date, end_date)
    return dict(
        summary=summ,
        deals=deal_records(closed, openp),
        equity_curve=equity_curve(closed),
        monthly=monthly_series(closed, summ["avg_capital_deployed_rs"]),
        baseline=baseline_basket(stock_series, start_date, end_date),
        signal_breakdown=signal_breakdown(closed),
    )


def main():
    c_closed, c_open, c_series = run_combined()
    s_closed, s_open, s_series = run_smallcap()

    all_dates = []
    for series in (c_series, s_series):
        for _name, (dates, _closes) in series.items():
            if len(dates):
                all_dates.append(pd.Timestamp(dates[-1]))
    end_date = max(all_dates) if all_dates else pd.Timestamp.utcnow().normalize()

    total_series = {f"C:{k}": v for k, v in c_series.items()}
    total_series.update({f"S:{k}": v for k, v in s_series.items()})

    out = {
        "generated_at": datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "start_date": START_DATE.strftime("%Y-%m-%d"),
        "data_as_of": end_date.strftime("%Y-%m-%d"),
        "trade_size": TRADE_SIZE,
        "combined": build_block(c_closed, c_open, c_series, START_DATE, end_date),
        "smallcap": build_block(s_closed, s_open, s_series, START_DATE, end_date),
        "total": build_block(c_closed + s_closed, c_open + s_open, total_series, START_DATE, end_date),
    }

    with open(OUT_PATH, "w") as f:
        f.write("window.DRYRUN_DATA = ")
        json.dump(out, f)
        f.write(";\n")


if __name__ == "__main__":
    main()
