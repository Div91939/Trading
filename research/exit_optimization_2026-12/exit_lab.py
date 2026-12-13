"""Exit laboratory: one flexible, realistic exit simulator + a budgeted book.

Realism matches dryrun_update.py exactly: entry at the fire day's close,
stops the stock gaps through fill at the open, lower-circuit-locked days
can't sell (exit waits for the next unlocked open), upper-circuit-locked
entry bars can't be bought, Indian delivery charges on every trade, split
artifacts quarantined. With the dry run's own exit spec it reproduces the
engine exactly (checked in run_study.py)."""
import os, sys, warnings
from dataclasses import dataclass, replace
from collections import defaultdict
warnings.filterwarnings("ignore")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(REPO)
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "dryrun"))
import numpy as np, pandas as pd
import dryrun_update as D


@dataclass(frozen=True)
class Exit:
    """A level is ("pct", x) or ("atr", k) = k x the stock's ATR% on the entry day.
    The trail may also be ("pts", x): x percentage POINTS of the entry price below the
    peak gain (peak +13% with x=5 -> stop at +8%)."""
    stop: tuple = ("pct", 10.0)          # hard stop below entry; None = no hard stop
    arm: tuple = ("pct", 7.0)            # gain that arms the trail; None = never arms
    trail: tuple = ("atr", 1.5)          # trail below the peak once armed; None = no trail (ride)
    trail_floor: float = 2.0             # trail is never tighter than this %
    target: tuple = None                 # take-profit limit order; None = none
    partial: tuple = None                # (fraction, level): sell that fraction at that level, rest runs
    breakeven: tuple = None              # (trigger %, lock %): once high >= trigger, stop -> entry + lock
    on_close: bool = False               # shorthand: stop_on_close AND trail_on_close
    stop_on_close: bool = False          # hard stop checked on the CLOSE (exit at that close), not intraday lows
    trail_on_close: bool = False         # trail checked on the CLOSE, peak = highest close
    cat_stop: tuple = None               # intraday catastrophe backstop (resting order) when stops are on close
    ma_exit: str = None                  # "ma10"/"ma20": exit at the close once close >= that average
    stale: tuple = None                  # (day, min %): exit at that day's close if not at least min % up
    hold: int = 30                       # time exit at the close of this day
    hold_armed: int = None               # if set, an ARMED trade's time exit is this day instead
    cuts: tuple = ()                     # ((day, min %), ...): at that day's close, exit if close gain < min %
    flat: tuple = None                   # (day, min peak %): at that day's close, exit if the best intraday
                                         #   gain so far never reached min % (dead money)
    extend: tuple = None                 # (trail %, condition): at an ARMED trade's time limit, if the condition
                                         #   holds, don't sell: switch to a trail of trail % below the highest
                                         #   close, no time limit. condition: "always", "ma20" (close > 20-day avg),
                                         #   "up10" (close > close 10 days earlier), "near_peak" (within 5% of peak)
    review: tuple = None                 # (day, fn(s, e, j) -> True to sell at that day's close)
    lock_intraday: bool = False          # breakeven/floor as a resting broker stop order (intraday), not on close
    tighten: tuple = None                # (peak gain %, trail spec): once the peak reaches that gain, switch trail


def load_stocks():
    c_st, _ = D.collect_combined()
    s_st, _ = D.collect_smallcap()
    for s in c_st + s_st:
        cs = pd.Series(s["c"])
        s["ma10"] = cs.rolling(10).mean().values
        s["ma20"] = cs.rolling(20).mean().values
    return c_st + s_st


def _lvl(spec, atr):
    if spec is None:
        return None
    kind, x = spec
    return x if kind == "pct" else x * atr


def _locked_down(s, j):
    return D._locked_down(s["o"], s["h"], s["l"], s["c"], j)


