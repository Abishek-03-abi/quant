"""
backtester.py — Stage 3: Backtesting Engine

Runs all 3 strategies on historical close data and computes:
  - Equity curve (cumulative returns)
  - Sharpe ratio:  (Rp − Rf) / σp
  - Max drawdown
  - Win rate
  - Profit factor
  - Total return
"""

import numpy as np
import pandas as pd

import config
from strategies import stat_arb, carry, momentum


RISK_FREE_RATE = 0.05          # Annual risk-free rate (5 %)


def sharpe_ratio(returns: pd.Series, rf: float = RISK_FREE_RATE) -> float:
    """Sharpe = (Rp − Rf) / σp   (annualised, daily returns assumed)."""
    excess = returns - rf / 252.0
    if returns.std() == 0:
        return 0.0
    return float((excess.mean() / returns.std()) * np.sqrt(252))


def max_drawdown(equity: pd.Series) -> float:
    """Max peak-to-trough drawdown as a fraction."""
    rolling_max = equity.cummax()
    drawdown    = (equity - rolling_max) / rolling_max
    return float(drawdown.min())


def win_rate(returns: pd.Series) -> float:
    wins = (returns > 0).sum()
    total = returns.count()
    return float(wins / total) if total > 0 else 0.0


def profit_factor(returns: pd.Series) -> float:
    gains  = returns[returns > 0].sum()
    losses = returns[returns < 0].abs().sum()
    return float(gains / losses) if losses > 0 else float("inf")


def backtest_stat_arb(close: pd.DataFrame) -> dict:
    df = stat_arb.generate_signals(close)
    if df.empty:
        return {}

    pair_a = config.STAT_ARB_PAIR_A
    pair_b = config.STAT_ARB_PAIR_B
    if pair_a not in close.columns or pair_b not in close.columns:
        return {}

    # Strategy returns: signal × next-day return of pair_a
    price_a  = close[pair_a].dropna()
    df       = df.reindex(price_a.index).dropna()
    price_a  = price_a.reindex(df.index)
    ret      = price_a.pct_change().shift(-1)   # next-day return
    strat_ret = df["signal"] * ret
    strat_ret = strat_ret.dropna()

    equity = (1 + strat_ret).cumprod() * config.INITIAL_CAPITAL
    return {
        "name":          "Statistical Arbitrage",
        "returns":       strat_ret,
        "equity":        equity,
        "sharpe":        round(sharpe_ratio(strat_ret), 2),
        "max_drawdown":  round(max_drawdown(equity) * 100, 2),
        "win_rate":      round(win_rate(strat_ret) * 100, 2),
        "profit_factor": round(profit_factor(strat_ret), 2),
        "total_return":  round((equity.iloc[-1] / config.INITIAL_CAPITAL - 1) * 100, 2),
    }


def backtest_carry(close: pd.DataFrame) -> dict:
    signal_df = carry.generate_signals(close)
    if signal_df.empty:
        return {}

    # Equal-weight the individual pair returns
    ret_cols = []
    for base, quote, ticker in config.CARRY_PAIRS:
        if ticker in close.columns and ticker in signal_df.columns:
            price_ret  = close[ticker].pct_change().shift(-1)
            strat_ret  = signal_df[ticker] * price_ret
            ret_cols.append(strat_ret.rename(ticker))

    if not ret_cols:
        return {}

    combined  = pd.concat(ret_cols, axis=1).dropna(how="all")
    strat_ret = combined.mean(axis=1).dropna()
    equity    = (1 + strat_ret).cumprod() * config.INITIAL_CAPITAL

    return {
        "name":          "Carry Trade",
        "returns":       strat_ret,
        "equity":        equity,
        "sharpe":        round(sharpe_ratio(strat_ret), 2),
        "max_drawdown":  round(max_drawdown(equity) * 100, 2),
        "win_rate":      round(win_rate(strat_ret) * 100, 2),
        "profit_factor": round(profit_factor(strat_ret), 2),
        "total_return":  round((equity.iloc[-1] / config.INITIAL_CAPITAL - 1) * 100, 2),
    }


def backtest_momentum(close: pd.DataFrame) -> dict:
    frames = momentum.generate_signals(close)
    if not frames:
        return {}

    ret_cols = []
    for ticker, df_m in frames.items():
        if ticker not in close.columns:
            continue
        price_ret = close[ticker].pct_change().shift(-1)
        aligned   = df_m["signal"].reindex(price_ret.index)
        strat_ret = aligned * price_ret
        ret_cols.append(strat_ret.rename(ticker))

    if not ret_cols:
        return {}

    combined  = pd.concat(ret_cols, axis=1).dropna(how="all")
    strat_ret = combined.mean(axis=1).dropna()
    equity    = (1 + strat_ret).cumprod() * config.INITIAL_CAPITAL

    return {
        "name":          "Momentum",
        "returns":       strat_ret,
        "equity":        equity,
        "sharpe":        round(sharpe_ratio(strat_ret), 2),
        "max_drawdown":  round(max_drawdown(equity) * 100, 2),
        "win_rate":      round(win_rate(strat_ret) * 100, 2),
        "profit_factor": round(profit_factor(strat_ret), 2),
        "total_return":  round((equity.iloc[-1] / config.INITIAL_CAPITAL - 1) * 100, 2),
    }


def run_all(close: pd.DataFrame) -> dict:
    """Run all 3 backtests and also produce the blended portfolio equity."""
    results = {
        "stat_arb":  backtest_stat_arb(close),
        "carry":     backtest_carry(close),
        "momentum":  backtest_momentum(close),
    }

    # Build combined equity curve weighted by config.STRATEGY_WEIGHTS
    ret_series = []
    for key, weight in config.STRATEGY_WEIGHTS.items():
        bt = results.get(key)
        if bt and "returns" in bt:
            ret_series.append(bt["returns"] * weight)

    if ret_series:
        combined  = pd.concat(ret_series, axis=1).dropna(how="all").sum(axis=1)
        portfolio = (1 + combined).cumprod() * config.INITIAL_CAPITAL
        results["portfolio"] = {
            "name":         "Combined Portfolio",
            "equity":       portfolio,
            "returns":      combined,
            "sharpe":       round(sharpe_ratio(combined), 2),
            "max_drawdown": round(max_drawdown(portfolio) * 100, 2),
            "win_rate":     round(win_rate(combined) * 100, 2),
            "total_return": round((portfolio.iloc[-1] / config.INITIAL_CAPITAL - 1) * 100, 2),
        }

    return results


def equity_to_chart(equity: pd.Series, max_points: int = 200) -> dict:
    """Downsample equity curve for Chart.js (labels + data lists)."""
    if equity is None or equity.empty:
        return {"labels": [], "data": []}
    step   = max(1, len(equity) // max_points)
    sliced = equity.iloc[::step]
    return {
        "labels": sliced.index.strftime("%Y-%m-%d").tolist(),
        "data":   [round(v, 2) for v in sliced.values],
    }
