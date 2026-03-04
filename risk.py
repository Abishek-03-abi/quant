"""
risk.py — Stage 5: Risk Management

Implements:
  Kelly Criterion:  f = (bp − q) / b
  Position sizing:  Position Size = Risk per Trade / Stop Loss Distance
  Drawdown breaker: halt if portfolio DD > MAX_DRAWDOWN_LIMIT
"""

import config


def kelly_fraction(win_prob: float, win_loss_ratio: float) -> float:
    """
    f = (bp − q) / b
    b = win/loss ratio, p = win probability, q = 1 − p
    Returns half-Kelly for safety.
    """
    p = win_prob
    q = 1.0 - p
    b = win_loss_ratio
    if b <= 0:
        return 0.0
    f = (b * p - q) / b
    f = max(0.0, f)                          # Can't be negative
    return f * config.KELLY_FRACTION         # Half-Kelly


def position_size_from_stop(
    capital: float,
    risk_fraction: float = config.RISK_PER_TRADE,
    stop_loss_pips: float = config.STOP_LOSS_PIPS,
    pip_value: float = config.PIP_VALUE,
) -> float:
    """
    Position Size = Risk per Trade / Stop Loss Distance
    Risk per Trade = capital × risk_fraction
    """
    risk_usd = capital * risk_fraction
    return risk_usd / (stop_loss_pips * pip_value)


def check_drawdown_circuit_breaker(
    current_equity: float,
    initial_capital: float = config.INITIAL_CAPITAL,
) -> bool:
    """Returns True if trading should be HALTED (drawdown exceeds limit)."""
    dd = (current_equity - initial_capital) / initial_capital
    return dd < -config.MAX_DRAWDOWN_LIMIT


def compute_position_size(
    capital: float,
    win_prob: float,
    win_loss_ratio: float,
    stop_loss_pips: float = config.STOP_LOSS_PIPS,
) -> dict:
    """
    Combines Kelly fraction and stop-loss sizing to suggest position size.
    Returns dict with both methods and the conservative (min) recommendation.
    """
    kelly_f  = kelly_fraction(win_prob, win_loss_ratio)
    kelly_sz  = capital * kelly_f

    sl_sz     = position_size_from_stop(capital, stop_loss_pips=stop_loss_pips)
    suggested = min(kelly_sz, sl_sz)

    return {
        "kelly_fraction":       round(kelly_f, 4),
        "kelly_size_usd":       round(kelly_sz, 2),
        "stop_loss_size_usd":   round(sl_sz, 2),
        "recommended_usd":      round(suggested, 2),
        "risk_per_trade_pct":   round(config.RISK_PER_TRADE * 100, 2),
        "stop_loss_pips":       stop_loss_pips,
    }
