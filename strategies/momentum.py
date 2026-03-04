"""
strategies/momentum.py — Stage 2: Momentum / Trend-Following Strategy

Formulas:
  MA_n      = (1/n) Σ P_i
  Signal    = Buy  if MA50 > MA200, Sell if MA50 < MA200
  Momentum  = P_t / P_{t-n} − 1
"""

import pandas as pd
import numpy as np

import config


def compute_mas(prices: pd.Series) -> pd.DataFrame:
    """Compute fast and slow moving averages."""
    fast = prices.rolling(config.MOMENTUM_FAST_MA).mean()
    slow = prices.rolling(config.MOMENTUM_SLOW_MA).mean()
    return pd.DataFrame({"fast_ma": fast, "slow_ma": slow, "price": prices})


def compute_momentum(prices: pd.Series, n: int = None) -> pd.Series:
    """Momentum = P_t / P_{t-n} − 1"""
    n = n or config.MOMENTUM_LOOKBACK
    return prices / prices.shift(n) - 1


def generate_signals(close: pd.DataFrame) -> pd.DataFrame:
    """
    For each momentum pair compute MA crossover signal.
    Returns wide DataFrame: columns = (ticker, signal/momentum/fast_ma/slow_ma).
    """
    frames = {}
    for ticker in config.MOMENTUM_PAIRS:
        if ticker not in close.columns:
            continue
        prices = close[ticker].dropna()
        mas    = compute_mas(prices)
        mom    = compute_momentum(prices)

        signal = pd.Series(0, index=prices.index)
        signal[mas["fast_ma"] > mas["slow_ma"]] =  1   # Bullish
        signal[mas["fast_ma"] < mas["slow_ma"]] = -1   # Bearish

        frames[ticker] = pd.DataFrame({
            "signal":   signal,
            "momentum": mom,
            "fast_ma":  mas["fast_ma"],
            "slow_ma":  mas["slow_ma"],
        })

    return frames   # dict of ticker → DataFrame


def latest_signal(close: pd.DataFrame) -> dict:
    """Dashboard snapshot — aggregate momentum signal across all pairs."""
    frames = generate_signals(close)
    if not frames:
        return {"signal": 0, "label": "NO DATA", "pairs": []}

    pair_signals = []
    total_signal = 0
    for ticker, df in frames.items():
        last = df.dropna().iloc[-1] if not df.dropna().empty else None
        if last is None:
            continue
        sig = int(last["signal"])
        total_signal += sig
        pair_signals.append({
            "ticker":   ticker,
            "signal":   sig,
            "momentum": round(float(last["momentum"]) * 100, 2),
            "fast_ma":  round(float(last["fast_ma"]), 5),
            "slow_ma":  round(float(last["slow_ma"]), 5),
            "label":    {1: "BUY", -1: "SELL", 0: "NEUTRAL"}.get(sig, "NEUTRAL"),
        })

    agg_signal = 1 if total_signal > 0 else (-1 if total_signal < 0 else 0)
    agg_label  = {1: "NET LONG", -1: "NET SHORT", 0: "NEUTRAL"}[agg_signal]

    return {
        "signal":  agg_signal,
        "label":   agg_label,
        "pairs":   pair_signals,
        "total_signal": total_signal,
    }
