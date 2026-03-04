"""
portfolio.py — Stage 4: Portfolio Construction

Combines signals from all strategies with configured weights.
Tracks open positions, realised/unrealised P&L.
R_portfolio = Σ w_i × R_i
"""

import datetime
from dataclasses import dataclass, field
from typing import Optional

import config


@dataclass
class Position:
    ticker:    str
    direction: int           # +1 long, −1 short
    entry_price: float
    size:      float         # notional USD
    strategy:  str
    entry_time: datetime.datetime = field(default_factory=datetime.datetime.utcnow)
    exit_price:  Optional[float]  = None
    exit_time:   Optional[datetime.datetime] = None
    realised_pnl: float = 0.0

    @property
    def is_open(self) -> bool:
        return self.exit_price is None

    def close(self, exit_price: float) -> float:
        self.exit_price = exit_price
        self.exit_time  = datetime.datetime.utcnow()
        self.realised_pnl = self.direction * (exit_price - self.entry_price) * self.size
        return self.realised_pnl

    def unrealised_pnl(self, current_price: float) -> float:
        if not self.is_open:
            return 0.0
        return self.direction * (current_price - self.entry_price) * self.size


class Portfolio:
    def __init__(self, initial_capital: float = config.INITIAL_CAPITAL):
        self.initial_capital   = initial_capital
        self.cash              = initial_capital
        self.positions: list[Position] = []
        self.closed_trades: list[Position] = []

    # ── Position management ────────────────────────────────────────────────────
    def open_position(
        self,
        ticker: str,
        direction: int,
        entry_price: float,
        size: float,
        strategy: str,
    ) -> Position:
        pos = Position(
            ticker=ticker,
            direction=direction,
            entry_price=entry_price,
            size=size,
            strategy=strategy,
        )
        self.positions.append(pos)
        self.cash -= size
        return pos

    def close_position(self, pos: Position, exit_price: float) -> float:
        pnl = pos.close(exit_price)
        self.cash += pos.size + pnl
        self.positions.remove(pos)
        self.closed_trades.append(pos)
        return pnl

    # ── P&L ───────────────────────────────────────────────────────────────────
    def total_unrealised(self, current_prices: dict[str, float]) -> float:
        return sum(
            p.unrealised_pnl(current_prices.get(p.ticker, p.entry_price))
            for p in self.positions
        )

    def total_equity(self, current_prices: dict[str, float]) -> float:
        return self.cash + self.total_unrealised(current_prices)

    def total_realised_pnl(self) -> float:
        return sum(t.realised_pnl for t in self.closed_trades)

    def drawdown(self, current_prices: dict[str, float]) -> float:
        equity = self.total_equity(current_prices)
        return (equity - self.initial_capital) / self.initial_capital

    # ── Summary ───────────────────────────────────────────────────────────────
    def summary(self, current_prices: dict[str, float] = None) -> dict:
        cp = current_prices or {}
        equity = self.cash if not cp else self.total_equity(cp)
        closed_pnl = self.total_realised_pnl()
        wins   = [t for t in self.closed_trades if t.realised_pnl > 0]
        n_closed = len(self.closed_trades)
        return {
            "initial_capital":  self.initial_capital,
            "cash":             round(self.cash, 2),
            "equity":           round(equity, 2),
            "realised_pnl":     round(closed_pnl, 2),
            "open_positions":   len(self.positions),
            "closed_trades":    n_closed,
            "win_rate":         round(len(wins) / n_closed * 100, 2) if n_closed else 0.0,
            "return_pct":       round((equity - self.initial_capital) / self.initial_capital * 100, 2),
        }

    def recent_trades(self, n: int = 50) -> list[dict]:
        trades = self.closed_trades[-n:]
        return [
            {
                "ticker":     t.ticker,
                "strategy":   t.strategy,
                "direction":  "BUY" if t.direction == 1 else "SELL",
                "entry":      round(t.entry_price, 5),
                "exit":       round(t.exit_price or 0, 5),
                "size":       round(t.size, 2),
                "pnl":        round(t.realised_pnl, 2),
                "entry_time": t.entry_time.strftime("%Y-%m-%d %H:%M"),
                "exit_time":  t.exit_time.strftime("%Y-%m-%d %H:%M") if t.exit_time else "—",
            }
            for t in reversed(trades)
        ]
