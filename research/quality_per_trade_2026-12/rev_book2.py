from common import *
from rev_wf import book_rule, PF
D.BACKSTOP_PCT = 30.0
rows = []
for nm, cond in {"MOM+SURGE only": lambda s, i: False,
                 "+ REV dd20<=-5 & atr>=4.5 (blind WF pick)": lambda s, i: s["feat"]["mkt_dd20"][i] <= -5 and s["atr_pct"][i] >= 4.5}.items():
    for slots in (None, 50):
        L, Dl = Q.run(FS, book_rule(cond), PF, slots=slots); st = stats(Dl); rv = Dl[Dl.signal == "REV"]; ms = Dl[Dl.signal != "REV"]
        rows.append(dict(book=nm, cap="none" if slots is None else "Rs 10L", deals=len(Dl), rev=len(rv), avg=st["avg"], core=st["core"], win=st["win"],
                         pnl_L=st["pnl_L"], rev_avg=rv.ret.mean(), rev_win=(rv.ret > 0).mean() * 100, momsurge_avg=ms.ret.mean(), momsurge_pnl_L=ms.pnl.sum() / 1e5,
                         **{f"avg{y}": st[f"avg{y}"] for y in YEARS}, **{f"rev{y}": rv[rv.year == y].ret.mean() for y in YEARS}))
D.BACKSTOP_PCT = 20.0
pd.set_option("display.width", 260)
txt = pd.DataFrame(rows).round(2).to_string(index=False); print(txt); open("results_J_rev.txt", "a").write("\n\nBlind-WF REV filter in the book:\n" + txt + "\n")
