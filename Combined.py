"""
combined_new.py  —  Daily Signal Scanner (New Strategy)
========================================================
Two strategies, both regime-gated:

  REGIME DETECTION (runs first on every bar):
    UP    → price above rising MA50, ADX > threshold, DI+ > DI-
    DOWN  → price below falling MA50, ADX > threshold, DI- > DI+
    RANGE → everything else

  REV signal  (recall-optimized, no regime/ADX gate — v2, tuned per-stock):
    - N-day return  < RevDD       (meaningful dislocation; N = RevWindow, per-stock)
    - Volume ratio  > RevVol      (real participation, not drift)
    NOTE: earlier versions also required RANGE regime + ADX ceiling. Both were
    found to actively *hurt* recall AND return quality — the sharpest, most
    tradeable part of a reversal often gets misclassified as DOWN regime /
    high ADX, so gating on them threw out the best trades along with noise.
    Dropped both gates after a ground-truth minima audit + per-stock grid
    search (window/threshold sweep, 25% SL-capped forward returns).
    → Hold 30 days, 25% stop loss

  MOM signal (2-day momentum streak — redefined; same name, new rule):
    - Two consecutive daily gains >= 3% each
    - >= 90% of the 250-day high (not a deep-drawdown bounce)
    - ATR% >= 4.5 (real volatility, not a flat grind)
    - Day-2 opening gap >= 0.5% (continuation, not a slow crawl)
    (ATR/gap filters removed 2026-09-08, restored 2026-12-12.)
    Backtest (n=632/4yr pooled across a broader universe): 89.4% target /
    9.8% stop / 0.8% timeout, avg +4.04%, median +3.66%, win 76.4%, avg hold
    12.1 bars. Fixed thresholds, not per-stock tuned.
    → EXIT: next local high >= entry+5% (order=1: high[k] > both neighbours),
      sell at the CLOSE one bar after confirmation. 25% hard stop as
      backstop, 120-bar cap. Manual — this scanner alerts entries only.

  SURGE signal (ported from Smallcap.py, added 2026-12-12):
    - 5-day return >= 20%, and close >= 85% of the 52-week high
    - Runs on every stock regardless of its Signals config
    → Hold 30 days, 25% stop loss

  Each stock's "Signals" config field controls which signal(s) actually run
  for it (REV / MOM / BOTH) — set per-stock from a ground-truth recall audit
  + grid search (REV) and train/OOS backtest (MOM). 5 stocks in the original
  30-stock universe had no viable signal of either kind and are excluded
  entirely (see bottom of STOCKS dict).

Run daily. Fetches latest bar, appends to CSV, checks signals, emails alert.
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import ta
import smtplib
import os
import json
import io
import yfinance as yf
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage

# A/B/C confidence grading for REV (and optionally REBOUND). Shared with
# Smallcap.py so the two scanners cannot drift apart. See grading.py for the
# factor list, the walk-forward evidence and the refit instructions.
import grading
import live_rules as LR   # entries + exit rules shared with the dry run (dryrun/dryrun_update.py)

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────

LOG_PATH       = "email_log.json"
EMAIL_SENDER   = "tradingscript1357@gmail.com"
EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD")
EMAIL_RECEIVER = "divyanshdewan@gmail.com",mohanchirag.26@gmail.com,prateeksinha2026@gmail.com,nishant02206@gmail.com,reuel.amin123@gmail.com","anandshivam54321@gmail.com"


# Regime detection — fixed across all stocks
REG_MA_SLOPE = 0.3    # MA50 slope threshold (% over 20 bars)
REG_ADX      = 20     # ADX threshold for trend confirmation

# ── REV v3 — universal, no per-stock tuning ────────────────────────────────
# The whole rule (thresholds, no filter) was grid-searched as a UNIT with
# walk-forward on this 25-stock universe, scored on TOTAL P/L per year rather
# than per-trade average -- scoring on average return alone picks rules that
# fire once a year and contribute nothing to the book.
# Per-stock RevWindow/RevDD/RevVol in STOCKS below are NO LONGER USED by REV
# -- per-stock tuning was tested four separate times in this project and
# never survived out-of-sample (train/OOS correlation r=0.188).
# Walk-forward: +2.67pp edge, 4/6 windows positive.
# Last 12 months on this universe: 74 trades, +9.36% avg, +6.46% median,
# 64.9% win, 41.9% hit>=10%, Rs+69,289 @ Rs10k/fire (ROI +38.5% on peak
# capital of Rs1.8L / 18 concurrent positions). Top-10 stocks = 83% of P/L
# -- more concentrated than the smallcap version of this same rule family.
# A downtrend filter was tested and REJECTED: grid chose filter=OFF in every
# walk-forward fold once frequency was priced into the objective.
REV_PX_MA10 = -4.0    # close this far below its own 10-day average (%)
REV_Z5      = -1.0    # 5-day return, z-scored against its own 252d history
REV_UPL     = 0.0     # min % above the 52-week low (0 = no constraint)
REV_ATR     = 3.5     # min ATR% — needs enough volatility to rebound
REV_RET60   = -40.0   # 60-day return floor — excludes total breakdowns

# ── REBOUND: fitted logistic score -- DISABLED BY DEFAULT ON THIS UNIVERSE ──
# Same signal added to Smallcap.py, ported here for consistency, but the
# corrected walk-forward evidence on THIS 30-stock universe does not clear
# the bar to run live:
#
#   5-window walk-forward (2023-08 -> 2026-08, AFCOM/PARAS excluded from
#   training even though they are not currently gated out of live REV --
#   see the note further down):
#     window   n_test  signals   AUC    P/L mean   P/L median   win%
#     W1         1554      747  0.517    +12.75%      +9.30%    63.2%
#     W2         2088       63  0.558     +2.23%     -16.63%    30.2%
#     W3         2632      192  0.662     +0.83%      -8.88%    37.5%
#     W4         1992      152  0.658     -1.57%      -9.15%    23.0%
#     W5         2531       32  0.640     +6.81%      -3.58%    43.8%
#
#   Median P/L is NEGATIVE in 4 of 5 windows and win rate is below 50% in
#   3 of 5. On the Smallcap universe (227 names) the identical construction
#   holds up fine; on this 30-stock universe it does not. Read this as a
#   small-sample problem, not evidence the underlying idea is wrong -- 30
#   stocks isn't enough for a 25-feature fitted score to generalise the way
#   it does on 227. Left wired in and ready to use, but gated off until
#   there's a better reason to trust it here.
#
# To turn it on: set REBOUND_ENABLED = True. Everything else (constants,
# check_rebound, logging, email/plot wiring) is already in place below.
REBOUND_ENABLED = False

# Per-stock config:
#   ticker      — yfinance ticker string
#   csv_path    — local CSV path
#   RevWindow   — lookback (days) for REV's return check (per-stock tuned: 5-20)
#   RevDD       — max RevWindow-day return to trigger REV (negative %)
#   RevVol      — min volume ratio vs 20d avg to trigger REV
#   Signals     — "REV", "MOM", or "BOTH" — which signal(s) run for this stock
#                 (MOM's thresholds are fixed/global — see the MOM_* constants
#                 near check_mom — not per-stock, since they generalized well
#                 across the whole universe without per-stock tuning)
#
# REV params below come from a per-stock grid search (lookback window x
# return threshold x volume threshold) maximizing 25%-SL-capped forward
# return quality, cross-checked against a ground-truth local-minima audit
# for BSE/EDELWEISS/EICHER/INDOTHAI/ORIRAIL/TITAGARH. E2E/HINDZINC/PARAS had
# no combination clear a positive-return bar — left on a conservative
# fallback and flagged; don't expect REV to fire much on those three.

REBOUND_TRIGGER_DD20 = -5.0
REBOUND_TRAIL   = 0.25
REBOUND_MAXHOLD = 60

# Feature keys use ind[] naming (price_vs_ma10 not px_vs_ma10, etc.) to match
# this file's existing compute_indicators() convention rather than Smallcap.py's.
REBOUND_FEATS = ["ret1", "ret5", "ret10", "ret20d", "ret60d", "z5",
                 "price_vs_ma10", "price_vs_ma20", "price_vs_ma50", "ma50_slope",
                 "up_from_low252", "dd_20d", "atr_pct", "rv20", "rv5", "rv_ratio",
                 "bb_width", "pctB", "rsi14", "vol_ratio", "vol_z",
                 "consec_down", "clspos", "gap", "stoch_k"]

REBOUND_SCALER_MEAN = {
    "ret1": -0.65612329, "ret5": -2.73586171, "ret10": -4.01312565,
    "ret20d": -4.02546823, "ret60d": 4.26466177, "z5": -0.49617815,
    "price_vs_ma10": -2.44878087, "price_vs_ma20": -3.63667015, "price_vs_ma50": -3.06687789,
    "ma50_slope": 0.45110424, "up_from_low252": 92.45784644, "dd_20d": -11.63268406,
    "atr_pct": 4.77923722, "rv20": 46.61896169, "rv5": 41.88272303,
    "rv_ratio": 0.91308612, "bb_width": 21.39502873, "pctB": 0.28885649,
    "rsi14": 43.48797990, "vol_ratio": 0.92306671, "vol_z": -0.11063111,
    "consec_down": 1.47916798, "clspos": 0.41362415, "gap": 0.17858727,
    "stoch_k": 29.52459123,
}
REBOUND_SCALER_SCALE = {
    "ret1": 2.93464906, "ret5": 5.90835414, "ret10": 8.27067161,
    "ret20d": 13.62750026, "ret60d": 32.32508159, "z5": 0.81151178,
    "price_vs_ma10": 4.14323708, "price_vs_ma20": 6.14418610, "price_vs_ma50": 12.35119176,
    "ma50_slope": 5.18336851, "up_from_low252": 121.59496602, "dd_20d": 6.59037496,
    "atr_pct": 1.93899131, "rv20": 20.09222619, "rv5": 27.29822819,
    "rv_ratio": 0.40249642, "bb_width": 13.98064528, "pctB": 0.21705860,
    "rsi14": 9.31022160, "vol_ratio": 0.95350291, "vol_z": 0.92655801,
    "consec_down": 1.78373979, "clspos": 2.63537699, "gap": 1.96365344,
    "stoch_k": 20.55871288,
}
REBOUND_COEF = {
    "ret1": -0.05334801, "ret5": -0.18344443, "ret10": -0.06435885,
    "ret20d": +0.03379477, "ret60d": -0.04991313, "z5": +0.11054393,
    "price_vs_ma10": -0.14510386, "price_vs_ma20": +0.36385225, "price_vs_ma50": -0.04934408,
    "ma50_slope": -0.02357428, "up_from_low252": +0.10372912, "dd_20d": -0.31614346,
    "atr_pct": +0.27153541, "rv20": -0.13440608, "rv5": +0.05732904,
    "rv_ratio": +0.04727853, "bb_width": -0.03045100, "pctB": -0.00630711,
    "rsi14": +0.09044068, "vol_ratio": +0.06231850, "vol_z": -0.01716173,
    "consec_down": -0.06081502, "clspos": +0.02722152, "gap": +0.00263720,
    "stoch_k": +0.05711946,
}
REBOUND_INTERCEPT = -1.36375382
REBOUND_THRESHOLD = 0.27904374

STOCKS = {
    "ADANIENT": {
        "ticker":   "ADANIENT.NS",
        "csv_path": "Data/adanient.csv",
        "Signals":  "BOTH",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "ADANIGREEN": {
        "ticker":   "ADANIGREEN.NS",
        "csv_path": "Data/adanigreen.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "ADANIPOWER": {
        "ticker":   "ADANIPOWER.NS",
        "csv_path": "Data/adanipower.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "AFCOM": {
        "ticker":   "AFCONS.NS",  # VERIFY TICKER before relying on auto-fetch
        "csv_path": "Data/afcom.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "BEML": {
        "ticker":   "BEML.NS",
        "csv_path": "Data/beml.csv",
        "Signals":  "BOTH",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.9,
    },
    "BSE": {
        "ticker":   "BSE.NS",
        "csv_path": "Data/bse.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "CDSL": {
        "ticker":   "CDSL.NS",
        "csv_path": "Data/cdsl.csv",
        "Signals":  "BOTH",   # which signal(s) to check for this stock
        "RevWindow": 10, "RevDD": -3, "RevVol": 0.7,
    },
    "DOLATALGO": {
        "ticker":   "DOLATALGO.BO",  # VERIFY TICKER before relying on auto-fetch
        "csv_path": "Data/dolatalgo.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 10, "RevDD": -3, "RevVol": 0.7,
    },
    "E2E": {
        "ticker":   "E2E.NS",
        "csv_path": "Data/e2e.csv",
        "Signals":  "MOM",   # which signal(s) to check for this stock
    },
    "EDELWEISS": {
        "ticker":   "EDELWEISS.BO",
        "csv_path": "Data/edelweiss.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "EICHER": {
        "ticker":   "EICHERMOT.BO",
        "csv_path": "Data/eicher.csv",
        "Signals":  "BOTH",   # which signal(s) to check for this stock
        "RevWindow": 10, "RevDD": -3, "RevVol": 0.7,
    },
    "GRSE": {
        "ticker":   "GRSE.NS",
        "csv_path": "Data/grse.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "HINDCOPPER": {
        "ticker":   "HINDCOPPER.NS",
        "csv_path": "Data/hindcopper.csv",
        "Signals":  "BOTH",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "HINDZINC": {
        "ticker":   "HINDZINC.BO",
        "csv_path": "Data/hindzinc.csv",
        "Signals":  "MOM",   # which signal(s) to check for this stock
    },
    "INDOTHAI": {
        "ticker":   "INDOTHAI.NS",
        "csv_path": "Data/indothai.csv",
        "Signals":  "MOM",   # which signal(s) to check for this stock
    },
    "MAZDOCK": {
        "ticker":   "MAZDOCK.NS",
        "csv_path": "Data/mazdock.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.9,
    },
    "ORIRAIL": {
        "ticker":   "ORIRAIL.BO",
        "csv_path": "Data/orirail.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 10, "RevDD": -3, "RevVol": 0.8,
    },
    "RAPICUT": {
        "ticker":   "RAPICUT.BO",  # VERIFY TICKER before relying on auto-fetch
        "csv_path": "Data/rapicut.csv",
        "Signals":  "BOTH",   # which signal(s) to check for this stock
        "RevWindow": 20, "RevDD": -3, "RevVol": 0.7,
    },
    "RECLTD": {
        "ticker":   "RECLTD.NS",
        "csv_path": "Data/recltd.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 1.0,
    },
    "REFEX": {
        "ticker":   "REFEX.NS",
        "csv_path": "Data/refex.csv",
        "Signals":  "BOTH",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "SBIN": {
        "ticker":   "SBIN.NS",
        "csv_path": "Data/sbin.csv",
        "Signals":  "BOTH",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "SWITCHTE": {
        "ticker":   "SWITCHTE.BO",  # VERIFY TICKER before relying on auto-fetch
        "csv_path": "Data/switchte.csv",
        "Signals":  "MOM",   # which signal(s) to check for this stock
    },
    "TITAGARH": {
        "ticker":   "TITAGARH.NS",
        "csv_path": "Data/titagarh.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.7,
    },
    "TITAN": {
        "ticker":   "TITAN.NS",
        "csv_path": "Data/titan.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 10, "RevDD": -3, "RevVol": 0.7,
    },
    "TRENT": {
        "ticker":   "TRENT.NS",
        "csv_path": "Data/trent.csv",
        "Signals":  "REV",   # which signal(s) to check for this stock
        "RevWindow": 15, "RevDD": -3, "RevVol": 0.7,
    },
    "NETWEB": {
        "ticker":   "NETWEBTECH.NS",  # VERIFY TICKER before relying on auto-fetch
        "csv_path": "Data/netweb.csv",
        "Signals":  "BOTH",
        # REV: window=5,ret<-3%,vol>0.6x -> train N=5 +18.18%/80%win, OOS N=12 +9.26%/50%win
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.6,
        # MOM (global thresholds): N=9 historical fires, caught two 60-90%+ moves
        # against several -4..-18% losers -- classic MOM asymmetric payoff shape.
    },
    "PROZONER": {
        "ticker":   "PROZONER.NS",  # VERIFY TICKER before relying on auto-fetch
        "csv_path": "Data/prozoner.csv",
        "Signals":  "BOTH",
        # REV: window=5,ret<-10%,vol>0.6x -> train N=20 +3.64%/65%win, OOS N=8 +16.29%/75%win
        "RevWindow": 5, "RevDD": -10, "RevVol": 0.6,
        # MOM (global thresholds): explicitly validated this session -- 5 Mar 2025
        # entry @ 31.51 rode a 20% trailing stop to +79.85% of a 127% underlying move.
    },
    "PARAS": {
        "ticker":   "PARAS.NS",
        "csv_path": "Data/paras.csv",
        "Signals":  "REV",
        # Re-included: wider grid search (window=5,ret<-3%,vol>0.6x) found N=13,
        # +6.57% avg, but only 46.2% win -- moderate confidence, small sample.
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.6,
    },
    "SRMENERGY": {
        "ticker":   "SRMENERGY.BO",  # confirmed from your existing Circuit_Check.py
        "csv_path": "Data/srmenergy.csv",
        "Signals":  "MOM",
        # No viable REV config found (wide grid, window 5-60, ret -3 to -30%).
        # MOM only: N=6, +3.64% avg, 50% win -- thin sample, low confidence.
    },
    "TATATECH": {
        "ticker":   "TATATECH.NS",
        "csv_path": "Data/tatatech.csv",
        "Signals":  "REV",
        # LOW CONFIDENCE: N=8 only (~2.5yr history). window=5,ret<-8%,vol>0.6x
        # -> +4.15% avg, 50% win. Worth monitoring, not fully trusted yet.
        "RevWindow": 5, "RevDD": -8, "RevVol": 0.6,
    },
    "ADANIENSOL": {
        "ticker":   "ADANIENSOL.NS",
        "csv_path": "Data/adaniensol.csv",
        "Signals":  "REV",
        # Re-included: wider grid (window=5,ret<-3%,vol>0.6x) found a much larger
        # sample than the original tuning pass -- N=42, +4.38% avg, 50% win.
        "RevWindow": 5, "RevDD": -3, "RevVol": 0.6,
    },
    # Excluded — no viable signal found in tuning (REV grid search + MOM both
    # failed to clear a positive-return bar, or actively negative): RUDRA
    # (only ~7 months of history; REV avg -5.80% win 20%; 0 MOM fires — revisit
    # once it has a longer track record).
}

# ─────────────────────────────────────────────────────────────────────────────
# 1. FETCH + UPDATE CSV
# ─────────────────────────────────────────────────────────────────────────────

def fetch_and_update_csv(ticker, csv_path):
    stock = yf.Ticker(ticker)
    info  = stock.info

    company_name = info.get("longName") or info.get("shortName") or ticker
    avg_volume   = info.get("averageDailyVolume10Day") or 0
    volume       = info.get("volume") or 0

    hist = stock.history(period="1d", interval="1d")
    if hist.empty:
        return None, None

    today_str = hist.index[-1].strftime("%d-%m-%Y")
    new_row = {
        "Date":         today_str,
        "Open":         round(float(hist["Open"].iloc[-1]),  2),
        "High":         round(float(hist["High"].iloc[-1]),  2),
        "Low":          round(float(hist["Low"].iloc[-1]),   2),
        "Close":        round(float(hist["Close"].iloc[-1]), 2),
        "Volume":       volume,
        "Avg_Volume":   avg_volume,
        "Dividends":    round(float(hist["Dividends"].iloc[-1]), 2),
        "Stock Splits": round(float(hist["Stock Splits"].iloc[-1]), 2),
    }

    if not os.path.exists(csv_path):
        os.makedirs(os.path.dirname(csv_path), exist_ok=True)
        pd.DataFrame([new_row]).to_csv(csv_path, index=False)
    else:
        df = pd.read_csv(csv_path)
        df = df.dropna(how="all").drop_duplicates(subset="Date", keep="last")
        df.columns = df.columns.str.strip()
        if today_str in df["Date"].values:
            idx = df.index[df["Date"] == today_str][0]
            for col in ["Open", "High", "Low", "Close", "Volume", "Avg_Volume"]:
                df.loc[idx, col] = new_row[col]
        else:
            df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
        df.to_csv(csv_path, index=False)

    df = pd.read_csv(csv_path)
    meta = {
        "company":    company_name,
        "ticker":     ticker,
        "date":       today_str,
        "volume":     volume,
        "avg_volume": avg_volume,
    }
    return df, meta

# ─────────────────────────────────────────────────────────────────────────────
# 2. COMPUTE INDICATORS
# ─────────────────────────────────────────────────────────────────────────────

def compute_indicators(df):
    df = df.dropna(subset=["Open", "High", "Low", "Close"]).reset_index(drop=True)
    close = np.array(df["Close"], dtype=float)
    opn   = np.array(df["Open"],  dtype=float)
    high  = np.array(df["High"],  dtype=float)
    low   = np.array(df["Low"],   dtype=float)
    vol   = np.array(df["Volume"], dtype=float)
    n     = len(close)

    # MA50 and slope
    ma50 = pd.Series(close).rolling(50).mean().values
    ma50_slope = np.full(n, np.nan)
    for i in range(20, n):
        if not np.isnan(ma50[i]) and not np.isnan(ma50[i-20]) and ma50[i-20] != 0:
            ma50_slope[i] = (ma50[i] - ma50[i-20]) / ma50[i-20] * 100

    price_vs_ma50 = np.where(ma50 > 0, (close - ma50) / ma50 * 100, np.nan)

    # ── Legacy features (no longer used by MOM, which was redefined to a
    # 2-day streak rule below) — left computed in case anything downstream
    # still reads them; harmless if unused. ──────────────────────────────
    # 10-bar MA50 slope (distinct from the 20-bar ma50_slope used by regime/v1)
    ma50_slope_10 = np.full(n, np.nan)
    for i in range(10, n):
        if not np.isnan(ma50[i]) and not np.isnan(ma50[i-10]) and ma50[i-10] != 0:
            ma50_slope_10[i] = (ma50[i] - ma50[i-10]) / ma50[i-10] * 100

    vol_ma5  = pd.Series(vol).rolling(5).mean().values
    vol_ma20_own = pd.Series(vol).rolling(20).mean().values
    with np.errstate(divide="ignore", invalid="ignore"):
        vol_expansion = np.where(vol_ma20_own > 0, vol_ma5 / vol_ma20_own, np.nan)

    # Days since price last crossed ABOVE MA50 (inf until the first cross)
    above = close > ma50
    days_since_ma50_cross = np.full(n, np.inf)
    last_cross = -np.inf
    for i in range(n):
        if i > 0 and above[i] and not above[i-1]:
            last_cross = i
        days_since_ma50_cross[i] = i - last_cross

    # ADX, DI+, DI-
    adxi    = ta.trend.ADXIndicator(df["High"], df["Low"], df["Close"], window=14)
    adx     = np.array(adxi.adx())
    di_plus = np.array(adxi.adx_pos())
    di_minus= np.array(adxi.adx_neg())

    # Volume ratio vs 20d average
    vol_ma20  = pd.Series(vol).rolling(20).mean().values
    with np.errstate(divide="ignore", invalid="ignore"):
        vol_ratio = np.where(vol_ma20 > 0, vol / vol_ma20, np.nan)

    # 20d and 60d returns
    ret20d = np.full(n, np.nan)
    ret60d = np.full(n, np.nan)
    for i in range(60, n):
        if close[i-20] > 0: ret20d[i] = (close[i] - close[i-20]) / close[i-20] * 100
        if close[i-60] > 0: ret60d[i] = (close[i] - close[i-60]) / close[i-60] * 100

    # RSI for chart display only
    rsi14 = np.array(ta.momentum.RSIIndicator(df["Close"], window=14).rsi())

    # BB for chart display only
    bb     = ta.volatility.BollingerBands(df["Close"], window=20, window_dev=2)
    bb_up  = np.array(bb.bollinger_hband())
    bb_low = np.array(bb.bollinger_lband())
    bb_mid = np.array(bb.bollinger_mavg())

    # REV v3 inputs (universal, replaces per-stock RevWindow/RevDD/RevVol)
    ma10 = pd.Series(close).rolling(10).mean().values
    price_vs_ma10 = np.where(ma10 > 0, (close - ma10) / ma10 * 100, np.nan)

    ret5_v3 = np.full(n, np.nan)
    ret5_v3[5:] = (close[5:] - close[:-5]) / close[:-5] * 100
    _s5 = pd.Series(ret5_v3)
    z5 = ((_s5 - _s5.rolling(252, min_periods=60).mean())
          / _s5.rolling(252, min_periods=60).std()).values

    rmin252 = pd.Series(close).rolling(252, min_periods=20).min().values
    up_from_low252 = np.where(rmin252 > 0, (close - rmin252) / rmin252 * 100, np.nan)

    tr_v3 = np.full(n, np.nan)
    for i in range(1, n):
        tr_v3[i] = max(high[i]-low[i], abs(high[i]-close[i-1]), abs(low[i]-close[i-1]))
    atr_pct = np.where(close > 0, pd.Series(tr_v3).rolling(14).mean().values / close * 100, np.nan)

    # ── MOM input (2-day momentum streak — see check_mom) ───────────────
    rmax250 = pd.Series(close).rolling(250, min_periods=60).max().values
    pct_of_250high = np.where(rmax250 > 0, close / rmax250 * 100, np.nan)

    # ── SURGE inputs (see check_surge): k-day return, and position vs the
    #    true 52-week HIGH (uses highs, not closes) ───────────────────────
    surge_ret = np.full(n, np.nan)
    if n > SURGE_DAYS:
        surge_ret[SURGE_DAYS:] = (close[SURGE_DAYS:] - close[:-SURGE_DAYS]) / close[:-SURGE_DAYS] * 100
    hi52 = pd.Series(high).rolling(252, min_periods=120).max().values
    pct_of_52whigh = np.where(hi52 > 0, close / hi52 * 100, np.nan)

    # ── extra fields needed only by REBOUND (everything above this line is
    #    unchanged from the original file) ──────────────────────────────────
    ret1 = np.full(n, np.nan); ret1[1:] = (close[1:]-close[:-1])/close[:-1]*100
    ret5 = ret5_v3
    ret10 = np.full(n, np.nan); ret10[10:] = (close[10:]-close[:-10])/close[:-10]*100
    ma20_own = pd.Series(close).rolling(20).mean().values
    price_vs_ma20 = np.where(ma20_own > 0, (close-ma20_own)/ma20_own*100, np.nan)
    hi20 = pd.Series(close).rolling(20).max().values
    dd_20d = (close/hi20-1)*100
    logr_reb = np.concatenate([[np.nan], np.diff(np.log(np.maximum(close, 1e-9)))])
    rv20_reb = pd.Series(logr_reb).rolling(20).std().values*np.sqrt(252)*100
    rv5_reb = pd.Series(logr_reb).rolling(5).std().values*np.sqrt(252)*100
    with np.errstate(divide="ignore", invalid="ignore"):
        rv_ratio = rv5_reb/rv20_reb
    bwid = bb_up-bb_low
    bb_width = np.where(ma20_own > 0, bwid/ma20_own*100, np.nan)
    pctB = np.where(bwid > 0, (close-bb_low)/bwid, np.nan)
    vs_reb = pd.Series(vol)
    vol_z = ((vs_reb-vs_reb.rolling(60, min_periods=20).mean())
            / vs_reb.rolling(60, min_periods=20).std()).values
    down1 = (ret1 < 0).astype(float)
    consec_down = np.zeros(n)
    for _i in range(1, n):
        consec_down[_i] = consec_down[_i-1]+1 if (not np.isnan(down1[_i]) and down1[_i]) else 0
    rng_hl = high-low
    clspos = np.divide(close-low, rng_hl, out=np.full(n, np.nan), where=rng_hl > 0)
    gap = np.full(n, np.nan); gap[1:] = (opn[1:]/close[:-1]-1)*100
    ll14 = pd.Series(low).rolling(14).min().values
    hh14 = pd.Series(high).rolling(14).max().values
    stoch_k = 100*(close-ll14)/np.where((hh14-ll14) > 0, hh14-ll14, np.nan)

    return dict(
        close=close, high=high, low=low, vol=vol, open=opn,
        ma50=ma50, ma50_slope=ma50_slope, price_vs_ma50=price_vs_ma50,
        ma50_slope_10=ma50_slope_10, vol_expansion=vol_expansion,
        days_since_ma50_cross=days_since_ma50_cross,
        adx=adx, di_plus=di_plus, di_minus=di_minus,
        vol_ratio=vol_ratio, vol_ma20=vol_ma20,
        ret20d=ret20d, ret60d=ret60d,
        rsi14=rsi14, bb_up=bb_up, bb_low=bb_low, bb_mid=bb_mid,
        price_vs_ma10=price_vs_ma10, z5=z5,
        up_from_low252=up_from_low252, atr_pct=atr_pct,
        # ── REBOUND-only fields (see the constants block above check_rev) ──
        ret1=ret1, ret5=ret5, ret10=ret10, price_vs_ma20=price_vs_ma20,
        dd_20d=dd_20d, rv20=rv20_reb, rv5=rv5_reb, rv_ratio=rv_ratio,
        bb_width=bb_width, pctB=pctB, vol_z=vol_z, consec_down=consec_down,
        clspos=clspos, gap=gap, stoch_k=stoch_k,
        pct_of_250high=pct_of_250high,
        surge_ret=surge_ret, pct_of_52whigh=pct_of_52whigh,
    )

# ─────────────────────────────────────────────────────────────────────────────
# 3. REGIME DETECTION
# ─────────────────────────────────────────────────────────────────────────────

def get_regime(ind, i):
    """Returns 'UP', 'DOWN', or 'RANGE'."""
    vals = [ind["ma50_slope"][i], ind["adx"][i],
            ind["price_vs_ma50"][i], ind["di_plus"][i], ind["di_minus"][i]]
    if any(np.isnan(v) for v in vals):
        return "RANGE"  # default to RANGE if insufficient data

    above = ind["price_vs_ma50"][i] > 0
    slope = ind["ma50_slope"][i]
    adv   = ind["adx"][i]
    bull  = ind["di_plus"][i] > ind["di_minus"][i]

    if above and slope > REG_MA_SLOPE and adv > REG_ADX and bull:
        return "UP"
    if not above and slope < -REG_MA_SLOPE and adv > REG_ADX and not bull:
        return "DOWN"
    return "RANGE"

# ─────────────────────────────────────────────────────────────────────────────
# 4. SIGNAL DEFINITIONS
# ─────────────────────────────────────────────────────────────────────────────

def rev_window_return(ind, i, window):
    """N-day % return ending at bar i, using cfg['RevWindow'] (per-stock)."""
    close = ind["close"]
    if i < window:
        return np.nan
    prev = close[i - window]
    if prev <= 0 or np.isnan(prev) or np.isnan(close[i]):
        return np.nan
    return (close[i] - prev) / prev * 100


def check_rev(ind, i, cfg=None):
    """
    REV v3 — universal mean-reversion, no per-stock tuning. `cfg` is accepted
    for call-site compatibility but unused.
    Conditions:
      1. Price well below its own 10-day average (px_vs_ma10 < REV_PX_MA10)
      2. A deep 5-day return, z-scored against its own 252d history (z5)
      3. Off the 52-week low by at least REV_UPL — not a fresh breakdown
      4. ATR high enough to plausibly rebound (REV_ATR)
      5. 60-day trend not destroyed (ret60 >= REV_RET60)
    Whole rule was grid-searched as a unit with walk-forward, scored on total
    P/L per year. See the REV v3 constant block for the validation numbers.
    """
    keys = ["price_vs_ma10", "z5", "up_from_low252", "atr_pct", "ret60d"]
    if any(np.isnan(ind[k][i]) for k in keys):
        return False
    return (ind["price_vs_ma10"][i]   < REV_PX_MA10 and
            ind["z5"][i]              < REV_Z5 and
            ind["up_from_low252"][i]  >= REV_UPL and
            ind["atr_pct"][i]         >= REV_ATR and
            ind["ret60d"][i]          >= REV_RET60)


MOM_DAYPCT  = 3.0    # each of 2 consecutive days must be >= this (%)
MOM_NEAR250 = 90.0   # must be >= this % of the 250-day high
MOM_ATR     = 4.5    # ATR% floor
MOM_GAP     = 0.5    # day-2 opening gap vs prior close, minimum (%)
# NOTE: ATR and gap filters were removed 2026-09-08 and RESTORED 2026-12-12.
# Path/exit research (2026-12) found the 2-filter version hurt Combined MOM
# performance; the 4-filter version (streak + position + ATR>=4.5 +
# gap>=0.5) is the walk-forward validated one: n=517/4yr, +4.70% 30d-hold
# avg, 68.7% win, most consistent win-rate across years.
# NOTE: no cooloff — MOM fires on every bar the condition is true.

def check_mom(ind, i, cfg=None):
    """
    MOM — 2-day momentum streak (replaces the earlier MA50-cross INCEPTION
    definition entirely; kept the name, changed the rule). `cfg` accepted
    for call-site compatibility but unused.

    Two consecutive daily gains >= MOM_DAYPCT% each, kept only if the stock
    is near its 250-day high, volatile enough (ATR%) and gapping up on
    day 2. ATR and gap filters were removed 2026-09-08 and restored
    2026-12-12; the numbers below are for this 4-filter version.

    Research thread: a run of consecutive +X% days is monotonically
    predictive of the next 30 days -- 1 day: +4.35% avg / 54.1% win, 2 days:
    +5.51%/59.7%, 3 days: +7.49%/61.0%, 4+: +16.74%/65.4%, vs +3.05%/44.3%
    for a random bar. Effect strengthens under ATR-normalisation (not just a
    volatility proxy). Adding near-250d-high + ATR + gap filters on top of
    the 2-day streak:
      raw 2-day streak                              n=1380/4yr +5.55% 30d-hold  54.9% win
      + near250>=90, atr>=4.5, gap>=0.5 (4% trigger) n= 313/4yr +8.70% 30d-hold  60.4% win
      SAME filters, 3% trigger (CURRENT)             n= 517/4yr +4.70% 30d-hold  68.7% win,
                                                      most consistent win-rate across years
    EXIT (validated separately, on the 4-filter version -- order=1
    local-maximum target, decidable live): next local high >= entry+5%,
    confirmed when high[k] > both neighbours (order=1), sold at the CLOSE
    one bar after confirmation. 25% hard stop as backstop, 120-bar cap if
    neither hits first.
      Backtest (4-filter set, 3% trigger, order=1, exit+1 bar): n=632/4yr,
      89.4% target / 9.8% stop / 0.8% timeout, avg +4.04%, median +3.66%,
      win 76.4%, avg hold 12.1 bars.
    NOTE: this scanner only ALERTS entries, same as REV -- it does not
    manage the exit live. The exit rule above is what the backtest numbers
    assume; apply it manually or extend the scanner with an open-position
    tracker if you want it automated.
    """
    if i < 1:
        return False
    keys = ("ret1", "pct_of_250high", "atr_pct", "gap")
    if any(np.isnan(ind[k][i]) for k in keys) or np.isnan(ind["ret1"][i - 1]):
        return False
    return (ind["ret1"][i]            >= MOM_DAYPCT and
            ind["ret1"][i - 1]        >= MOM_DAYPCT and
            ind["pct_of_250high"][i]  >= MOM_NEAR250 and
            ind["atr_pct"][i]         >= MOM_ATR and
            ind["gap"][i]             >= MOM_GAP)


# ── SURGE thresholds (ported from Smallcap.py, re-tuned for this universe) ──
# Same rule shape as Smallcap's SURGE: a sharp k-day thrust, kept only when
# the stock trades near its true 52-week high (highs, not closes). Smallcap
# uses (4d, 15%, 85%); October research on THIS universe
# (exit_standard_results_2026-10.md) picked (5d, 20%, 85%) as the config that
# clears both the win-rate and return bars with no market-regime gate.
SURGE_DAYS    = 5      # lookback (trading days) for the move
SURGE_PCT     = 20.0   # minimum % move over that window
SURGE_NEAR52  = 85.0   # must be >= this % of its 52-week high
# NOTE: no cooloff — SURGE fires on every bar the condition is true.

def check_surge(ind, i, cfg=None):
    """SURGE -- a sharp multi-day thrust, but ONLY near the 52-week high.
    Runs on every stock regardless of the per-stock Signals config (like
    REBOUND). `cfg` accepted for call-site compatibility but unused.
    EXIT: 30-day hold, 25% hard stop (same as REV)."""
    for k in ("surge_ret", "pct_of_52whigh"):
        if np.isnan(ind[k][i]):
            return False
    return (ind["surge_ret"][i]      >= SURGE_PCT and
            ind["pct_of_52whigh"][i] >= SURGE_NEAR52)


def rebound_probability(ind, i):
    """Plain logistic-regression arithmetic -- no sklearn at runtime.
    Returns NaN if any input feature is unavailable (e.g. still in warmup)."""
    if any(np.isnan(ind[k][i]) for k in REBOUND_FEATS):
        return np.nan
    z = REBOUND_INTERCEPT
    for k in REBOUND_FEATS:
        x = (ind[k][i] - REBOUND_SCALER_MEAN[k]) / REBOUND_SCALER_SCALE[k]
        z += REBOUND_COEF[k] * x
    return 1.0 / (1.0 + np.exp(-z))


def check_rebound(ind, i):
    """REBOUND -- fitted logistic score on top of an observable >=5% fall
    from the 20-day high. GATED OFF BY DEFAULT on this universe -- see the
    REBOUND_ENABLED note in the constants block for the walk-forward
    evidence. Always returns (False, nan) while REBOUND_ENABLED is False,
    regardless of the underlying score, so flipping the flag is the only
    thing that changes behaviour."""
    if not REBOUND_ENABLED:
        return False, np.nan
    if ind["dd_20d"][i] > REBOUND_TRIGGER_DD20:
        return False, np.nan
    p = rebound_probability(ind, i)
    if np.isnan(p):
        return False, np.nan
    return (p >= REBOUND_THRESHOLD), p


SIGNAL_DESCRIPTIONS = {
    "REV": (
        "REVERSAL ENTRY (v3 — universal, no per-stock tuning)\n"
        "  Price well below its own 10-day average with a negative 5-day\n"
        "  z-score, in a name volatile enough to rebound whose 60-day trend\n"
        "  is intact. One rule for every stock — per-stock thresholds were\n"
        "  tested repeatedly in this project and never survived out-of-sample.\n"
        "  Conditions: px vs MA10 < {REV_PX_MA10}%  |  5d z < {REV_Z5}  |  "
        "ATR >= {REV_ATR}%  |  60d ret >= {REV_RET60}%\n"
        "  Walk-forward: +2.67pp edge, 4/6 windows. Last 12 months on this\n"
        "  universe: 74 trades, +9.36% avg, +6.46% median, 64.9% win,\n"
        "  Rs+69,289 @ Rs10k/fire (ROI +38.5% on peak capital).\n"
        "  Strategy: Hold 30 days, 25% hard stop."
    ),
    "MOM": (
        "MOMENTUM ENTRY (2-day streak — redefined)\n"
        "  Two consecutive days each up >= {MOM_DAYPCT}%, only kept near the\n"
        "  250-day high, in a volatile name, with a day-2 gap up.\n"
        "  Conditions: 2 consecutive days >= {MOM_DAYPCT}%  |  >= {MOM_NEAR250}% of 250d high  |  "
        "ATR >= {MOM_ATR}%  |  day-2 gap >= {MOM_GAP}%\n"
        "  Backtest (4-filter set): n=632/4yr, 89.4% target / 9.8% stop /\n"
        "  0.8% timeout, avg +4.04%, median +3.66%, win 76.4%, avg hold\n"
        "  12.1 bars.\n"
        "  EXIT: live_rules.py (same as the dry-run dashboard); each alert\n"
        "  lists its stop, arm/lock, trail, add-on and re-entry levels."
    ),
    "SURGE": (
        "SURGE ENTRY (sharp thrust near the 52-week high)\n"
        "  A {SURGE_DAYS}-day move of >= {SURGE_PCT}% while trading at >= {SURGE_NEAR52}%\n"
        "  of the 52-week high. Same rule as Smallcap.py's SURGE, with\n"
        "  thresholds re-tuned for this universe (October 2026 research).\n"
        "  Runs on every stock regardless of its Signals config.\n"
        "  EXIT: live_rules.py (same as the dry-run dashboard); each alert\n"
        "  lists its stop, arm/lock, trail, add-on and re-entry levels."
    ),
    "REBOUND": (
        "REBOUND (fitted logistic score) -- GATED OFF BY DEFAULT\n"
        "  Triggers on an observable >=5% fall from the 20-day high; scores\n"
        "  P(closes >=10% above next open within 10 bars) via a 25-feature\n"
        "  logistic regression, hardcoded as arithmetic (no model file).\n"
        "  On THIS universe the corrected walk-forward showed negative median\n"
        "  P/L in 4/5 windows -- see REBOUND_ENABLED in the constants block.\n"
        "  Validated and live on Smallcap.py's universe; not here yet."
    ),

}

# ─────────────────────────────────────────────────────────────────────────────
# 5. PLOT — 2 subplots: price + BB + MA50, RSI + volume
# ─────────────────────────────────────────────────────────────────────────────

def build_plot(ind, company_name, ticker, date_label, regime, lookback=120,
               rev_fires=None, mom_fires=None, rebound_fires=None,
               surge_fires=None):
    """rev_fires / mom_fires / rebound_fires / surge_fires: optional lists of bar indices
    (absolute, into ind arrays) where each signal fired historically — marked
    on the chart so the email shows past triggers within the visible window,
    not just today's."""
    n     = len(ind["close"])
    start = max(0, n - lookback)
    x     = np.arange(start, n)

    opn    = ind["open"][start:n]
    high   = ind["high"][start:n]
    low    = ind["low"][start:n]
    close  = ind["close"][start:n]
    bb_up  = ind["bb_up"][start:n]
    bb_low = ind["bb_low"][start:n]
    bb_mid = ind["bb_mid"][start:n]
    ma50   = ind["ma50"][start:n]
    rsi    = ind["rsi14"][start:n]
    vol    = ind["vol"][start:n]
    vol_ma = ind["vol_ma20"][start:n]

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(13, 8),
        gridspec_kw={"height_ratios": [2, 1]},
        sharex=True,
    )
    regime_colour = {"UP": "#26a69a", "DOWN": "#ef5350", "RANGE": "#78909c"}
    fig.suptitle(
        f"{company_name} ({ticker})  —  {date_label}  |  Regime: {regime}",
        fontsize=11, fontweight="bold",
        color=regime_colour.get(regime, "black"),
    )

    # ── Candlesticks ─────────────────────────────────────────────────────
    up_col, dn_col = "#26a69a", "#ef5350"
    for xi, o, h, l, c in zip(x, opn, high, low, close):
        col = up_col if c >= o else dn_col
        ax1.vlines(xi, l, h, color=col, lw=0.7, zorder=2)               # wick
        body_lo, body_hi = min(o, c), max(o, c)
        if body_hi - body_lo < 1e-9:                                     # doji
            ax1.hlines(o, xi - 0.3, xi + 0.3, color=col, lw=1.0, zorder=3)
        else:
            ax1.add_patch(plt.Rectangle(
                (xi - 0.3, body_lo), 0.6, body_hi - body_lo,
                facecolor=col, edgecolor=col, lw=0.5, zorder=3))

    # ── BB + MA50 overlays ───────────────────────────────────────────────
    ax1.plot(x, bb_up,  color="#27ae60",  lw=0.9, ls="--", label="BB Upper")
    ax1.plot(x, bb_low, color="#e74c3c",  lw=0.9, ls="--", label="BB Lower")
    ax1.plot(x, bb_mid, color="steelblue",lw=0.7, ls=":",  alpha=0.7, label="BB Mid")
    ax1.plot(x, ma50,   color="#f39c12",  lw=1.1, ls="-",  label="MA50")
    ax1.fill_between(x, bb_low, bb_up, alpha=0.05, color="steelblue")

    # ── Past signal triggers in the visible window ───────────────────────
    price_span = np.nanmax(high) - np.nanmin(low)
    marker_off  = price_span * 0.03
    if rev_fires:
        rf = [i for i in rev_fires if start <= i < n]
        if rf:
            ax1.scatter(rf, [ind["low"][i] - marker_off for i in rf],
                        marker="^", s=80, color="#2ecc71", edgecolor="black",
                        lw=0.7, zorder=5, label="REV trigger")
    if mom_fires:
        mf = [i for i in mom_fires if start <= i < n]
        if mf:
            ax1.scatter(mf, [ind["low"][i] - marker_off for i in mf],
                        marker="^", s=80, color="#3498db", edgecolor="black",
                        lw=0.7, zorder=5, label="MOM trigger")
    if surge_fires:
        sf = [i for i in surge_fires if start <= i < n]
        if sf:
            ax1.scatter(sf, [ind["high"][i] + marker_off for i in sf],
                        marker="v", s=80, color="#e67e22", edgecolor="black",
                        lw=0.7, zorder=5, label="SURGE trigger")
    if rebound_fires:
        bf = [i for i in rebound_fires if start <= i < n]
        if bf:
            ax1.scatter(bf, [ind["high"][i] + marker_off for i in bf],
                        marker="v", s=80, color="#9b59b6", edgecolor="black",
                        lw=0.7, zorder=5, label="REBOUND trigger")

    ax1.set_ylabel("Price")
    ax1.legend(loc="upper left", fontsize=7, ncol=6, framealpha=0.7)
    ax1.grid(alpha=0.25)

    # ── RSI + Volume ─────────────────────────────────────────────────────
    ax2.plot(x, rsi, color="darkorange", lw=1.2, label="RSI(14)")
    ax2.axhline(70, color="#e74c3c", ls="--", lw=0.8)
    ax2.axhline(30, color="#27ae60", ls="--", lw=0.8)
    ax2.axhline(50, color="gray",    ls=":",  lw=0.6, alpha=0.5)
    ax2.fill_between(x, rsi, 30, where=(rsi < 30), alpha=0.15, color="#27ae60")
    ax2.fill_between(x, rsi, 70, where=(rsi > 70), alpha=0.15, color="#e74c3c")
    ax2.set_ylim(0, 100)
    ax2.set_ylabel("RSI")

    # Volume bars on twin axis
    ax3 = ax2.twinx()
    bar_colors = [up_col if c >= o else dn_col for c, o in zip(close, opn)]
    ax3.bar(x, vol, color=bar_colors, alpha=0.3, width=0.8)
    ax3.plot(x, vol_ma, color="#78909c", lw=0.8, ls="--", alpha=0.7)
    ax3.set_ylabel("Volume", fontsize=8)
    ax3.tick_params(labelsize=7)

    ax2.set_xlabel("Bar index")
    ax2.legend(loc="upper left", fontsize=7)
    ax2.grid(alpha=0.25)

    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()

