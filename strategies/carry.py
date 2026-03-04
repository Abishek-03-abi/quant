"""
strategies/carry.py — Stage 2: Carry Trade Strategy

Formulas:
  Carry   = i_base − i_quote
  R_total = (S_{t+1} − S_t) + (i_base − i_quote)

Signal rule:
  Long  pairs with the highest positive carry
  Short pairs with the highest negative carry
"""

import pandas as pd

import config


def compute_carry(base_ccy: str, quote_ccy: str) -> float:
    """Carry = i_base − i_quote  (both in % per annum)."""
    i_base  = config.INTEREST_RATES.get(base_ccy, 0.0)
    i_quote = config.INTEREST_RATES.get(quote_ccy, 0.0)
    return i_base - i_quote


def compute_total_return(
    price_today: float,
    price_prev: float,
    carry: float,
) -> float:
    """R_total = price change + daily carry accrual."""
    price_change = price_today - price_prev
    daily_carry  = carry / 252.0          # Convert annual % to daily decimal
    return price_change + daily_carry


def generate_signals(close: pd.DataFrame) -> pd.DataFrame:
    """
    For each carry pair, compute daily carry and total return.
    Returns DataFrame indexed by date with a column per pair showing the signal.
    """
    records = {}
    for base, quote, ticker in config.CARRY_PAIRS:
        if ticker not in close.columns:
            continue
        carry = compute_carry(base, quote)
        prices = close[ticker].dropna()
        daily_return = prices.pct_change()
        daily_carry  = carry / 252.0 / 100.0     # % → decimal → daily
        total_return = daily_return + daily_carry
        records[ticker] = {
            "carry":  carry,
            "series": total_return,
        }

    if not records:
        return pd.DataFrame()

    # Build signal DataFrame — rank carries, long top, short bottom
    carry_values = {t: v["carry"] for t, v in records.items()}
    sorted_pairs = sorted(carry_values.items(), key=lambda x: x[1], reverse=True)

    # Simple long/short signals based on carry rank
    n_pairs = len(sorted_pairs)
    signal_map = {}
    for i, (ticker, _) in enumerate(sorted_pairs):
        if i < n_pairs // 2:
            signal_map[ticker] = 1     # Long (high carry)
        else:
            signal_map[ticker] = -1    # Short (low carry)

    all_series  = pd.DataFrame({t: v["series"] for t, v in records.items()})
    signal_cols = pd.DataFrame(
        {t: signal_map[t] for t in all_series.columns},
        index=all_series.index,
    )
    return signal_cols


def latest_signal(close: pd.DataFrame) -> dict:
    """Dashboard snapshot — show best and worst carry pairs."""
    rows = []
    for base, quote, ticker in config.CARRY_PAIRS:
        carry = compute_carry(base, quote)
        rows.append({"ticker": ticker, "base": base, "quote": quote, "carry": carry})

    rows.sort(key=lambda x: x["carry"], reverse=True)
    if not rows:
        return {"signal": 0, "label": "NO DATA", "pairs": []}

    best  = rows[0]
    worst = rows[-1]
    signal = 1 if best["carry"] > 0 else 0

    return {
        "signal":      signal,
        "label":       f"LONG {best['ticker']} / SHORT {worst['ticker']}",
        "best_pair":   best["ticker"],
        "best_carry":  round(best["carry"], 2),
        "worst_pair":  worst["ticker"],
        "worst_carry": round(worst["carry"], 2),
        "pairs":       rows,
    }
