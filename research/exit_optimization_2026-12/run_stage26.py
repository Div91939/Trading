"""Stage 26: wider hard stop on the CURRENT live system (stage 11 re-run after
Smallcap REBOUND was dropped, with stage-25 measures). The -10% close stop
becomes -12/-15/-20/-25%; the intraday backstop stays 10 points below it.
Everything else live (+15% -> +9% lock, 3x ATR trail, 45/60 days, 10% long
trail, add-ons, Rs 10L book, MOM first).
Run: python run_stage26.py -> results_stage26.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "run_stage25.py")).read()
src = src[:src.index("# Part A")].replace("os.path.abspath(__file__)", repr(os.path.join(HERE, "run_stage25.py")))
exec(src)


def runs(stop, start):
    D.HARD_STOP_PCT, D.BACKSTOP_PCT = stop, stop + 10
    r, closed = run(15.0, 9.0, start)
    D.HARD_STOP_PCT, D.BACKSTOP_PCT = 10.0, 20.0
    te = [t for t in closed if t["exit_reason"] == "time_exit"]
    losers = [t for t in closed if t["ret_pct"] < 0]
    r.update(time_exit=len(te) / len(closed) * 100, time_avg=np.mean([t["ret_pct"] for t in te]),
             avg_loss=np.mean([t["ret_pct"] for t in losers]), loss_days=np.mean([t["exit_day"] for t in losers]),
             worst=min(t["ret_pct"] for t in closed))
    return r


rows = []
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    for stop in (10, 12, 15, 20, 25):
        rows.append(dict(window=win, stop=f"-{stop}%" + (" (live)" if stop == 10 else ""), **runs(float(stop), start)))
G = pd.DataFrame(rows).set_index(["window", "stop"])
cols = ["trades", "stopped", "stop_green_close", "time_exit", "time_avg", "win", "avg", "median", "core", "avg_loss",
        "loss_days", "worst", "hold", "main_L", "add_L", "add_rest_L", "system_L"]
out = [__doc__,
       "stopped = % ending at the stop/backstop; stop_green_close = % of those that closed above the buy first; "
       "time_exit/time_avg = % ending at the 45/60-day limit and their avg net %; avg_loss/loss_days = avg net % and days "
       "held of losing trades; add_rest_L = add-on P&L outside the top 10 parent trades; P&L Rs lakh incl. open",
       G[cols].round(2).to_string(),
       "\nAvg net % per trade by entry year:", G[[f"avg{y}" for y in range(2022, 2027)]].round(2).to_string(),
       "\nCore (avg without best 5%) by entry year:", G[[f"core{y}" for y in range(2022, 2027)]].round(2).to_string(),
       "\nMain-book P&L by entry year, Rs L:", G[[f"main{y}" for y in range(2022, 2027)]].round(2).to_string()]
txt = "\n".join(out); print(txt)
open(os.path.join(HERE, "results_stage26.txt"), "w").write(txt + "\n")
