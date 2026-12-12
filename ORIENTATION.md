# Orientation — Algo Trading Project (div91939/trading)

This note briefs a fresh Claude Code session on everything built so far in a
long research+build conversation on claude.ai. Read this fully before touching
anything. Nothing here is a request to redo work — it's context so you don't
duplicate or undo it.

## 1. What this project is

Systematic algorithmic trading research and automation for Indian equities,
across two universes:

- **Combined** — ~29-31 India large/mid-cap stocks, logic in `Combined.py`.
- **Smallcap** — ~100 India microcap stocks, logic in `Smallcap.py`, universe
  defined in `universe_manifest.csv`.

Both run daily via GitHub Actions (`.github/workflows/daily_signals.yml`),
scanning OHLC CSVs (one per stock, updated daily) for entry signals and
emailing the user alerts. **US equities are explicitly out of scope** for all
work described below — ignore any US-related code/data.

Live signals in production: **REV** (mean-reversion), **MOM** (momentum),
**REBOUND** (steep-drop rebound play; on Smallcap it's live, on **Combined it
exists in code but `REBOUND_ENABLED = False`** — not actually alerting there).
Also **SURGE** (restored/added to Combined this session, see §4) and some
others (A1/A5/SPRED) that are out of scope for the research below.

## 2. The core research question this session answered

All prior analysis on this project only looked at **start and end state** of
a trade (entry price vs. exit price) — the user wanted to know if the **path**
a stock's price takes between entry and exit carries information, and whether
that information can be used to make more money.

### 2a. Path archetypes
Discovered ~6 recurring trajectory shapes via clustering on full historical
trade data (not hand-picked): things like "Explosive Runner", "Dip-then-Climb",
"Fast Straight Climb", "Choppy/Long Grind", "Slow Bleed to Stop", "Fast Crash
to Stop" — each with very different win rates and average returns. Stable
across both universes and all three signals (REV/MOM/REBOUND).

### 2b. Can you predict the path, and how early?
Tested with **purged, blind, expanding-window walk-forward validation**
(train only on data before a test block, retrain each fold, no look-ahead) —
the gold-standard protocol for this, validated and written up in
`stoploss_sweep_2026-12.md`'s methodology.

- **Day 0 (the entry signal bar itself): no usable signal.** A classifier
  trained on the entry-trigger snapshot alone scored *worse than a naive
  majority-class guess* (24.7% vs 27.3% baseline on 6-class archetype; AUC
  0.529, basically a coin flip on win/loss). This makes sense: every fire is
  already an extreme-value event by construction (that's why it fired), so
  the degree of extremity doesn't predict which way it breaks next.
- **Day -3 to 0 (lead-up + market regime) barely helps**: AUC only improves
  to 0.569. Market regime features (`mkt_ret5`, `mkt_dd20`, `mkt_vol20`) were
  the top predictors — ahead of any stock-level indicator — but still weak
  standalone (AUC 0.519 alone).
- **Day 3 post-entry is where real signal shows up**: a plain linear
  regression on day-1/2/3 cumulative returns achieves ~0.67 correlation with
  final outcome, blind OOS, stable across 4 test years and both universes.
  HIGH tercile: ~95-99% win rate, +10-12% avg return. LOW tercile: ~25-35%
  win rate, -3% to -6% avg return.
- **Fast Crash to Stop is identifiable almost immediately (day 1)** — it
  front-loads nearly all its damage in session 1. **Slow Bleed to Stop is NOT
  reliably identifiable until day 5-6** — it's a gradual grind, invisible
  early (day-1 recall just 4.4%).

### 2c. Does the day-3 signal actually make more money? (Simulated, not just correlated)
Two very different answers depending on how you use it — **this is the most
important finding of the whole session**, and it's counterintuitive:

- **Cutting predicted-bad trades early at day 3 → makes the book WORSE**
  (-11.9% relative total P&L). Enough of the "bad" trades partially recover
  that cutting early destroys more value than it saves. Classic mean-reversion
  trap.
- **Waiting for day-3 confirmation before entering at all → also makes
  things WORSE.** The skip decision is correct (avoided trades really do
  average ~-5%), but delaying entry means buying at a higher price after the
  move has partly already happened, and the exit target (+7% from entry) now
  needs a fresh move from that higher price. Net: you give back ~2/3 of the
  edge on the good trades you do keep. **Both "exit early" and "enter late"
  lose money despite correctly identifying good vs bad trades** — the edge in
  these entries is front-loaded and time-sensitive.
- **Using the same day-3 signal to SIZE position conviction instead (while
  keeping identical entries/exits) → +101.5% more total P&L**, on slightly
  less capital. E.g. 1.5x size on HIGH-conviction trades, 1.0x MID, 0.5x LOW.
  Positive in every one of 9 independent cuts checked (both universes, all 3
  signals, all 4 OOS folds, zero exceptions). **This is the one actionable,
  validated finding: the path-prediction signal pays off as a position-sizing
  lever, not as an entry/exit-timing lever.** Not yet deployed to production.

Full write-ups for all of this are saved as project docs (readable via the
Projects tool / claude.ai "Algo" project): `path_archetype_analysis_2026-12.md`,
`day0_classification_accuracy_2026-12.md`,
`day_minus3_to_0_classification_2026-12.md`,
`path_prediction_sizing_2026-12.md`.

## 3. The exit rule (user-defined, now the standard across all work)

Replacing the project's older "concurrent exit" rule (5% target / 25%
trailing / day-10 cut), the user specified and this session adopted:

