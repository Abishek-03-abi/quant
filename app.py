"""
app.py — Flask Web Server + Scheduler

Serves the dashboard at http://localhost:5000
API endpoints deliver JSON for Chart.js and strategy panels.
APScheduler refreshes data every MONITOR_INTERVAL_MIN minutes.
"""

import logging
import threading
import time

from flask import Flask, jsonify, render_template
from flask_cors import CORS
from apscheduler.schedulers.background import BackgroundScheduler

import config
import data_fetcher
import backtester
from strategies import stat_arb, carry, momentum
import broker
from portfolio import Portfolio
from execution import ExecutionEngine
from monitor import StrategyMonitor
from risk import compute_position_size

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# ── Global state ──────────────────────────────────────────────────────────────
_lock      = threading.Lock()
_portfolio = Portfolio()
_engine    = ExecutionEngine(_portfolio)
_monitor   = StrategyMonitor()
_state: dict = {}          # Holds latest computed data


def _refresh():
    """Download data, run all strategies + backtest, update state."""
    logger.info("Refreshing data and signals …")
    try:
        data  = data_fetcher.fetch_all()
        close = data_fetcher.get_close(data)

        if close.empty:
            logger.warning("No close data available.")
            return

        # ── Strategy signals ────────────────────────────────────────────────
        sa_sig  = stat_arb.latest_signal(close)
        ca_sig  = carry.latest_signal(close)
        mo_sig  = momentum.latest_signal(close)

        # ── Backtest ────────────────────────────────────────────────────────
        bt_results = backtester.run_all(close)
        _monitor.update(bt_results)

        # ── Equity chart data ────────────────────────────────────────────────
        charts = {}
        for key in ("stat_arb", "carry", "momentum", "portfolio"):
            bt = bt_results.get(key)
            if bt and "equity" in bt:
                charts[key] = backtester.equity_to_chart(bt["equity"])

        # ── Risk metrics ─────────────────────────────────────────────────────
        sa_win  = bt_results.get("stat_arb", {}).get("win_rate", 55) / 100
        risk_info = compute_position_size(
            capital          = _portfolio.cash,
            win_prob         = sa_win,
            win_loss_ratio   = 1.5,
        )

        # ── Latest prices ────────────────────────────────────────────────────
        latest_prices = {}
        for ticker in config.PAIRS:
            if ticker in close.columns:
                latest_prices[ticker] = round(float(close[ticker].dropna().iloc[-1]), 5)

        # Override latest_prices with real OANDA mid prices if live
        oanda_prices = broker.get_prices(config.PAIRS)
        for t, p in oanda_prices.items():
            latest_prices[t] = p

        # ── Portfolio summary ─────────────────────────────────────────────────
        port_summary = _portfolio.summary(latest_prices)

        # ── Simulate execution on each strategy's latest signal ──────────────
        for key, sig_dict, pairs_key in [
            ("stat_arb",  sa_sig,  [config.STAT_ARB_PAIR_A]),
            ("momentum",  mo_sig,  config.MOMENTUM_PAIRS[:1]),
        ]:
            if _monitor.is_trading_allowed(key):
                sig   = sig_dict.get("signal", 0)
                tkr   = pairs_key[0]
                price = latest_prices.get(tkr, 0)
                if price:
                    _engine.process_signal(tkr, sig, price, strategy=key)

        # ── OANDA Account Sync ───────────────────────────────────────────────
        oanda_acc = broker.get_account()
        oanda_pos = broker.get_open_positions()

        with _lock:
            _state.update({
                "signals": {
                    "stat_arb":  sa_sig,
                    "carry":     ca_sig,
                    "momentum":  mo_sig,
                },
                "backtest": {
                    k: {
                        "name":          v.get("name"),
                        "sharpe":        v.get("sharpe"),
                        "max_drawdown":  v.get("max_drawdown"),
                        "win_rate":      v.get("win_rate"),
                        "profit_factor": v.get("profit_factor"),
                        "total_return":  v.get("total_return"),
                    }
                    for k, v in bt_results.items()
                    if isinstance(v, dict)
                },
                "oanda": {
                    "account":   oanda_acc,
                    "positions": oanda_pos,
                },
                "charts":         charts,
                "risk":           risk_info,
                "latest_prices":  latest_prices,
                "portfolio":      port_summary,
                "health":         _monitor.all_statuses(),
                "orders":         _engine.recent_orders(50),
                "trades":         _portfolio.recent_trades(50),
                "error":          None,
            })

        logger.info("Refresh complete.")
    except Exception as exc:
        logger.exception("Refresh failed: %s", exc)
        with _lock:
            _state["error"] = f"CRITICAL REFRESH ERROR: {str(exc)}"


# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html",
                           page_title="QuantBot | FX Trading Dashboard",
                           refresh_seconds=config.REFRESH_SECONDS)


@app.route("/api/state")
def api_state():
    with _lock:
        return jsonify(_state)


@app.route("/api/signals")
def api_signals():
    with _lock:
        return jsonify(_state.get("signals", {}))


@app.route("/api/backtest")
def api_backtest():
    with _lock:
        return jsonify(_state.get("backtest", {}))


@app.route("/api/charts")
def api_charts():
    with _lock:
        return jsonify(_state.get("charts", {}))


@app.route("/api/portfolio")
def api_portfolio():
    with _lock:
        return jsonify({
            "summary":  _state.get("portfolio", {}),
            "risk":     _state.get("risk", {}),
            "health":   _state.get("health", {}),
            "orders":   _state.get("orders", []),
            "trades":   _state.get("trades", []),
            "prices":   _state.get("latest_prices", {}),
        })


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    threading.Thread(target=_refresh, daemon=True).start()
    return jsonify({"status": "refresh started"})


# ── Startup ───────────────────────────────────────────────────────────────────
def _startup():
    _refresh()
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        _refresh,
        "interval",
        minutes=config.MONITOR_INTERVAL_MIN,
        id="refresh_job",
    )
    scheduler.start()
    logger.info("Scheduler started — refresh every %d min", config.MONITOR_INTERVAL_MIN)


if __name__ == "__main__":
    _startup()
    app.run(
        host="0.0.0.0",
        port=config.FLASK_PORT,
        debug=config.FLASK_DEBUG,
        use_reloader=False,
    )