# ─────────────────────────────────────────────────────────────────────────────
# 6. EMAIL LOG — dedup same-day alerts
# ─────────────────────────────────────────────────────────────────────────────

def load_log():
    if not os.path.exists(LOG_PATH):
        return {}
    with open(LOG_PATH, "r") as f:
        content = f.read().strip()
    if not content:
        return {}
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return {}

def save_log(log):
    with open(LOG_PATH, "w") as f:
        json.dump(log, f, indent=2)


# ─────────────────────────────────────────────────────────────────────────────
# 7. DAY-1 FOLLOW-UP
# ─────────────────────────────────────────────────────────────────────────────
# When REV, MOM, SURGE or REBOUND fires on a stock, an entry is recorded here. On the very
# next run (one bar later, so weekends/holidays are skipped automatically —
# this is bar-index math against that stock's own series, not a calendar
# date), a STANDALONE email goes out showing price change since the fire
# and whether the original condition still holds. If a run is ever missed
# and the exact next-bar check is skipped, the pending entry is dropped
# silently — there is no "send late on day 2" fallback.
PENDING_LOG_PATH = "pending_followups.json"


def load_pending_log():
    if not os.path.exists(PENDING_LOG_PATH):
        return []
    with open(PENDING_LOG_PATH, "r") as f:
        content = f.read().strip()
    if not content:
        return []
    try:
        raw = json.loads(content)
    except json.JSONDecodeError:
        return []
    # One-time cleanup: collapse any (stock, signal, fire_bar) duplicates
    # that may already be sitting in the committed file (e.g. from a
    # workflow that ran twice on the same day before the append-guard
    # below existed). Keeps the first occurrence of each key.
    seen, deduped = set(), []
    for e in raw:
        key = (e.get("stock"), e.get("signal"), e.get("fire_bar"))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(e)
    return deduped


