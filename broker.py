"""
broker.py — OANDA v20 REST API wrapper

Provides a clean interface for:
  - Fetching account info (NAV, balance, open P&L)
  - Getting live bid/ask prices
  - Placing market orders
  - Closing positions

Falls back gracefully if OANDA credentials are not configured.
"""

import logging
from typing import Optional

import config

logger = logging.getLogger(__name__)

# Try importing oandapyV20 — gracefully degrade if not installed
try:
    import oandapyV20
    import oandapyV20.endpoints.accounts   as accounts
    import oandapyV20.endpoints.orders     as orders
    import oandapyV20.endpoints.positions  as positions
    import oandapyV20.endpoints.pricing    as pricing
    import oandapyV20.endpoints.trades     as trades
    _OANDA_AVAILABLE = True
except ImportError:
    _OANDA_AVAILABLE = False
    logger.warning("oandapyV20 not installed — broker will run in simulation mode.")


def _is_configured() -> bool:
    return bool(config.OANDA_API_KEY and config.OANDA_ACCOUNT_ID)


def _client():
    return oandapyV20.API(
        access_token=config.OANDA_API_KEY,
        environment=config.OANDA_ENVIRONMENT,
    )


# ── Public API ────────────────────────────────────────────────────────────────

def is_live() -> bool:
    """True if OANDA credentials are set and library is available."""
    return _OANDA_AVAILABLE and _is_configured()


def get_account() -> dict:
    """Return real account summary: balance, NAV, unrealised P&L."""
    if not is_live():
        return {"mode": "SIMULATION", "balance": None, "nav": None, "unrealised_pl": None}

    try:
        client = _client()
        r = accounts.AccountSummary(config.OANDA_ACCOUNT_ID)
        client.request(r)
        a = r.response["account"]
        return {
            "mode":          "LIVE DEMO",
            "balance":       float(a["balance"]),
            "nav":           float(a["NAV"]),
            "unrealised_pl": float(a["unrealizedPL"]),
            "open_trades":   int(a["openTradeCount"]),
            "margin_used":   float(a["marginUsed"]),
            "currency":      a["currency"],
        }
    except Exception as exc:
        logger.error("get_account failed: %s", exc)
        return {"mode": "ERROR", "error": str(exc)}


def get_open_positions() -> list[dict]:
    """Return list of currently open positions on the OANDA account."""
    if not is_live():
        return []

    try:
        client = _client()
        r = positions.OpenPositions(config.OANDA_ACCOUNT_ID)
        client.request(r)
        result = []
        for p in r.response.get("positions", []):
            long_u  = int(p["long"]["units"])
            short_u = int(p["short"]["units"])
            units   = long_u if long_u != 0 else short_u
            pl      = float(p["unrealizedPL"])
            result.append({
                "instrument":    p["instrument"],
                "units":         units,
                "direction":     "LONG" if units > 0 else "SHORT",
                "unrealised_pl": pl,
                "avg_price":     float(p["long"]["averagePrice"] if units > 0
                                       else p["short"]["averagePrice"]),
            })
        return result
    except Exception as exc:
        logger.error("get_open_positions failed: %s", exc)
        return []


def get_prices(yf_tickers: list[str]) -> dict[str, float]:
    """Return mid-prices for a list of yfinance tickers via OANDA pricing."""
    if not is_live():
        return {}

    instruments = [
        config.OANDA_INSTRUMENTS[t]
        for t in yf_tickers
        if t in config.OANDA_INSTRUMENTS
    ]
    if not instruments:
        return {}

    try:
        client = _client()
        params = {"instruments": ",".join(instruments)}
        r = pricing.PricingInfo(config.OANDA_ACCOUNT_ID, params=params)
        client.request(r)

        result = {}
        reverse_map = {v: k for k, v in config.OANDA_INSTRUMENTS.items()}
        for price in r.response.get("prices", []):
            inst  = price["instrument"]
            mid   = (float(price["asks"][0]["price"]) + float(price["bids"][0]["price"])) / 2
            yf_tk = reverse_map.get(inst, inst)
            result[yf_tk] = mid
        return result
    except Exception as exc:
        logger.error("get_prices failed: %s", exc)
        return {}


def place_market_order(yf_ticker: str, signal: int, units: int = None) -> Optional[dict]:
    """
    Place a market order on OANDA.
      signal: +1 = buy, −1 = sell
      units:  override default TRADE_UNITS
    Returns order fill dict or None on failure.
    """
    if not is_live():
        logger.info("SIMULATION mode — not placing real order for %s", yf_ticker)
        return None

    instrument = config.OANDA_INSTRUMENTS.get(yf_ticker)
    if not instrument:
        logger.warning("No OANDA instrument mapping for %s", yf_ticker)
        return None

    trade_units = (units or config.TRADE_UNITS) * signal   # negative = sell

    order_data = {
        "order": {
            "type":       "MARKET",
            "instrument": instrument,
            "units":      str(trade_units),
            "timeInForce": "FOK",          # Fill-Or-Kill
            "positionFill": "DEFAULT",
        }
    }

    try:
        client = _client()
        r = orders.OrderCreate(config.OANDA_ACCOUNT_ID, data=order_data)
        client.request(r)
        fill = r.response.get("orderFillTransaction", {})
        logger.info(
            "ORDER FILLED | %s %s | price=%.5f | units=%d",
            "BUY" if signal > 0 else "SELL",
            instrument,
            float(fill.get("price", 0)),
            trade_units,
        )
        return {
            "instrument": instrument,
            "direction":  "BUY" if signal > 0 else "SELL",
            "units":      trade_units,
            "price":      float(fill.get("price", 0)),
            "trade_id":   fill.get("tradeOpened", {}).get("tradeID"),
        }
    except Exception as exc:
        logger.error("place_market_order failed for %s: %s", instrument, exc)
        return None


def close_position(yf_ticker: str) -> Optional[dict]:
    """Close the entire open position for one instrument."""
    if not is_live():
        return None

    instrument = config.OANDA_INSTRUMENTS.get(yf_ticker)
    if not instrument:
        return None

    try:
        client = _client()
        data   = {"longUnits": "ALL", "shortUnits": "ALL"}
        r = positions.PositionClose(config.OANDA_ACCOUNT_ID, instrument, data=data)
        client.request(r)
        logger.info("POSITION CLOSED | %s", instrument)
        return r.response
    except Exception as exc:
        # Position may not exist — not always an error
        logger.debug("close_position %s: %s", instrument, exc)
        return None


def has_open_position(yf_ticker: str) -> bool:
    """Check if we already have an open position for this ticker."""
    open_pos = get_open_positions()
    instrument = config.OANDA_INSTRUMENTS.get(yf_ticker, "")
    return any(p["instrument"] == instrument for p in open_pos)