def sim(s, e, P):
    """Simulate one position entered at the close of bar e. Returns
    (exit_bar, exit_price, reason) or None if still open at the data end."""
    o, h, l, c = s["o"], s["h"], s["l"], s["c"]
    n, entry = len(c), c[e]
    atr = s["atr_pct"][e] if not np.isnan(s["atr_pct"][e]) else 4.0
    sl = _lvl(P.stop, atr)
    stop = entry * (1 - sl / 100) if sl is not None else -np.inf
    al = _lvl(P.arm, atr)
    arm_lvl = entry * (1 + al / 100) if al is not None else np.inf
    pts = P.trail is not None and P.trail[0] == "pts"
    tw = _lvl(P.trail, atr) if not pts else P.trail[1]
    tw = (max(tw, P.trail_floor) if not pts else tw) / 100 if tw is not None else None
    tl = _lvl(P.target, atr)
    target = entry * (1 + tl / 100) if tl is not None else None
    cl = _lvl(P.cat_stop, atr)
    cat = entry * (1 - cl / 100) if cl is not None else -np.inf
    armed, peak, pending = False, entry, None
    hi_max, tightened = entry, False
    lock = -np.inf
    extended = False
    k = 0
    while True:
        k += 1
        j = e + k
        if j >= n:
            return None
        locked = _locked_down(s, j)
        if pending is not None:
            if locked:
                continue
            return j, o[j], pending
        soc = P.on_close or P.stop_on_close
        toc = P.on_close or P.trail_on_close
        trailing = armed and tw is not None
        tlev = (peak - entry * tw if pts else peak * (1 - tw)) if trailing else -np.inf
        # intraday triggers first (resting orders), then close-based ones
        intraday = [(lv, why) for lv, why in ((stop, "stop") if not soc else (-np.inf, ""),
                                               (tlev, "trail") if not toc else (-np.inf, ""),
                                               (cat, "catastrophe"), (lock, "floor")) if lv > -np.inf]
        lv_i = max(intraday)[0] if intraday else -np.inf
        hit, fill, reason = False, None, None
        if l[j] <= lv_i:
            hit, fill, reason = True, min(lv_i, o[j]), max(intraday)[1]
        else:
            closers = [(lv, why) for lv, why in ((stop, "stop") if soc else (-np.inf, ""),
                                                 (tlev, "trail") if toc else (-np.inf, "")) if lv > -np.inf]
            if closers and c[j] <= max(closers)[0]:
                hit, fill, reason = True, c[j], max(closers)[1]
        if hit:
            if locked:
                pending = reason
                continue
            return j, fill, reason
        if target is not None and h[j] >= target:
            return j, max(target, o[j]), "target"
        if P.ma_exit and not np.isnan(s[P.ma_exit][j]) and c[j] >= s[P.ma_exit][j]:
            if locked:
                pending = "ma"; continue
            return j, c[j], "ma"
        ref = c[j] if (P.on_close or P.trail_on_close) else h[j]
        if not armed and h[j] >= arm_lvl:
            armed, peak = True, ref
        elif armed and ref > peak:
            peak = ref
        if P.breakeven and h[j] >= entry * (1 + P.breakeven[0] / 100):
            if P.lock_intraday:
                lock = max(lock, entry * (1 + P.breakeven[1] / 100))
            else:
                stop = max(stop, entry * (1 + P.breakeven[1] / 100))
        hi_max = max(hi_max, h[j])
        if P.tighten and armed and not tightened and peak >= entry * (1 + P.tighten[0] / 100):
            tightened = True
            pts = P.tighten[1][0] == "pts"
            tw = (P.tighten[1][1] if pts else max(_lvl(P.tighten[1], atr), P.trail_floor)) / 100
        for d, m in P.cuts:
            if k == d and c[j] < entry * (1 + m / 100):
                if locked:
                    pending = "cut"; break
                return j, c[j], "cut"
        if pending is not None:
            continue
        if P.review and k == P.review[0] and P.review[1](s, e, j):
            if locked:
                pending = "review"; continue
            return j, c[j], "review"
        if P.flat and k == P.flat[0] and hi_max < entry * (1 + P.flat[1] / 100):
            if locked:
                pending = "flat"; continue
            return j, c[j], "flat"
        if P.stale and k == P.stale[0] and c[j] < entry * (1 + P.stale[1] / 100):
            if locked:
                pending = "stale"; continue
            return j, c[j], "stale"
        if extended:
            continue
        if k >= (P.hold_armed if (armed and P.hold_armed) else P.hold) and armed and P.extend:
            cond = P.extend[1]
            ok = (cond == "always" or (cond == "ma20" and not np.isnan(s["ma20"][j]) and c[j] > s["ma20"][j])
                  or (cond == "up10" and c[j] > c[j - 10]) or (cond == "near_peak" and c[j] >= peak * 0.95))
            if ok:
                extended, pts, tw = True, False, P.extend[0] / 100
                continue
        if k >= (P.hold_armed if (armed and P.hold_armed) else P.hold):
            if locked:
                pending = "time"; continue
            return j, c[j], "time"


def trade(s, e, P, size):
    """Net result of one position, handling partial exits. None if unresolved."""
    entry = s["c"][e]
    if P.partial:
        frac, lvl = P.partial
        a = sim(s, e, replace(P, partial=None, target=lvl, arm=None, trail=None))
        b = sim(s, e, replace(P, partial=None))
        if a is None or b is None:
            return None
        legs = [(frac, a), (1 - frac, b)]
    else:
        r = sim(s, e, P)
        if r is None:
            return None
        legs = [(1.0, r)]
    pnl, last = 0.0, 0
    for w, (j, px, _) in legs:
        bv = size * w
        sv = bv * px / entry
        pnl += sv - bv - D.charges_rs(bv, sv)
        last = max(last, j)
    reason = legs[-1][1][2]
    return dict(exit_bar=last, days=last - e, ret=pnl / size * 100, pnl=pnl, reason=reason)