- **Success**: price crosses **+7%** above entry → arms a **2% trailing
  stop** from the current peak (so min realized profit ≈ +4.86-5%, upside
  uncapped until the trail is hit).
- **Failure 1**: price drops **-10%** below entry before the trail arms →
  hard stop, exit at -10%.
- **Failure 2**: neither triggers within **30 trading days** → exit at
  whatever the close is then.

Validated via a **17-point stop-loss grid sweep** (purged walk-forward):
the -10% hard stop is actually too tight — it cuts trades that would have
recovered. **-25% is the recommended hard stop** instead — same expectancy as
anything looser (flat plateau from -20% to no-stop-at-all) but with the
highest total realized P&L of any level tested and a bounded worst case
(vs. an unbounded -72.79% tail with no stop at all). **This -25% change has
NOT yet been applied to the live dry-run engine** — it still uses -10% per
the user's own dry-run spec. Written up in `stoploss_sweep_2026-12.md`.

Backtested against 2026 YTD real signals: this new exit rule beats the old
one by **+26% more total P&L** on the same trades (Combined: Rs84k→Rs113k;
Smallcap: Rs2.05L→Rs2.52L), mainly because it doesn't force a guaranteed-loss
exit at day 10 and lets winners run past a hard 5% cap.

## 4. Combined.py code changes made this session (local only — see §6 on push access)

- **MOM's ATR≥4.5 and gap≥0.5 filters restored** (these were removed from
  production on 2026-09-08; research this session found removing them hurt
  Combined MOM performance).
