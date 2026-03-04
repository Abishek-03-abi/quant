"""
data_fetcher.py — Stage 1: Data Collection
Downloads and caches OHLCV data for all configured FX pairs via yfinance.
"""

import os
import pickle
import datetime
import logging
import tempfile

import pandas as pd
import yfinance as yf

import config

logger = logging.getLogger(__name__)

# Use system temp directory for cache to avoid permissions issues on Render/Cloud
CACHE_DIR = os.path.join(tempfile.gettempdir(), "quantbot_cache")
os.makedirs(CACHE_DIR, exist_ok=True)


def _cache_path(ticker: str) -> str:
    return os.path.join(CACHE_DIR, f"{ticker.replace('=', '_')}.pkl")


def _is_stale(path: str, max_age_hours: int = 4) -> bool:
    if not os.path.exists(path):
        return True
    age = datetime.datetime.now().timestamp() - os.path.getmtime(path)
    return age > max_age_hours * 3600


def fetch_pair(ticker: str, force: bool = False) -> pd.DataFrame:
    """Download OHLCV for a single ticker; uses disk cache to avoid hammering Yahoo."""
    cache = _cache_path(ticker)
    if not force and not _is_stale(cache):
        with open(cache, "rb") as f:
            return pickle.load(f)

    logger.info("Downloading %s …", ticker)
    df = yf.download(
        ticker,
        period=f"{config.LOOKBACK_DAYS}d",
        interval=config.DATA_INTERVAL,
        auto_adjust=True,
        progress=False,
    )
    if df.empty:
        logger.warning("No data returned for %s", ticker)
        return pd.DataFrame()

    df.index = pd.to_datetime(df.index)
    df.sort_index(inplace=True)

    # Flatten MultiIndex columns if present (yfinance >= 0.2.x)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    with open(cache, "wb") as f:
        pickle.dump(df, f)

    return df


def fetch_all(force: bool = False) -> dict[str, pd.DataFrame]:
    """Fetch all pairs from config.PAIRS. Returns dict {ticker: DataFrame}."""
    data = {}
    for ticker in config.PAIRS:
        df = fetch_pair(ticker, force=force)
        if not df.empty:
            data[ticker] = df
    return data


def get_close(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Align all pair Close prices into a single wide DataFrame."""
    closes = {}
    for ticker, df in data.items():
        if "Close" in df.columns:
            closes[ticker] = df["Close"]
    return pd.DataFrame(closes).dropna(how="all")
