"""
链上数据采集模块
免费版：恐惧贪婪指数 (Alternative.me)
付费版预留：Glassnode, CryptoQuant (MVRV/SOPR/NUPL/NVT 等)
"""
from datetime import datetime, timezone
from typing import Optional

import requests

from src.utils.config import get_settings
from src.utils.db import execute_many
from src.utils.logger import get_logger
from src.utils.time_utils import now_utc, ms_to_datetime

logger = get_logger("data.onchain")


def fetch_fear_greed_index(limit: int = 1) -> Optional[list[dict]]:
    """
    获取恐惧贪婪指数（免费 API）
    数据源：Alternative.me
    返回: [{"value": 75, "classification": "Greed", "timestamp": datetime}, ...]
    """
    config = get_settings().get("news_sources", {}).get("alternative_me", {})
    base_url = config.get("base_url", "https://api.alternative.me/fng/")

    try:
        resp = requests.get(
            base_url,
            params={"limit": limit, "format": "json"},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("data", []):
            results.append({
                "value": int(item["value"]),
                "classification": item["value_classification"],
                "timestamp": datetime.fromtimestamp(int(item["timestamp"]), tz=timezone.utc),
            })

        logger.info("恐惧贪婪指数: %s", results[0] if results else "无数据")
        return results

    except Exception as e:
        logger.error("获取恐惧贪婪指数失败: %s", e)
        return None


def fetch_glassnode_metric(metric: str, asset: str = "BTC") -> Optional[dict]:
    """
    Glassnode API（付费版预留）
    metric: 如 'market/mvrv', 'indicators/sopr', 'indicators/nupl'
    """
    config = get_settings().get("news_sources", {}).get("glassnode", {})
    if not config.get("enabled"):
        logger.debug("Glassnode 未启用，跳过")
        return None

    api_key = config.get("api_key", "")
    if not api_key:
        logger.warning("Glassnode API Key 未配置")
        return None

    base_url = config.get("base_url", "https://api.glassnode.com/v1")

    try:
        resp = requests.get(
            f"{base_url}/metrics/{metric}",
            params={
                "a": asset,
                "api_key": api_key,
                "i": "24h",
                "s": None,  # 默认最新
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        if data:
            latest = data[-1]
            return {
                "value": latest.get("v", 0),
                "timestamp": datetime.utcfromtimestamp(latest.get("t", 0)),
            }
        return None

    except Exception as e:
        logger.error("Glassnode API 请求失败: metric=%s, error=%s", metric, e)
        return None


def fetch_cryptoquant_metric(metric: str, asset: str = "btc") -> Optional[dict]:
    """CryptoQuant API（付费版预留）"""
    config = get_settings().get("news_sources", {}).get("cryptoquant", {})
    if not config.get("enabled"):
        logger.debug("CryptoQuant 未启用，跳过")
        return None

    # 预留接口结构，启用后补充完整逻辑
    logger.info("CryptoQuant 接口预留: metric=%s", metric)
    return None


def fetch_onchain_data(symbol: str) -> dict:
    """采集完整链上数据"""
    asset = symbol.split("/")[0]  # "BTC/USDT" -> "BTC"

    data = {
        "symbol": symbol,
        "timestamp": now_utc(),
        "active_addresses": 0,
        "new_addresses": 0,
        "mvrv": 0,
        "sopr": 0,
        "nupl": 0,
        "nvt": 0,
        "fear_greed_index": 0,
    }

    # 恐惧贪婪指数（免费，通用指标不分币种）
    fgi = fetch_fear_greed_index(limit=1)
    if fgi:
        data["fear_greed_index"] = fgi[0]["value"]

    # Glassnode 指标（付费版）
    if get_settings().get("news_sources", {}).get("glassnode", {}).get("enabled"):
        mvrv = fetch_glassnode_metric("market/mvrv", asset)
        if mvrv:
            data["mvrv"] = mvrv["value"]

        sopr = fetch_glassnode_metric("indicators/sopr", asset)
        if sopr:
            data["sopr"] = sopr["value"]

        nupl = fetch_glassnode_metric("indicators/nupl", asset)
        if nupl:
            data["nupl"] = nupl["value"]

        nvt = fetch_glassnode_metric("indicators/nvt", asset)
        if nvt:
            data["nvt"] = nvt["value"]

    logger.info(
        "链上数据: symbol=%s, fear_greed=%d, mvrv=%.4f",
        symbol, data["fear_greed_index"], data["mvrv"],
    )
    return data


def save_onchain_data(data: dict) -> int:
    """保存链上数据到数据库"""
    sql = """
        INSERT INTO on_chain (
            symbol, timestamp, active_addresses, new_addresses,
            mvrv, sopr, nupl, nvt, fear_greed_index
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            active_addresses = VALUES(active_addresses),
            new_addresses = VALUES(new_addresses),
            mvrv = VALUES(mvrv),
            sopr = VALUES(sopr),
            nupl = VALUES(nupl),
            nvt = VALUES(nvt),
            fear_greed_index = VALUES(fear_greed_index)
    """
    params = [(
        data["symbol"], data["timestamp"],
        data["active_addresses"], data["new_addresses"],
        data["mvrv"], data["sopr"], data["nupl"], data["nvt"],
        data["fear_greed_index"],
    )]
    return execute_many(sql, params)


def fetch_and_save(symbol: str) -> int:
    """采集并保存链上数据"""
    data = fetch_onchain_data(symbol)
    return save_onchain_data(data)


def fetch_all_symbols():
    """采集所有启用交易对的链上数据"""
    from src.utils.config import get_enabled_symbols
    symbols = get_enabled_symbols()
    total = 0
    for sym_config in symbols:
        count = fetch_and_save(sym_config["symbol"])
        total += count
    logger.info("链上数据采集完成，共写入 %d 条", total)
    return total
