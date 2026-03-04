"""
execution.py — Stage 6: Automated Execution Engine

Reads signals → determines position size → simulates order placement.
Deducts slippage and spread from realised P&L.
If OANDA credentials are set, routes orders via broker.py.
"""

import datetime
import logging
from typing import Optional

import config
import broker
from portfolio import Portfolio, Position
from risk import position_size_from_stop, check_drawdown_circuit_breaker

logger = logging.getLogger(__name__)


class ExecutionEngine:
    def __init__(self, portfolio: Portfolio):
        self.portfolio = portfolio
        self.halted    = False
        self.order_log: list[dict] = []

    def _slippage_cost(self, price: float) -> float:
        """Simulate slippage + spread as a price adjustment."""
        pip = price * 0.0001          # rough pip size
        return (config.SLIPPAGE_PIPS + config.SPREAD_PIPS) * pip

    def _log_order(self, order_type: str, ticker: str, direction: int,
                   price: float, size: float, strategy: str, note: str = ""):
        entry = {
            "time":      datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
            "type":      order_type,
            "ticker":    ticker,
            "direction": "BUY" if direction == 1 else "SELL",
            "price":     round(price, 5),
            "size":      round(size, 2),
            "strategy":  strategy,
            "note":      note,
        }
        self.order_log.append(entry)
        if len(self.order_log) > 200:
            self.order_log = self.order_log[-200:]
        logger.info("ORDER %s | %s %s @ %.5f | sz=%.2f | %s",
                    order_type, entry["direction"], ticker, price, size, strategy)

    def process_signal(
        self,
        ticker: str,
        signal: int,
        price: float,
        strategy: str,
        win_prob: float = 0.55,
        win_loss_ratio: float = 1.5,
    ) -> Optional[Position]:
        """
        signal: +1 = buy, −1 = sell, 0 = exit / do nothing
        """
        if self.halted:
            logger.warning("Execution halted — max drawdown breached.")
            return None

        # Check drawdown circuit breaker
        equity = self.portfolio.cash
        if check_drawdown_circuit_breaker(equity, config.INITIAL_CAPITAL):
            self.halted = True
            logger.error("CIRCUIT BREAKER TRIGGERED — DD > %.0f%%", config.MAX_DRAWDOWN_LIMIT * 100)
            return None

        # Close any opposite open positions for this ticker/strategy
        for pos in list(self.portfolio.positions):
            if pos.ticker == ticker and pos.strategy == strategy:
                if pos.direction != signal or signal == 0:
                    adj_price = price + self._slippage_cost(price) * (-pos.direction)
                    pnl = self.portfolio.close_position(pos, adj_price)
                    self._log_order("CLOSE", ticker, -pos.direction, adj_price,
                                    pos.size, strategy, f"PnL={pnl:+.2f}")
                    if broker.is_live():
                        broker.close_position(ticker)

        if signal == 0:
            return None

        # Size the new position
        size = position_size_from_stop(self.portfolio.cash)
        if size <= 0:
            return None

        # Apply slippage to entry for simulation
        adj_price = price + self._slippage_cost(price) * (-signal)

        # Execute Live Order if OANDA configured
        if broker.is_live():
            if not broker.has_open_position(ticker):
                oanda_fill = broker.place_market_order(ticker, signal)
                if oanda_fill:
                    adj_price = oanda_fill["price"]
                    size = abs(oanda_fill["units"])
                else:
                    return None
            else:
                return None

        pos = self.portfolio.open_position(ticker, signal, adj_price, size, strategy)
        self._log_order("OPEN", ticker, signal, adj_price, size, strategy)
        return pos

    def recent_orders(self, n: int = 50) -> list[dict]:
        return list(reversed(self.order_log[-n:]))
