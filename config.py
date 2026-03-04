"""
config.py — Central configuration for the Quant FX Trading Bot
All parameters live here; change this file to adapt the bot.
"""

# ─── Data ──────────────────────────────────────────────────────────────────────
LOOKBACK_DAYS = 50           # yfinance max for 15m data is 60 days
DATA_INTERVAL  = "15m"       # 15-minute candles

# FX pairs expressed as yfinance tickers (Yahoo uses =X suffix)
PAIRS = [
    "EURUSD=X",
    "GBPUSD=X",
    "USDJPY=X",
    "AUDJPY=X",
    "EURJPY=X",
    "GBPJPY=X",
]

# ─── Strategy: Statistical Arbitrage ──────────────────────────────────────────
STAT_ARB_PAIR_A      = "EURUSD=X"
STAT_ARB_PAIR_B      = "GBPUSD=X"
STAT_ARB_WINDOW      = 60       # Rolling window for μ and σ (days)
STAT_ARB_Z_ENTRY     = 2.0      # Enter trade when |Z| > this
STAT_ARB_Z_EXIT      = 0.0      # Exit trade when |Z| crosses 0

# ─── Strategy: Carry Trade ─────────────────────────────────────────────────────
# Central bank interest rates (annualised %).  Update manually as rates change.
INTEREST_RATES = {
    "USD": 5.50,
    "EUR": 4.50,
    "GBP": 5.25,
    "JPY": 0.10,
    "AUD": 4.35,
}

CARRY_PAIRS = [
    ("AUD", "JPY", "AUDJPY=X"),
    ("GBP", "JPY", "GBPJPY=X"),
    ("USD", "JPY", "USDJPY=X"),
    ("EUR", "JPY", "EURJPY=X"),
    ("GBP", "USD", "GBPUSD=X"),
]

# ─── Strategy: Momentum ────────────────────────────────────────────────────────
MOMENTUM_PAIRS         = ["USDJPY=X", "EURJPY=X", "GBPJPY=X", "EURUSD=X"]
MOMENTUM_FAST_MA       = 50
MOMENTUM_SLOW_MA       = 200
MOMENTUM_LOOKBACK      = 20     # Periods for momentum = P_t / P_{t-n} - 1

# ─── Portfolio Construction ────────────────────────────────────────────────────
STRATEGY_WEIGHTS = {
    "stat_arb":  0.33,
    "carry":     0.33,
    "momentum":  0.34,
}

INITIAL_CAPITAL = 100_000      # USD

# ─── Risk Management ──────────────────────────────────────────────────────────
RISK_PER_TRADE       = 0.01    # 1 % of capital per trade
STOP_LOSS_PIPS       = 50      # Default stop-loss distance in pips
PIP_VALUE            = 10      # USD per pip per standard lot
MAX_DRAWDOWN_LIMIT   = 0.20    # Halt if portfolio DD exceeds 20 %
KELLY_FRACTION       = 0.5     # Half-Kelly for safety

# ─── Execution Simulation ─────────────────────────────────────────────────────
SLIPPAGE_PIPS        = 1       # Simulated slippage in pips
SPREAD_PIPS          = 1       # Simulated bid/ask spread

# ─── Monitoring ───────────────────────────────────────────────────────────────
MONITOR_INTERVAL_MIN = 15      # How often the scheduler runs (matches 15m candle close)
SHARPE_MIN_THRESHOLD = 0.5     # Below this → strategy flagged DEGRADED
WINRATE_MIN          = 0.40    # Below this → strategy flagged DEGRADED

# ─── Flask ────────────────────────────────────────────────────────────────────
FLASK_PORT           = 5000
FLASK_DEBUG          = False
REFRESH_SECONDS      = 60      # Dashboard polling interval

# ─── OANDA Demo Account ────────────────────────────────────────────────────────
# ✏️  PASTE YOUR CREDENTIALS BELOW after creating a free OANDA Practice account
#     at https://www.oanda.com  → My Account → Manage API Access
#
# Leave as "" to run in SIMULATION mode (no real orders placed).
OANDA_API_KEY      = "813a3fa72706960b6c14a8c9c4462238-4240edb47dc8a38a3af65309122c034f"
OANDA_ACCOUNT_ID   = "101-001-38704003-001"
OANDA_ENVIRONMENT  = "practice"  # "practice" = demo, "live" = real money

TRADE_UNITS        = 1000        # Units per trade (1000 = micro lot, ~$0.10/pip)

# yfinance ticker  →  OANDA instrument name
OANDA_INSTRUMENTS = {
    "EURUSD=X": "EUR_USD",
    "GBPUSD=X": "GBP_USD",
    "USDJPY=X": "USD_JPY",
    "AUDJPY=X": "AUD_JPY",
    "EURJPY=X": "EUR_JPY",
    "GBPJPY=X": "GBP_JPY",
}
