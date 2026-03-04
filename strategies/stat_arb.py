"""
strategies/stat_arb.py — Stage 2: Statistical Arbitrage (Pairs Trading)

Formulas:
  Spread_t  = P_EURUSD,t − β × P_GBPUSD,t
  Z         = (Spread_t − μ) / σ

Signal rules:
  Z > +entry_z  → Short spread  (short EURUSD, long GBPUSD)
  Z < −entry_z  → Long  spread  (long  EURUSD, short GBPUSD)
  |Z| < exit_z  → Exit position
"""

import numpy as np
import pandas as pd

import config


def compute_hedge_ratio(price_a: pd.Series, price_b: pd.Series) -> float:
    """OLS regression using numpy to find β: price_a ≈ α + β × price_b."""
    beta, _alpha = np.polyfit(price_b.values, price_a.values, 1)
    return float(beta)


def compute_spread(price_a: pd.Series, price_b: pd.Series, beta: float) -> pd.Series:
    """Spread_t = P_A,t − β × P_B,t"""
    return price_a - beta * price_b


def compute_zscore(spread: pd.Series, window: int) -> pd.Series:
    """Z = (Spread_t − μ) / σ  using a rolling window."""
    mu    = spread.rolling(window).mean()
    sigma = spread.rolling(window).std()
    return (spread - mu) / sigma


def generate_signals(close: pd.DataFrame) -> pd.DataFrame:
    """
    Returns a DataFrame with columns:
      beta, spread, zscore, signal
    signal: +1 = Long spread, −1 = Short spread, 0 = Flat
    """
    pair_a = config.STAT_ARB_PAIR_A
    pair_b = config.STAT_ARB_PAIR_B

    if pair_a not in close.columns or pair_b not in close.columns:
        return pd.DataFrame()

    price_a = close[pair_a].dropna()
    price_b = close[pair_b].dropna()

    # Align on common index
    combined = pd.concat([price_a, price_b], axis=1).dropna()
    price_a  = combined.iloc[:, 0]
    price_b  = combined.iloc[:, 1]

    beta   = compute_hedge_ratio(price_a, price_b)
    spread = compute_spread(price_a, price_b, beta)
    z      = compute_zscore(spread, config.STAT_ARB_WINDOW)

    signal = pd.Series(0, index=z.index, name="signal")
    signal[z >  config.STAT_ARB_Z_ENTRY] = -1   # Short spread
    signal[z < -config.STAT_ARB_Z_ENTRY] =  1   # Long  spread

    result = pd.DataFrame({
        "beta":   beta,
        "spread": spread,
        "zscore": z,
        "signal": signal,
    })
    return result


def latest_signal(close: pd.DataFrame) -> dict:
    """Return the latest signal snapshot for the dashboard."""
    df = generate_signals(close)
    if df.empty or df["zscore"].isna().all():
        return {"signal": 0, "zscore": 0.0, "spread": 0.0, "beta": 0.0,
                "label": "NO DATA", "pair_a": config.STAT_ARB_PAIR_A,
                "pair_b": config.STAT_ARB_PAIR_B}

    last = df.dropna().iloc[-1]
    sig  = int(last["signal"])
    label = {1: "LONG SPREAD", -1: "SHORT SPREAD", 0: "NEUTRAL"}[sig]
    return {
        "signal":  sig,
        "zscore":  round(float(last["zscore"]),  4),
        "spread":  round(float(last["spread"]),  6),
        "beta":    round(float(last["beta"]),    4),
        "label":   label,
        "pair_a":  config.STAT_ARB_PAIR_A,
        "pair_b":  config.STAT_ARB_PAIR_B,
    }
