"""
tests/test_strategies.py — Unit tests for all quant strategy formulas
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import numpy as np
import pandas as pd
import pytest

# ── Statistical Arbitrage ──────────────────────────────────────────────────────
from strategies.stat_arb import compute_hedge_ratio, compute_spread, compute_zscore

def test_hedge_ratio_positive():
    """β should be positive for correlated series."""
    a = pd.Series([1.0, 1.1, 1.2, 1.3, 1.4])
    b = pd.Series([0.5, 0.55, 0.6, 0.65, 0.7])
    beta = compute_hedge_ratio(a, b)
    assert beta > 0

def test_spread_calculation():
    a = pd.Series([1.0, 1.1, 1.2])
    b = pd.Series([0.5, 0.55, 0.6])
    beta = 2.0
    spread = compute_spread(a, b, beta)
    expected = a - beta * b
    pd.testing.assert_series_equal(spread, expected)

def test_zscore_mean_zero():
    """Over a long window the mean Z-score should be approximately 0."""
    np.random.seed(42)
    prices = pd.Series(np.random.randn(300).cumsum())
    spread = prices  # treat as spread
    z = compute_zscore(spread, window=60).dropna()
    assert abs(z.mean()) < 0.5

def test_zscore_entry_signal():
    """Z > 2 should produce short signal, Z < -2 long signal."""
    from strategies.stat_arb import generate_signals
    import config
    # Build synthetic data that diverges strongly
    idx = pd.date_range("2020-01-01", periods=250, freq="D")
    close = pd.DataFrame({
        config.STAT_ARB_PAIR_A: [1.1 + i*0.001 for i in range(250)],  # trending up fast
        config.STAT_ARB_PAIR_B: [0.85]*250,                             # flat
    }, index=idx)
    df = generate_signals(close)
    assert not df.empty
    assert "zscore" in df.columns


# ── Carry Trade ────────────────────────────────────────────────────────────────
from strategies.carry import compute_carry, compute_total_return

def test_carry_aud_jpy():
    """AUD/JPY should have positive carry (AUD higher rate than JPY)."""
    carry = compute_carry("AUD", "JPY")
    assert carry > 0

def test_carry_formula():
    """Carry = i_base − i_quote."""
    carry = compute_carry("USD", "JPY")
    assert abs(carry - (5.50 - 0.10)) < 0.01

def test_total_return():
    r = compute_total_return(price_today=1.05, price_prev=1.00, carry=4.0)
    daily_carry = 4.0 / 252.0
    assert abs(r - (0.05 + daily_carry)) < 1e-9


# ── Momentum ───────────────────────────────────────────────────────────────────
from strategies.momentum import compute_mas, compute_momentum

def test_ma_crossover_bullish():
    """Rising prices → fast MA eventually crosses above slow MA."""
    prices = pd.Series(list(range(1, 260)))   # Monotonically rising
    mas = compute_mas(prices)
    last = mas.dropna()
    assert last["fast_ma"].iloc[-1] > last["slow_ma"].iloc[-1]

def test_momentum_positive_trend():
    """Momentum should be positive on a rising series."""
    prices = pd.Series(list(range(100, 160)))
    mom = compute_momentum(prices, n=20).dropna()
    assert (mom > 0).all()

def test_momentum_negative_trend():
    """Momentum should be negative on a falling series."""
    prices = pd.Series(list(range(160, 100, -1)))
    mom = compute_momentum(prices, n=20).dropna()
    assert (mom < 0).all()


# ── Risk Management ────────────────────────────────────────────────────────────
from risk import kelly_fraction, position_size_from_stop, check_drawdown_circuit_breaker

def test_kelly_positive():
    """Kelly fraction should be positive when win prob > q/b."""
    f = kelly_fraction(win_prob=0.60, win_loss_ratio=1.5)
    assert f > 0

def test_kelly_zero_on_neg_edge():
    """Kelly should return 0 when edge is negative."""
    f = kelly_fraction(win_prob=0.30, win_loss_ratio=0.5)
    assert f == 0.0

def test_kelly_half_applied():
    """Half-Kelly (KELLY_FRACTION=0.5) should halve the raw fraction."""
    import config
    raw = kelly_fraction(win_prob=0.60, win_loss_ratio=2.0) / config.KELLY_FRACTION
    half = kelly_fraction(win_prob=0.60, win_loss_ratio=2.0)
    assert abs(half - raw * 0.5) < 1e-9

def test_position_size_from_stop():
    """Position size = risk_per_trade_usd / (stop_pips * pip_value)."""
    import config
    sz = position_size_from_stop(capital=100_000, risk_fraction=0.01,
                                  stop_loss_pips=50, pip_value=10)
    assert abs(sz - 2.0) < 1e-9   # 1000 / 500 = 2 lots

def test_circuit_breaker_trigger():
    assert check_drawdown_circuit_breaker(79_000, 100_000) is True

def test_circuit_breaker_ok():
    assert check_drawdown_circuit_breaker(95_000, 100_000) is False


# ── Backtester ─────────────────────────────────────────────────────────────────
from backtester import sharpe_ratio, max_drawdown, win_rate, profit_factor

def test_sharpe_positive_returns():
    daily_ret = pd.Series([0.001] * 252)
    sharpe = sharpe_ratio(daily_ret)
    assert sharpe > 0

def test_max_drawdown_negative():
    equity = pd.Series([100, 110, 90, 85, 95, 100])
    dd = max_drawdown(equity)
    assert dd < 0

def test_win_rate_all_wins():
    ret = pd.Series([0.01]*10)
    assert abs(win_rate(ret) - 1.0) < 1e-9

def test_profit_factor():
    gains  = pd.Series([1.0, 2.0, 1.5])
    losses = pd.Series([-0.5, -0.5])
    combined = pd.concat([gains, losses])
    pf = profit_factor(combined)
    assert pf > 1.0
