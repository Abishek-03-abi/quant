"""
monitor.py — Stage 7: Continuous Monitoring

APScheduler-driven health checks.
Flags strategies as ACTIVE / DEGRADED / PAUSED based on:
  - Sharpe ratio vs SHARPE_MIN_THRESHOLD
  - Win rate vs WINRATE_MIN
  - Drawdown circuit breaker
"""

import logging
from typing import Optional

import config

logger = logging.getLogger(__name__)


class StrategyMonitor:
    STATUSES = ("ACTIVE", "DEGRADED", "PAUSED")

    def __init__(self):
        # Internal state for each strategy
        self._status: dict[str, str] = {
            "stat_arb":  "ACTIVE",
            "carry":     "ACTIVE",
            "momentum":  "ACTIVE",
        }
        self._metrics: dict[str, dict] = {}

    def update(self, backtest_results: dict) -> None:
        """Feed latest backtest results and recompute health status."""
        for key in ("stat_arb", "carry", "momentum"):
            bt = backtest_results.get(key)
            if not bt:
                continue

            sharpe   = bt.get("sharpe", 0.0)
            win_rate = bt.get("win_rate", 0.0) / 100.0   # convert % → fraction
            dd       = bt.get("max_drawdown", 0.0) / 100.0   # convert % → fraction

            self._metrics[key] = {
                "sharpe":   sharpe,
                "win_rate": win_rate,
                "max_dd":   dd,
            }

            if abs(dd) > config.MAX_DRAWDOWN_LIMIT:
                new_status = "PAUSED"
            elif sharpe < config.SHARPE_MIN_THRESHOLD or win_rate < config.WINRATE_MIN:
                new_status = "DEGRADED"
            else:
                new_status = "ACTIVE"

            if new_status != self._status[key]:
                logger.warning(
                    "Strategy %s status changed: %s → %s",
                    key, self._status[key], new_status,
                )
            self._status[key] = new_status

    def get_status(self, key: str) -> str:
        return self._status.get(key, "UNKNOWN")

    def all_statuses(self) -> dict:
        result = {}
        for key in self._status:
            result[key] = {
                "status":  self._status[key],
                "metrics": self._metrics.get(key, {}),
            }
        return result

    def is_trading_allowed(self, key: str) -> bool:
        return self._status.get(key, "PAUSED") == "ACTIVE"