def save_pending_log(pending):
    with open(PENDING_LOG_PATH, "w") as f:
        json.dump(pending, f, indent=2)


def process_followups(pending, resolved, stock_name, cfg, ind, i, meta, regime):
    """Runs once per stock per day, BEFORE today's own signal check. For any
    pending entry on this stock that is exactly one bar old, builds a
    day-1 update (price change + condition re-check + chart) and appends it
    to `resolved` — the caller batches everything into ONE email at the end
    of main(), rather than one email per stock. Entries older than one bar
    are dropped silently (a missed run is not retried, no late send).
    Returns the pending list with this stock's resolved/stale entries
    removed; `resolved` is mutated in place."""
    keep = []
    for e in pending:
        if e["stock"] != stock_name:
            keep.append(e)
            continue
        age = i - e["fire_bar"]
        if age == 1:
            entry_close = e["entry_close"]
            now_close = float(ind["close"][i])
            pct = (now_close / entry_close - 1) * 100 if entry_close else float("nan")
            sig = e["signal"]
            if sig == "REV":
                still_holds = check_rev(ind, i, cfg)
                fire_kwargs = dict(rev_fires=[e["fire_bar"]])
            elif sig == "MOM":
                still_holds = check_mom(ind, i, cfg)
                fire_kwargs = dict(mom_fires=[e["fire_bar"]])
            elif sig == "SURGE":
                still_holds = check_surge(ind, i, cfg)
                fire_kwargs = dict(surge_fires=[e["fire_bar"]])
            else:  # REBOUND
                still_holds = check_rebound(ind, i)[0]
                fire_kwargs = dict(rebound_fires=[e["fire_bar"]])
            png = build_plot(ind, meta["company"], meta["ticker"], meta["date"],
                             regime, lookback=120, **fire_kwargs)
            body = (
                f"{stock_name} ({meta['ticker']})\n"
                f"Signal        : {sig}\n"
                f"Fired on      : {e['fire_date']}  (close {entry_close:.2f})\n"
                f"Now ({meta['date']}): close {now_close:.2f}\n"
                f"Change        : {pct:+.2f}%\n"
                f"Condition still holds today: {'YES' if still_holds else 'no'}\n"
            )
            resolved.append(dict(stock=stock_name, signal=sig, body=body,
                                 image_name=f"{stock_name}_{sig}_day1.png", png=png))
        elif age > 1:
            pass  # stale — dropped silently, per design
        else:
            keep.append(e)  # not due yet
    return keep