_ORDER = {"MOM": 0, "REV": 1, "REBOUND": 2}


def book(stocks, exits, start="2022-07-01", cap=None, size=20000.0, skip=None, cooldown=None, kill=None):
    """Shared book walked date by date, same rules as D.run_book (MOM-first
    priority, Combined first, then name; one position per stock; a stock is
    free again the day after its exit). `exits` = one Exit, or a dict
    signal -> Exit for per-signal exits. cap = max open positions (None = no cap).
    skip(s, i, sig) -> True drops that fire (entry filter).
    cooldown = calendar days a stock is barred after a LOSING exit (None = off).
    kill = (n, mode, days): after n LOSING trades in a row a stock is switched
      off (from that loser's exit date). mode "forever"; "days" = back on after
      `days` calendar days; "shadow" = its fires are paper-traded while off and
      it is back on after a paper trade WINS (from that paper trade's exit).
      A streak resets on any winning trade. T.attrs carries kill statistics."""
    by_date = defaultdict(list)
    for s in stocks:
        i0 = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(start))))
        for i in range(max(252, i0), len(s["c"])):
            if s["fired"][i] is not None:
                by_date[s["dates"][i]].append((s, i, s["fired"][i]))
    out, busy, active, last_loss = [], {}, [], {}
    streak, off_since, enable_at, kstats = defaultdict(int), {}, {}, dict(switch_offs=0, fires_blocked=0, paper_trades=0)
    for d in sorted(by_date):
        active = [x for x in active if x is None or x > d]
        cands = [x for x in by_date[d]
                 if not ((x[0]["universe"], x[0]["name"]) in busy and
                         (busy[(x[0]["universe"], x[0]["name"])] is None or busy[(x[0]["universe"], x[0]["name"])] >= d))]
        cands.sort(key=lambda x: (_ORDER[x[2]], x[0]["universe"] != "combined", x[0]["name"]))
        for s, i, sig in cands:
            if skip is not None and skip(s, i, sig):
                continue
            key = (s["universe"], s["name"])
            if kill is not None and key in off_since:
                kn, kmode, kdays = kill
                if kmode == "days" and (pd.Timestamp(d) - off_since[key]).days > kdays:
                    del off_since[key]; streak[key] = 0
                elif kmode == "shadow" and key in enable_at and pd.Timestamp(d) > enable_at[key]:
                    del off_since[key]; del enable_at[key]; streak[key] = 0
                else:
                    kstats["fires_blocked"] += 1
                    if kmode == "shadow" and key not in enable_at and not D._locked_up(s["o"], s["h"], s["l"], s["c"], i):
                        P = exits[sig] if isinstance(exits, dict) else exits
                        r = trade(s, i, P, size)
                        kstats["paper_trades"] += 1
                        busy[key] = s["dates"][r["exit_bar"]] if r is not None else None
                        if r is not None and r["ret"] > 0:
                            enable_at[key] = pd.Timestamp(busy[key])
                    continue
            if cooldown is not None:
                ll = last_loss.get((s["universe"], s["name"]))
                if ll is not None and (pd.Timestamp(d) - ll).days <= cooldown:
                    continue
            if cap is not None and len(active) >= cap:
                continue
            if D._locked_up(s["o"], s["h"], s["l"], s["c"], i):
                continue
            P = exits[sig] if isinstance(exits, dict) else exits
            r = trade(s, i, P, size)
            key = (s["universe"], s["name"])
            if r is None:
                busy[key] = None; active.append(None)
                continue
            xd = s["dates"][r["exit_bar"]]
            busy[key] = xd; active.append(xd)
            if r["ret"] <= 0:
                last_loss[key] = pd.Timestamp(xd)
                streak[key] += 1
                if kill is not None and streak[key] >= kill[0]:
                    off_since[key] = pd.Timestamp(xd); kstats["switch_offs"] += 1
            else:
                streak[key] = 0
            out.append(dict(universe=s["universe"], stock=s["name"], signal=sig,
                            entry_date=pd.Timestamp(d), exit_date=pd.Timestamp(xd), **r))
    T = pd.DataFrame(out)
    if len(T):
        T["year"] = T.entry_date.dt.year
    T.attrs.update(kstats, off_at_end=len(off_since))
    return T


def metrics(T, size=20000.0):
    if not len(T):
        return dict(n=0)
    rupee_days = (T.days.clip(lower=1) * size).sum()
    return dict(n=len(T), avg=T.ret.mean(), med=T.ret.median(), win=(T.ret > 0).mean() * 100,
                hold=T.days.mean(), pnl_L=T.pnl.sum() / 1e5,
                roc=T.pnl.sum() / rupee_days * 252 * 100)      # P&L per rupee-year in positions
