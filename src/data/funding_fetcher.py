"""
资金费率/OI/多空比/清算数据采集模块
数据源：Binance Futures API (通过 ccxt)
"""
from datetime import datetime
from typing import Optional

from src.data.kline_fetcher import get_exchange
from src.utils.db import execute_many, fetch_one
from src.utils.logger import get_logger
from src.utils.time_utils import now_utc

logger = get_logger("data.funding")


def fetch_funding_rate(symbol: str) -> Optional[dict]:
    """获取当前资金费率"""
    exchange = get_exchange()
    try:
        # ccxt 统一接口
        funding = exchange.fetch_funding_rate(symbol)
        return {
            "funding_rate": float(funding.get("fundingRate", 0) or 0),
            "next_funding_time": funding.get("fundingDatetime"),
        }
    except Exception as e:
        logger.error("获取资金费率失败: symbol=%s, error=%s", symbol, e)
        return None


def fetch_open_interest(symbol: str) -> Optional[float]:
    """获取未平仓合约量"""
    exchange = get_exchange()
    try:
        oi = exchange.fetch_open_interest(symbol)
        return float(oi.get("openInterestAmount", 0) or 0)
    except Exception as e:
        logger.error("获取 OI 失败: symbol=%s, error=%s", symbol, e)
        return None


def fetch_long_short_ratio(symbol: str) -> Optional[float]:
    """
    获取多空比。
    Binance 特有 API，通过 ccxt 的 fetch 方法调用。
    """
    exchange = get_exchange()
    try:
        # 使用 Binance 原生 API
        if hasattr(exchange, "fapiPublicGetGlobalLongShortAccountRatio"):
            response = exchange.fapiPublicGetGlobalLongShortAccountRatio({
                "symbol": symbol.replace("/", "").replace(":USDT", ""),
                "period": "1h",
                "limit": 1,
            })
            if response and len(response) > 0:
                return float(response[0].get("longShortRatio", 0))
        return None
    except Exception as e:
        logger.error("获取多空比失败: symbol=%s, error=%s", symbol, e)
        return None


def fetch_fund_flow_data(symbol: str) -> dict:
    """采集完整资金流向数据"""
    data = {
        "symbol": symbol,
        "timestamp": now_utc(),
        "funding_rate": 0,
        "open_interest": 0,
        "long_short_ratio": 0,
        "exchange_inflow": 0,
        "exchange_outflow": 0,
        "net_flow": 0,
        "liquidation_long": 0,
        "liquidation_short": 0,
    }

    # 资金费率
    funding = fetch_funding_rate(symbol)
    if funding:
        data["funding_rate"] = funding["funding_rate"]

    # 未平仓合约
    oi = fetch_open_interest(symbol)
    if oi is not None:
        data["open_interest"] = oi

    # 多空比
    lsr = fetch_long_short_ratio(symbol)
    if lsr is not None:
        data["long_short_ratio"] = lsr

    # 注意：交易所流入流出和清算数据需要付费 API（Coinglass/CryptoQuant），
    # 这里先留空，后续切换付费版本时补充

    logger.info(
        "资金流向数据: symbol=%s, funding_rate=%.6f, OI=%.2f, L/S=%.4f",
        symbol, data["funding_rate"], data["open_interest"], data["long_short_ratio"],
    )
    return data


def save_fund_flow(data: dict) -> int:
    """保存资金流向数据到数据库"""
    sql = """
        INSERT INTO fund_flow (
            symbol, timestamp, exchange_inflow, exchange_outflow, net_flow,
            funding_rate, open_interest, long_short_ratio,
            liquidation_long, liquidation_short
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            exchange_inflow = VALUES(exchange_inflow),
            exchange_outflow = VALUES(exchange_outflow),
            net_flow = VALUES(net_flow),
            funding_rate = VALUES(funding_rate),
            open_interest = VALUES(open_interest),
            long_short_ratio = VALUES(long_short_ratio),
            liquidation_long = VALUES(liquidation_long),
            liquidation_short = VALUES(liquidation_short)
    """
    params = [(
        data["symbol"], data["timestamp"],
        data["exchange_inflow"], data["exchange_outflow"], data["net_flow"],
        data["funding_rate"], data["open_interest"], data["long_short_ratio"],
        data["liquidation_long"], data["liquidation_short"],
    )]
    return execute_many(sql, params)


def fetch_and_save(symbol: str) -> int:
    """采集并保存资金流向数据"""
    data = fetch_fund_flow_data(symbol)
    return save_fund_flow(data)


def fetch_all_symbols():
    """采集所有启用交易对的资金流向数据"""
    from src.utils.config import get_enabled_symbols
    symbols = get_enabled_symbols()
    total = 0
    for sym_config in symbols:
        symbol = sym_config["symbol"]
        count = fetch_and_save(symbol)
        total += count
    logger.info("资金流向采集完成，共写入 %d 条", total)
    return total