- **SURGE signal added to Combined** (ported from Smallcap.py's existing
  SURGE logic/pattern — Combined didn't have it before). Parameters (5,20,85)
  chosen per earlier October research in this project
  (`exit_standard_results_2026-10.md`) that found this config clears both the
  win-rate and return bars with no market-regime gate needed.
- Both changes are fully wired into detection, pending/day-1 follow-up logic,
  email body text, and chart markers — not bare function additions.
- Smoke-tested against all 31 real stock CSVs with zero crashes.
- **These edits exist only in a local clone in the claude.ai session, never
  pushed to GitHub** (push access problem, see §6). If you don't see these
  changes in the repo already, they haven't landed yet — check with the user
  before assuming either way.

## 5. The dry-run / paper-trading system (the main deliverable, in progress)

Goal: fully automated, hands-off simulation of "take every qualifying
REV/MOM/REBOUND signal, Rs 20,000 per trade, no sizing, one open position per
stock at a time" — so the user can watch what this strategy *would* do with
zero manual picking, before ever risking real money.

### Files (all under `dryrun/` in the repo):
- **`dryrun_update.py`** — the engine. Imports `Combined.py`/`Smallcap.py`
  directly (so it can never drift from the real production signal logic).
  Stateless: re-derives the full trade list from a fixed `START_DATE` constant
  forward, every run, straight from the CSVs the daily scan just updated. No
  separate state file.
  - `START_DATE = "2026-12-11"` — **fresh start, no backfill**. Do not change
    this on a re-run; it's the project's go-live date, not "today".
  - **Same-day entry**: a trade fills at the fire day's own close (not the
    next day's open) — user explicitly required this, since waiting a day
    was seen as unacceptable lag. Documented caveat: this is a small,
    deliberate look-ahead vs. a strict walk-forward backtest (a real order
    placed after seeing the close can't fill at that same close) — accepted
    as fine for paper-trading bookkeeping.
  - Exit rule = §3 above, but hard stop is coded at **-10%**, not the
    research-recommended -25% (not yet reconciled — flag this to the user if
    it comes up).
  - Per-stock blocking (`in_pos_until`) — a stock can't re-fire into an
    existing open position.
  - Signal priority: `if REV / elif MOM / else REBOUND` — a stock can never
    be double-counted if multiple signals would fire the same bar.
  - Scope: REV/MOM/REBOUND only (SURGE/A1/A5/SPRED excluded). Combined
    REBOUND is tracked in the dry run even though `REBOUND_ENABLED = False`
    in Combined.py's actual production alerting — deliberate, documented in
    the file's own docstring and the dashboard footer.
  - Writes `dryrun/dashboard_data.js` — **a `window.DRYRUN_DATA = {...}` JS
    assignment, not a `.json` file fetched over the network** — this is
    specifically so `dashboard.html` can be opened by double-clicking it with
    no local server (browsers block `fetch()` of local files, but not an
    inline `<script src="dashboard_data.js">` tag).
  - **Critical bug found and fixed this session**: `run_smallcap()`'s REBOUND
    check originally did `elif S.check_rebound(F, i):` directly on the return
    value — but `check_rebound()` returns a 2-tuple `(bool, float)`, and any
    non-empty tuple is always truthy in Python regardless of its contents.
    This silently flagged ~98 of ~100 Smallcap stocks as false REBOUND fires
    every day. Fixed by properly unpacking: `reb, _p = S.check_rebound(F, i);
    if reb: ...`. Verified fix against real production pending-signal data
    (`smallcap_pending_followups.json`) — correct output is ~7 Smallcap
    REBOUND/REV fires on a typical day, not ~98. **If you ever see Smallcap
    REBOUND counts that look implausibly high, check this exact line first.**
- **`dashboard.html`** — standalone, **dark-mode only** (no light-theme
  media-query fallback, removed per explicit request), opens via plain
  double-click, no server/build step. Structure:
  - 3 top-level tabs: **Combined**, **Smallcap**, **Total** (pooled).
  - Each has 2 sub-tabs: **Overview** and **Deals**.
  - Overview shows: open trades (count + stock names), capital deployed now
    vs. all-time (recycled), realized/unrealized/total P&L, CAGR, avg/median
    return %, total return %, avg P&L/deal, avg/median holding days, win
    rate, success/failure-1/failure-2 split (the user's own three exit-bucket
    names), and a **buy-and-hold baseline comparison** (equal-weighted basket
    of every stock in that universe, anchored at the same start date, with a
    plain-language verdict: beating/trailing/tied vs. buy-and-hold).
  - Charts: equity curve, strategy-vs-baseline cumulative return, month-wise
    P&L and trade-count bars, return-% distribution, holding-period
    distribution, by-signal (REV/MOM/REBOUND) breakdown.
  - Deals sub-tab: unified open+closed positions table, searchable/
    sortable/filterable/paginated, with a status badge.
- **`.github/workflows/daily_signals.yml`** — one new step added after
  Combined.py/Smallcap.py's own CSV-update steps: runs `dryrun_update.py`
  and commits `dryrun/dashboard_data.js` alongside whatever else that
  workflow already commits. Uses `continue-on-error: true` so a dry-run bug
  never blocks the real signal emails. The user's own cron trigger for this
  workflow is unchanged — this only adds a step, doesn't change *when* it
  runs.

### Known gaps / not-yet-done on the dry-run system:
- Hard stop is -10% in the dry run; research found -25% is better expectancy.
  Not reconciled — ask the user whether to update it.
- `avg_capital_deployed_rs` / CAGR use a **calendar-day approximation** of
  concurrent open positions, not an exact daily ledger — fine as a ballpark,
  flagged as such in the code's own docstring, not something to "fix" without
  being asked.
- No real-money execution layer exists (no broker API integration) — this is
  pure paper-trading/simulation. If the user eventually wants live order
  placement, that's a new, much more careful piece of work (broker
  credentials, risk engine, reconciliation, alerting) — don't casually wire
  this up.

## 6. GitHub push-access situation (why you're being used as the workaround)

Throughout this session, a `mcp__github__*` connector was available with
**read access working fine** (could list repo contents, read files, read
commit history) but **every write attempt (push_files,
create_or_update_file) failed with `403 Resource not accessible by
integration`** — confirmed repeatedly, including after the user checked
GitHub's installation settings. Root cause never conclusively resolved — likely
the installed GitHub App's permission grant is fixed at read-only. A direct
`git push` attempted from the claude.ai session's own shell was also **blocked
by that environment's own auto-mode safety classifier** (not a GitHub
permission issue at all, a different layer) — so two independent blockers
stacked on top of each other there.

