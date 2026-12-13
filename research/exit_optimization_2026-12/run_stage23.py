"""Stage 23: signals decided at the OPEN, bought at that open.
REV and MOM are re-evaluated as seen at ~9:15: on the fire day the bar is the
day's open only (open = high = low = close = open; history before it is
real), using the live rules unchanged (morning_fires.py). A fire buys at that
same open. Exit unchanged (ratchet, checked on closes, starting with the buy
day's own close/low/high), Rs 20k, Rs 10L book, MOM first, add-ons as live.
Slots freed by a sell at day d's close are NOT available at day d's open.
The trail width uses the ATR known the evening before.
Compared with the live book (signal at the close, bought at that close).
Run: python morning_fires.py morning; python run_stage23.py -> results_stage23.txt"""
import os, sys, pickle, inspect
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
import dryrun_update as D

pd.set_option("display.width", 260)
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
MF = pickle.load(open(os.path.join(HERE, "fires_morning.pkl"), "rb"))

# morning stocks: same bars, fires from the 9:15 view, same split quarantine
SM = []
for s in ST:
    f = MF.get((s["universe"], s["name"]))
    fired = [None] * len(s["c"])
    for i, v in (f or {}).items():
        fired[i] = v
    for ad in s["artifact_dates"]:
        j = int(np.searchsorted(s["dates"], np.datetime64(ad)))
        for i in range(max(0, j - D.MAX_HOLD - 10), min(len(fired), j + D.SPLIT_AFTER_BARS + 1)):
            fired[i] = None
    SM.append(dict(s, fired=fired))

# run_book, patched for buying at the fire day's open
src = inspect.getsource(D.run_book)
for a, b in [("def run_book(", "def run_book_open("),
             ('entry_price = s["c"][entry_idx] if entry_mode == "close" else s["o"][entry_idx]',
              'entry_price = s["o"][entry_idx]'),
             ('s["dates"], entry_idx, entry_price,', 's["dates"], entry_idx - 1, entry_price,'),
             ('trail_pct=trail_pct_for(s["atr_pct"][i])', 'trail_pct=trail_pct_for(s["atr_pct"][i - 1])'),
             ("active = [x for x in active if x is None or x > d]",
              "active = [x for x in active if x is None or x >= d]")]:
    assert src.count(a) == 1, a
    src = src.replace(a, b)
exec(src, D.__dict__)
STOPS = ("hard_stop_10pct", "backstop_20pct")


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean())


def run(kind, start, sigs=("REV", "MOM")):
    if kind == "open":
        D.RATCHET_MAX_DAYS += 1; D.RATCHET_WINNER_DAYS += 1      # the sim starts one bar early
        stocks = [dict(s, fired=[v if v in sigs else None for v in s["fired"]]) for s in SM]
        closed, openp, _, skipped = D.run_book_open(stocks, start_date=start, entry_mode="close")
        D.RATCHET_MAX_DAYS -= 1; D.RATCHET_WINNER_DAYS -= 1
        for t in closed:
            t["exit_day"] -= 1
    else:
        stocks = [dict(s, fired=[v if v in sigs else None for v in s["fired"]]) for s in ST]
        closed, openp, _, skipped = D.run_book(stocks, start_date=start)
    ac, ao, _ = D.run_addons(stocks, closed, openp)
    m = np.array([t["ret_pct"] for t in closed])
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    r = dict(trades=len(m), rev=sum(t["signal"] == "REV" for t in closed), mom=sum(t["signal"] == "MOM" for t in closed),
             skipped_full=sum(1 for x in skipped if x["reason"] == "book_full"),
             stopped=np.mean([t["exit_reason"] in STOPS for t in closed]) * 100,
             win=(m > 0).mean() * 100, avg=m.mean(), median=np.median(m), core=core(m),
             hold=np.mean([t["exit_day"] for t in closed]),
             main_L=main_L, add_L=add_L, system_L=main_L + add_L)
    for sg in ("REV", "MOM"):
        r[f"avg_{sg}"] = np.mean([t["ret_pct"] for t in closed if t["signal"] == sg] or [np.nan])
    for y in range(2022, 2027):
        r[f"avg{y}"] = np.mean([t["ret_pct"] for t in closed if pd.Timestamp(t["entry_date"]).year == y] or [np.nan])
        r[f"sys{y}"] = (sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y)
                        + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r


rows = []
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    rows.append(dict(window=win, book="LIVE: signal at close, buy close", **run("close", start)))
    rows.append(dict(window=win, book="signal at open, buy open", **run("open", start)))
    rows.append(dict(window=win, book="  open: REV only", **run("open", start, ("REV",))))
    rows.append(dict(window=win, book="  open: MOM only", **run("open", start, ("MOM",))))
G = pd.DataFrame(rows).set_index(["window", "book"])

# how different are the fires themselves? (every fire, no budget, 2022-07 ->)
t0 = np.datetime64("2022-07-01")
both = only_c = only_o = 0
per = {"REV": [0, 0, 0], "MOM": [0, 0, 0]}
for s, m in zip(ST, SM):
    for i in range(len(s["c"])):
        if s["dates"][i] < t0:
            continue
        a, b = s["fired"][i] if s["fired"][i] in ("REV", "MOM") else None, m["fired"][i]
        for sg in ("REV", "MOM"):
            ia, ib = a == sg, b == sg
            if ia and ib: per[sg][0] += 1
            elif ia: per[sg][1] += 1
            elif ib: per[sg][2] += 1

cols = ["trades", "rev", "mom", "skipped_full", "stopped", "win", "avg", "median", "core", "avg_REV", "avg_MOM",
        "hold", "main_L", "add_L", "system_L"]
out = [__doc__,
       "Every fire, Jul 2022 -> now (before the budget): same day at both | close only | open only",
       *[f"  {sg}: {v[0]} | {v[1]} | {v[2]}" for sg, v in per.items()],
       "\nBooks (P&L Rs lakh incl. open; core = avg net % without the best 5% of trades):",
       G[cols].round(2).to_string(),
       "\nAvg net % per trade by entry year:", G[[f"avg{y}" for y in range(2022, 2027)]].round(2).to_string(),
       "\nRealized system P&L (main + add-ons) by entry year, Rs L:",
       G[[f"sys{y}" for y in range(2022, 2027)]].round(2).to_string()]
txt = "\n".join(out); print(txt)
open(os.path.join(HERE, "results_stage23.txt"), "w").write(txt + "\n")
