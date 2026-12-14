"""Quality-per-deal engine (day by day). Same fills, charges, circuit and split
rules as the dry run, plus:
  * ENTRY RULE: any function (s, i) -> signal label or None over the fire table;
  * TIERED EXITS by path state since purchase (closes):
      never above entry  -> stop s0, optional cut at day d0
      has been above     -> stop s1
      fell back below    -> stop s2, optional exit after d2 days still below
      recovered above    -> stop s3
    ("above" = close >= entry * (1 + above%)); the ratchet (+arm -> lock, ATR
    trail, day-60 10% trail) sits on top, unchanged;
  * RE-ENTRY WATCH: after an exit whose reason is in `re_reasons`, watch the
    stock for `re_days` bars; if a close is > sell price * (1 + re_pct%), buy
    again at that close -- same DEAL (deal P&L = sum of legs, each leg Rs 20k,
    deal % = deal P&L / Rs 20k). At most `re_max` re-buys per deal.
With defaults it reproduces dryrun_update.run_book (checked in check_qbook.py)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun")); os.chdir(REPO)
import numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
from collections import defaultdict
import dryrun_update as D

LIVE_EXIT = dict(arm=15.0, lock=9.0, trail_k=3.0)
NEW_EXIT = dict(arm=15.0, lock=8.0, trail_k=6.0)
DEF = dict(arm=15.0, lock=9.0, trail_k=3.0, trail_min=2.0, hard=-10.0, max_days=45, winner_days=60, long_trail=10.0,
           above=0.0, s0=None, d0=None, s1=None, s2=None, d2=None, s3=None,
           re_reasons=(), re_days=10, re_pct=0.0, re_max=1)


class Pos:
    __slots__ = ("s", "e", "E", "atr", "k", "armed", "peak", "stop", "pending", "extended", "tw", "deal",
                 "ever_above", "fell", "fb_days", "recov", "art")

    def __init__(p, s, e, deal, P):
        p.s, p.e, p.E = s, e, s["c"][e]
        a = s["atr_pct"][e]; p.atr = a if not np.isnan(a) else D.RATCHET_ATR_FALLBACK
        p.k, p.armed, p.peak, p.pending, p.extended = 0, False, p.E, None, False
        p.stop = p.E * (1 + P["hard"] / 100)
        p.tw = max(P["trail_min"], P["trail_k"] * p.atr) / 100
        p.deal = deal
        p.ever_above = p.fell = p.recov = False; p.fb_days = 0
        arts = [int(np.searchsorted(s["dates"], np.datetime64(d))) for d in s.get("artifact_dates", [])]
        p.art = next((a for a in arts if a > e), None)


def step(p, P):
    s = p.s; o, h, l, c = s["o"], s["h"], s["l"], s["c"]
    p.k += 1; j = p.e + p.k; k = p.k; E = p.E
    r = _core(p, P, o, h, l, c, j, k, E)
    if r is None and p.art is not None and j == p.art - 1:
        return c[j], "split_cutoff", False
    return r


def _core(p, P, o, h, l, c, j, k, E):
    locked = D._locked_down(o, h, l, c, j)
    if p.pending is not None:
        if locked: return None
        return o[j], p.pending, True
    back = E * (1 - D.BACKSTOP_PCT / 100)
    if l[j] <= back:
        if locked: p.pending = "backstop_20pct"; return None
        return min(back, o[j]), "backstop_20pct", False
    # tier stop (close-based)
    tier_lvl, tier_name = -np.inf, None
    if not p.ever_above:
        if P["s0"] is not None: tier_lvl, tier_name = E * (1 + P["s0"] / 100), "tier0_stop"
    elif p.recov:
        if P["s3"] is not None: tier_lvl, tier_name = E * (1 + P["s3"] / 100), "tier3_stop"
    elif p.fell:
        if P["s2"] is not None: tier_lvl, tier_name = E * (1 + P["s2"] / 100), "tier2_stop"
    else:
        if P["s1"] is not None: tier_lvl, tier_name = E * (1 + P["s1"] / 100), "tier1_stop"
    tlev = p.peak * (1 - p.tw) if p.armed else -np.inf
    base = p.stop
    lvl = max(base, tlev, tier_lvl)
    if c[j] <= lvl:
        if lvl == tlev and tlev > base:
            reason = "long_trail" if p.extended else "trail_stop"
        elif lvl == tier_lvl and tier_lvl > base:
            reason = tier_name
        else:
            reason = "profit_lock" if base > E else "hard_stop_10pct"
        if locked: p.pending = reason; return None
        return c[j], reason, False
    # path state update on this close
    up = c[j] >= E * (1 + P["above"] / 100)
    if not p.ever_above:
        if up: p.ever_above = True
    elif not p.fell:
        if c[j] < E: p.fell = True; p.fb_days = 0
    elif not p.recov:
        if up: p.recov = True
        else: p.fb_days += 1
    # ratchet
    if not p.armed and h[j] >= E * (1 + P["arm"] / 100):
        p.armed, p.peak = True, c[j]
        if P["lock"] is not None: p.stop = max(p.stop, E * (1 + P["lock"] / 100))
    elif p.armed and c[j] > p.peak:
        p.peak = c[j]
    # tier time cuts
    if P["d0"] is not None and not p.ever_above and k == P["d0"]:
        if locked: p.pending = "tier0_cut"; return None
        return c[j], "tier0_cut", False
    if P["d2"] is not None and p.fell and not p.recov and p.fb_days >= P["d2"] and c[j] < E:
        if locked: p.pending = "tier2_cut"; return None
        return c[j], "tier2_cut", False
    if p.extended: return None
    if p.armed and k >= P["winner_days"] and P["long_trail"] is not None:
        p.extended, p.tw = True, P["long_trail"] / 100
        return None
    if k >= (P["winner_days"] if p.armed else P["max_days"]):
        if locked: p.pending = "time_exit"; return None
        return c[j], "time_exit", False
    return None


def build_fired(stocks, rule, start):
    st = pd.Timestamp(start)
    for s in stocks:
        si = int(np.searchsorted(s["dates"], np.datetime64(st)))
        f = [None] * len(s["c"])
        for i in range(max(252, si), len(s["c"])):
            if not s["quar"][i] and s["sig"][i]:
                f[i] = rule(s, i)
        s["fired"] = f


SIG_ORDER = {"MOM": 0, "REV": 1, "REBOUND": 2, "SURGE": 3, "A5": 4, "A1": 5, "SPRED": 6}


def default_rank(cands, _p):
    return sorted(cands, key=lambda x: (SIG_ORDER[x["signal"]], x["universe"] != "combined", x["name"]))


def run(stocks, rule, P_over=None, start="2022-07-01", slots=None, rank=None):
    """Returns (legs, deals) DataFrames. slots=None -> no budget (every fire, one position per stock)."""
    P = dict(DEF); P.update(P_over or {})
    rank = rank or default_rank
    build_fired(stocks, rule, start)
    by_date, all_dates = defaultdict(list), set()
    st = np.datetime64(pd.Timestamp(start))
    for s in stocks:
        si = int(np.searchsorted(s["dates"], st))
        for i in range(max(252, si), len(s["c"])):
            all_dates.add(s["dates"][i])
            if s["fired"][i] is not None:
                by_date[s["dates"][i]].append(dict(stock=s, i=i, signal=s["fired"][i], universe=s["universe"], name=s["name"], ret5=0.0))
    openp, legs, deals = {}, [], {}
    watch = {}          # key -> (deal_id, sell_price, until_idx, s)
    nd = 0
    def open_leg(s, i, deal):
        openp[(s["universe"], s["name"])] = Pos(s, i, deal, P)
    for d in sorted(all_dates):
        exited = set()
        for key in list(openp):
            p = openp[key]; s = p.s; jn = p.e + p.k + 1
            if jn >= len(s["c"]) or s["dates"][jn] != d: continue
            r = step(p, P)
            if r is None: continue
            px, reason, cd = r; j = p.e + p.k
            sv = D.TRADE_SIZE * px / p.E; ch = D.charges_rs(D.TRADE_SIZE, sv); pnl = sv - D.TRADE_SIZE - ch
            legs.append(dict(deal=p.deal, universe=s["universe"], stock=s["name"], entry_date=pd.Timestamp(s["dates"][p.e]),
                             exit_date=pd.Timestamp(d), days=p.k, reason=reason, entry_price=p.E, exit_price=px,
                             signal=deals[p.deal]["signal"], ret=pnl / D.TRADE_SIZE * 100, pnl=pnl, status="closed"))
            del openp[key]; exited.add(key)
            dl = deals[p.deal]
            if reason in P["re_reasons"] and dl["rebuys"] < P["re_max"]:
                watch[key] = (p.deal, px, j + P["re_days"], s)
        # re-entry watch (before new fires, so a re-buy keeps its deal)
        for key in list(watch):
            if key in exited: continue
            deal, sp, until, s = watch[key]
            j = int(np.searchsorted(s["dates"], d))
            if j >= len(s["c"]) or s["dates"][j] != d: continue
            if j > until: del watch[key]; continue
            if key in openp: del watch[key]; continue
            if s["c"][j] > sp * (1 + P["re_pct"] / 100) and not D._locked_up(s["o"], s["h"], s["l"], s["c"], j):
                if slots is not None and len(openp) >= slots: continue
                open_leg(s, j, deal); deals[deal]["rebuys"] += 1; del watch[key]
        cands = [c_ for c_ in by_date.get(d, []) if (c_["universe"], c_["name"]) not in openp
                 and (c_["universe"], c_["name"]) not in exited]
        for cand in rank(cands, D.PRIORITY):
            s, i = cand["stock"], cand["i"]; key = (s["universe"], s["name"])
            if slots is not None and len(openp) >= slots: continue
            if D._locked_up(s["o"], s["h"], s["l"], s["c"], i) or not s["c"][i] > 0: continue
            watch.pop(key, None)
            nd += 1; deals[nd] = dict(deal=nd, universe=s["universe"], stock=s["name"], signal=cand["signal"],
                                      entry_date=pd.Timestamp(d), rebuys=0)
            open_leg(s, i, nd)
    for p in openp.values():
        s = p.s; last = len(s["c"]) - 1
        mv = D.TRADE_SIZE * s["c"][last] / p.E; ch = D.charges_rs(D.TRADE_SIZE, mv); u = mv - D.TRADE_SIZE - ch
        legs.append(dict(deal=p.deal, universe=s["universe"], stock=s["name"], entry_date=pd.Timestamp(s["dates"][p.e]),
                         exit_date=pd.NaT, days=last - p.e, reason="open", entry_price=p.E, exit_price=s["c"][last],
                         signal=deals[p.deal]["signal"], ret=u / D.TRADE_SIZE * 100, pnl=u, status="open"))
    L = pd.DataFrame(legs)
    g = L.groupby("deal").agg(pnl=("pnl", "sum"), days=("days", "sum"), legs=("pnl", "size"),
                              open=("status", lambda x: (x == "open").any()), last_exit=("exit_date", "max"),
                              first_reason=("reason", "first"), last_reason=("reason", "last"))
    Dl = pd.DataFrame(list(deals.values())).set_index("deal").join(g)
    Dl["ret"] = Dl.pnl / D.TRADE_SIZE * 100
    Dl["year"] = Dl.entry_date.dt.year
    return L, Dl


def prod_rule(s, i):
    g = s["sig"][i]
    if "REV" in g: return "REV"
    if "MOM" in g: return "MOM"
    return None