This is **why the user is setting you up on their own WSL machine** — with
their own authenticated git/gh credentials, you should have no such
restriction, and `git push` should just work normally. If you ever hit a 403
or similar from a GitHub MCP connector in a Claude Code session instead of
plain git, that's a different, narrower thing — plain `git push` with the
user's own gh-authenticated credentials is the reliable path here, not an
MCP tool.

### Current repo state (last confirmed)
The user has **already manually uploaded** (via GitHub Desktop) a version of
`dryrun/dryrun_update.py`, `dryrun/dashboard.html`, and
`.github/workflows/daily_signals.yml` to GitHub directly — confirmed via
commit history. The **latest fixes** (same-day entry, the tuple-bug fix, the
dark-mode-only styling, no-log removal) were sent to the user as direct file
downloads (not yet confirmed pushed to GitHub as of this note) — **check
`dryrun/dryrun_update.py` in the repo for `entry_idx = i` and `reb, _p =
S.check_rebound(F, i)` before assuming either the same-day-entry fix or the
tuple-bug fix is actually live in the repo.** If those lines aren't there,
the user hasn't uploaded the latest version yet.

## 7. How to pick this up

1. `cd` into the cloned repo, check `git log` and read `dryrun/dryrun_update.py`
   directly — don't trust this note over the actual file contents, which may
   have moved on since this was written.
2. If the user wants you to push changes: just use plain `git add` / `commit`
   / `push` with their own credentials — should work with no permission
   drama, unlike the claude.ai session.
3. Don't re-run or redo the research described in §2-3 — it's done and
   written up in the project's docs (ask the user for access to the "Algo"
   project on claude.ai if you need the full detail, or ask them to paste
   specific findings). Your job going forward is almost certainly continuing
   the dry-run build, reconciling the -10% vs -25% stop question, or
   eventually building a real execution layer if asked.
4. Ask the user directly if anything above seems stale or contradicts what
   you find in the actual repo — this note is a snapshot of one long
   conversation's state, not a live source of truth.