def save_log(log):
    with open(LOG_PATH, "w") as f:
        json.dump(log, f, indent=2)

def send_email(subject, body, attachments):
    """attachments: list of (filename, png_bytes)"""
    msg = MIMEMultipart()
    msg["Subject"] = subject
    msg["From"]    = EMAIL_SENDER
    msg["To"]      = EMAIL_RECEIVER
    msg.attach(MIMEText(body, "plain"))
    for fname, png_bytes in attachments:
        img = MIMEImage(png_bytes, name=fname)
        msg.attach(img)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as srv:
            srv.login(EMAIL_SENDER, EMAIL_PASSWORD)
            srv.send_message(msg)
        print(f"  Email sent: {subject}")
        return True
    except Exception as e:
        print(f"  Email failed: {e}")
        return False



# ─────────────────────────────────────────────────────────────────────────────
# 8. MAIN LOOP
# ─────────────────────────────────────────────────────────────────────────────

def main():
    log          = load_log()
    pending      = load_pending_log()
    resolved_followups = []
    today_label  = None

    report_sections  = []
    plot_attachments = []

    # ── Market/sector context for grading ─────────────────────────────────
    # Built from the Smallcap folder: that is the backdrop the grade was
    # fitted against, for both universes. Combined has no sector index of
    # its own, so its sector factor falls back to the market.
    # Fetched BEFORE the per-stock loop so every stock is graded against the
    # same, fully-updated market state.
    try:
        MKT_CTX = grading.build_market_context()
        print(f"market context: {'built' if MKT_CTX else 'UNAVAILABLE — grading disabled today'}")
    except Exception as e:
        MKT_CTX = None
        print(f"market context failed ({e}) — grading disabled today")

    graded_dropped = []

    for stock_name, cfg in STOCKS.items():
        print(f"\n── {stock_name} ──────────────────────────────────────")

        try:
            df, meta = fetch_and_update_csv(cfg["ticker"], cfg["csv_path"])
        except Exception as e:
            print(f"  Fetch failed: {e}")
            continue

        if df is None:
            print("  No data (market closed?)")
            continue

        MIN_ROWS_REQUIRED = 60  # MA50 needs 50, ADX needs 14+, plus a small buffer
        valid_rows = df.dropna(subset=["Open", "High", "Low", "Close"])
        if len(valid_rows) < MIN_ROWS_REQUIRED:
            print(f"  Skipping — only {len(valid_rows)} valid rows, need >= {MIN_ROWS_REQUIRED} "
                  f"for MA50/ADX (new/short-history stock? backfill more history first)")
            continue

        today_label = meta["date"]
        try:
            ind = compute_indicators(df)
        except Exception as e:
            print(f"  compute_indicators failed: {e} — skipping this stock, continuing with the rest")
            continue
        i   = len(ind["close"]) - 1  # today's bar

        # ── Regime (informational only — neither REV nor MOM gate on it) ──
        regime = get_regime(ind, i)

        # ── Same signals and gates as the dry-run book (live_rules.py):
        # only ENTRY_SIGNALS are alerted, and only on a stock with enough
        # history and no recent unadjusted-split artifact ───────────────────
        live_ok, live_why = LR.live_eligible(ind["high"], ind["low"], ind["close"], i)
        if not live_ok:
            print(f"  Not alerted: {live_why}")

        # ── Day-1 follow-up: resolve anything that fired yesterday for this
        # stock BEFORE checking today's own signals ────────────────────────
        pending = process_followups(pending, resolved_followups, stock_name, cfg, ind, i, meta, regime)

        signals_to_run = cfg["Signals"]  # "REV", "MOM", or "BOTH"

        # ── REV ──────────────────────────────────────────────────────────
        rev_fired = False
        rev_w_ret = None
        rev_grade = rev_score = None
        if signals_to_run in ("REV", "BOTH"):
            rev_w_ret = rev_window_return(ind, i, cfg["RevWindow"])
        if signals_to_run in ("REV", "BOTH") and live_ok and "REV" in LR.ENTRY_SIGNALS:
            rev_fired = check_rev(ind, i, cfg)
            # ── A/B/C grading; C fires are suppressed when GRADE_DROP_C is
            # set. Walk-forward on this universe: top third beat bottom third
            # in 2 of 3 years (+5.66pp), on only ~420 trades — weaker evidence
            # than Smallcap REV, so treat with more caution.
            if rev_fired:
                # one of the grading factors is how this stock's PAST REV
                # fires performed versus its own drift, so the full fire
                # history for this stock is needed
                rev_hist_mask = np.array([check_rev(ind, k, cfg)
                                          for k in range(len(ind["close"]))])
                rev_grade, rev_score, _ = grading.grade(
                    "Combined", "REV", ind, i,
                    pd.to_datetime(meta["date"], format="%d-%m-%Y"), MKT_CTX,
                    rev_hist_mask)
                if rev_grade is not None and not grading.should_alert(rev_grade):
                    graded_dropped.append(f"{stock_name} REV({rev_grade})")
                    rev_fired = False

        # ── MOM — no cooloff; fires on every bar the condition is true ─────
        mom_fired = False
        if signals_to_run in ("MOM", "BOTH") and live_ok and "MOM" in LR.ENTRY_SIGNALS:
            mom_fired = check_mom(ind, i, cfg)

        # ── SURGE — runs on every stock regardless of the Signals config;
        # no cooloff, fires on every bar the condition is true ─────────────
        surge_fired = live_ok and "SURGE" in LR.ENTRY_SIGNALS and check_surge(ind, i, cfg)

        # ── REBOUND — runs on every stock regardless of the Signals config
        # (it is independent of REV/MOM). Returns (False, nan) unconditionally
        # while REBOUND_ENABLED is False, so this is inert until that flag
        # is flipped. No cooloff — fires on every bar the score clears the
        # threshold. ─────────────────────────────────────────────────────
        rebound_fired, rebound_p = check_rebound(ind, i)
        rebound_fired = rebound_fired and live_ok and "REBOUND" in LR.ENTRY_SIGNALS
        rebound_grade = rebound_score = None
        if rebound_fired:
            rb_hist_mask = np.array([check_rebound(ind, k)[0]
                                     for k in range(len(ind["close"]))])
            rebound_grade, rebound_score, _ = grading.grade(
                "Combined", "REBOUND", ind, i,
                pd.to_datetime(meta["date"], format="%d-%m-%Y"), MKT_CTX,
                rb_hist_mask)
            if rebound_grade is not None and not grading.should_alert(rebound_grade):
                graded_dropped.append(f"{stock_name} REBOUND({rebound_grade})")
                rebound_fired = False

        # ── Print daily status ────────────────────────────────────────────
        print(f"  Regime    : {regime}   (informational — REV/MOM do not gate on this)")
        print(f"  Close     : {ind['close'][i]:.2f}")
        if signals_to_run in ("REV", "BOTH"):
            print(f"  {cfg['RevWindow']}d ret (REV): {rev_w_ret:.1f}%")
        if signals_to_run in ("MOM", "BOTH"):
            print(f"  MOM: day-1 {ind['ret1'][i-1]:+.2f}%  day-2 {ind['ret1'][i]:+.2f}%  |  "
                  f"% of 250d high: {ind['pct_of_250high'][i]:.1f}%  |  "
                  f"ATR: {ind['atr_pct'][i]:.2f}%  |  gap: {ind['gap'][i]:+.2f}%")
        print(f"  SURGE: {SURGE_DAYS}d {ind['surge_ret'][i]:+.2f}%  |  "
              f"% of 52w high: {ind['pct_of_52whigh'][i]:.1f}%")
        print(f"  Vol ratio : {ind['vol_ratio'][i]:.2f}x  |  ADX: {ind['adx'][i]:.1f}  |  DI+: {ind['di_plus'][i]:.1f}  DI-: {ind['di_minus'][i]:.1f}")
        print(f"  REV fired : {'YES' if rev_fired else 'no'}  |  MOM fired: {'YES' if mom_fired else 'no'}  |  "
              f"SURGE fired: {'YES' if surge_fired else 'no'}  |  "
              f"REBOUND: {'YES' if rebound_fired else ('off' if not REBOUND_ENABLED else 'no')}"
              + (f" (p={rebound_p:.2f})" if not np.isnan(rebound_p) else ""))

        # ── Register today's fires for tomorrow's day-1 follow-up ──────────
        # Guarded against duplicate appends: if the workflow is ever run
        # twice on the same trading day, this stops a second identical
        # entry for the same (stock, signal, fire_bar) piling up and
        # showing as a repeated section in tomorrow's follow-up email.
        def _already_pending(sig):
            return any(e["stock"] == stock_name and e["signal"] == sig and e["fire_bar"] == i
                      for e in pending)
        if rev_fired and not _already_pending("REV"):
            pending.append(dict(stock=stock_name, signal="REV", fire_bar=i,
                                fire_date=today_label, entry_close=float(ind["close"][i])))
        if mom_fired and not _already_pending("MOM"):
            pending.append(dict(stock=stock_name, signal="MOM", fire_bar=i,
                                fire_date=today_label, entry_close=float(ind["close"][i])))
        if surge_fired and not _already_pending("SURGE"):
            pending.append(dict(stock=stock_name, signal="SURGE", fire_bar=i,
                                fire_date=today_label, entry_close=float(ind["close"][i])))
        if rebound_fired and not _already_pending("REBOUND"):
            pending.append(dict(stock=stock_name, signal="REBOUND", fire_bar=i,
                                fire_date=today_label, entry_close=float(ind["close"][i])))

        if not rev_fired and not mom_fired and not surge_fired and not rebound_fired:
            continue

        # ── Build email section ───────────────────────────────────────────
        kinds = [k for k, on in (("REV", rev_fired), ("MOM", mom_fired),
                                 ("SURGE", surge_fired),
                                 ("REBOUND", rebound_fired)) if on]
        # ── Alert body: deliberately four fields only. Everything else was
        # noise to read every morning; the diagnostics live in the chart.
        strength = "-"
        if rev_fired and rev_grade:
            strength = rev_grade
        elif rebound_fired and rebound_grade:
            strength = rebound_grade
        ret5_pct = ((ind["close"][i] / ind["close"][i - 5] - 1) * 100
                    if i >= 5 and ind["close"][i - 5] > 0 else float("nan"))
        lines = [
            f"\n{stock_name} ({meta['ticker']})",
            f"  Signal    : {', '.join(kinds)}",
            f"  Strength  : {strength}",
            f"  1d change : {ind['ret1'][i]:+.2f}%",
            f"  5d change : {ret5_pct:+.2f}%",
        ]
        # concrete exit levels for this buy, from the shared live rules
        lines += LR.exit_plan_lines(float(ind["close"][i]),
                                    LR.atr_pct(ind["high"], ind["low"], ind["close"])[i])
        for sig_name in kinds:
            log_key = f"{stock_name}_{sig_name}"
            log[log_key] = today_label

        report_sections.append("\n".join(lines))

        # ── Build chart (with past triggers marked in the window) ─────────
        signals_cfg = cfg["Signals"]
        hist_rev, hist_mom = [], []
        if signals_cfg in ("REV", "BOTH") and "REV" in LR.ENTRY_SIGNALS:
            hist_rev = [k for k in range(len(ind["close"])) if check_rev(ind, k, cfg)]
        if signals_cfg in ("MOM", "BOTH"):
            hist_mom = [k for k in range(len(ind["close"])) if check_mom(ind, k, cfg)]
        hist_surge = [k for k in range(len(ind["close"])) if check_surge(ind, k, cfg)]
        hist_rebound = ([k for k in range(len(ind["close"])) if check_rebound(ind, k)[0]]
                        if REBOUND_ENABLED else [])
        png = build_plot(ind, meta["company"], meta["ticker"], meta["date"], regime,
                          rev_fires=hist_rev, mom_fires=hist_mom,
                          rebound_fires=hist_rebound, surge_fires=hist_surge)
        plot_attachments.append((f"{stock_name}_{today_label}.png", png))

    # ── Save state ────────────────────────────────────────────────────────
    save_log(log)
    save_pending_log(pending)

    # ── Send the batched day-1 follow-up email (independent of whether any
    # new signals fired today) ──────────────────────────────────────────
    if resolved_followups:
        fu_body = (
            f"DAY-1 FOLLOW-UP  —  {today_label}\n"
            f"{len(resolved_followups)} item(s)\n"
            + "\n".join(f"\n{'='*60}\n{r['body']}" for r in resolved_followups)
        )
        fu_attachments = [(r["image_name"], r["png"]) for r in resolved_followups]
        send_email(f"[Day-1 Follow-up] {len(resolved_followups)} item(s) — {today_label}",
                   fu_body, fu_attachments)

    if not report_sections:
        print("\nNo signals today — no daily scan email sent.")
        return

    # ── Send email ────────────────────────────────────────────────────────
    n_stocks = len(report_sections)
    subject  = f"[Signal Scanner] {n_stocks} stock(s) — {today_label}"
    body = (
        f"DAILY SIGNAL SCAN  —  {today_label}\n"
        f"Grading  : REV {'ON' if grading.GRADE_REV else 'off'}, "
        f"REBOUND {'ON' if grading.GRADE_REBOUND else 'off'}, "
        f"drop-C {'ON' if grading.GRADE_DROP_C else 'off'}"
        + (f"  |  suppressed {len(graded_dropped)} C-grade fire(s): {', '.join(graded_dropped)}"
           if graded_dropped else "  |  none suppressed") + "\n"
        f"Rules: {LR.rules_summary()}\n"
        f"Stocks scanned: {len(STOCKS)}\n"
        + (f"REBOUND: gated OFF on this universe (see constants block) -- "
           f"validated and live on Smallcap.py instead\n" if not REBOUND_ENABLED
           else f"REBOUND: ENABLED\n")
        + "\n".join(report_sections)
    )
    send_email(subject, body, plot_attachments)


if __name__ == "__main__":
    main()
