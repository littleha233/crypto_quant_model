"""
K线数据采集模块 - 通过 ccxt 从 Binance 采集 OHLCV 数据
"""
from datetime import datetime
from typing import Optional

import ccxt
import pandas as pd

from src.utils.config import get_exchange_config, get_enabled_symbols
from src.utils.db import execute_many, fetch_one
from src.utils.logger import get_logger
from src.utils.time_utils import now_utc, ms_to_datetime, datetime_to_ms, days_ago

logger = get_logger("data.kline")

_exchange: Optional[ccxt.Exchange] = None


def get_exchange() -> ccxt.Exchange:
    """获取交易所实例"""
    global _exchange
    if _exchange is None:
        config = get_exchange_config()
        exchange_class = getattr(ccxt, config.get("name", "binance"))
        _exchange = exchange_class({
            "apiKey": config.get("api_key", ""),
            "secret": config.get("api_secret", ""),
            "timeout": config.get("timeout", 30) * 1000,
            "rateLimit": config.get("rate_limit", 10),
            "enableRateLimit": True,
            "options": {
                "defaultType": "future",
            },
        })
        if config.get("testnet"):
            _exchange.set_sandbox_mode(True)
        logger.info("交易所 %s 已初始化 (testnet=%s)", config["name"], config.get("testnet"))
    return _exchange


def fetch_klines(
    symbol: str,
    timeframe: str = "1h",
    since: Optional[datetime] = None,
    limit: int = 500,
) -> pd.DataFrame:
    """
    从交易所获取 K 线数据。
    返回 DataFrame: open_time, open, high, low, close, volume, quote_volume
    """
    exchange = get_exchange()

    since_ms = datetime_to_ms(since) if since else None

    try:
        ohlcv = exchange.fetch_ohlcv(
            symbol=symbol,
            timeframe=timeframe,
            since=since_ms,
            limit=limit,
        )
    except ccxt.BaseError as e:
        logger.error("获取 K 线失败: symbol=%s, timeframe=%s, error=%s", symbol, timeframe, e)
        return pd.DataFrame()

    if not ohlcv:
        logger.warning("K 线数据为空: symbol=%s, timeframe=%s", symbol, timeframe)
        return pd.DataFrame()

    df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["open_time"] = df["timestamp"].apply(lambda ts: ms_to_datetime(ts))
    df["quote_volume"] = 0  # ccxt 标准 OHLCV 不含 quote_volume，后续可从原始 API 补充
    df["symbol"] = symbol
    df["timeframe"] = timeframe

    logger.info(
        "获取 K 线: symbol=%s, timeframe=%s, count=%d, range=[%s, %s]",
        symbol, timeframe, len(df),
        df["open_time"].iloc[0] if len(df) > 0 else "N/A",
        df["open_time"].iloc[-1] if len(df) > 0 else "N/A",
    )

    return df[["symbol", "timeframe", "open_time", "open", "high", "low", "close", "volume", "quote_volume"]]


def save_klines(df: pd.DataFrame) -> int:
    """将 K 线数据写入 MySQL（UPSERT）"""
    if df.empty:
        return 0

    sql = """
        INSERT INTO kline (symbol, timeframe, open_time, open, high, low, close, volume, quote_volume)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            open = VALUES(open),
            high = VALUES(high),
            low = VALUES(low),
            close = VALUES(close),
            volume = VALUES(volume),
            quote_volume = VALUES(quote_volume)
    """
    params = [
        (
            row["symbol"], row["timeframe"], row["open_time"],
            row["open"], row["high"], row["low"], row["close"],
            row["volume"], row["quote_volume"],
        )
        for _, row in df.iterrows()
    ]
    count = execute_many(sql, params)
    logger.info("写入 K 线: %d 条", count)
    return count


def get_latest_kline_time(symbol: str, timeframe: str) -> Optional[datetime]:
    """获取数据库中最新的 K 线时间"""
    result = fetch_one(
        "SELECT MAX(open_time) as latest FROM kline WHERE symbol = %s AND timeframe = %s",
        (symbol, timeframe),
    )
    if result and result.get("latest"):
        return result["latest"]
    return None


def fetch_and_save(symbol: str, timeframe: str = "1h", limit: int = 500) -> int:
    """采集并保存 K 线数据（增量更新）"""
    latest = get_latest_kline_time(symbol, timeframe)
    since = latest if latest else days_ago(30)

    df = fetch_klines(symbol, timeframe, since=since, limit=limit)
    if df.empty:
        return 0

    return save_klines(df)


def get_latest_prices() -> dict[str, float]:
    """从数据库获取各交易对的最新收盘价"""
    from src.utils.db import fetch_all as db_fetch_all
    symbols = get_enabled_symbols()
    prices = {}
    for sym_config in symbols:
        symbol = sym_config["symbol"]
        result = fetch_one(
            "SELECT `close` FROM kline WHERE symbol = %s ORDER BY open_time DESC LIMIT 1",
            (symbol,),
        )
        if result and result.get("close"):
            prices[symbol] = float(result["close"])
    return prices


def fetch_all_symbols():
    """采集所有启用交易对的 K 线数据"""
    symbols = get_enabled_symbols()
    total = 0
    for sym_config in symbols:
        symbol = sym_config["symbol"]
        timeframes = sym_config.get("timeframes", ["1h"])
        for tf in timeframes:
            count = fetch_and_save(symbol, tf)
            total += count
    logger.info("K 线采集完成，共写入 %d 条", total)
    return total
