"""
宏观经济数据采集模块
数据源：FRED API（美联储经济数据库）- 免费
"""
from datetime import datetime
from typing import Optional

import requests

from src.utils.config import get_settings
from src.utils.db import execute_many, fetch_all
from src.utils.logger import get_logger
from src.utils.time_utils import now_utc

logger = get_logger("data.macro")

# 关注的关键宏观经济指标
FRED_SERIES = {
    "DFF": "联邦基金有效利率",
    "CPIAUCSL": "CPI（消费者价格指数）",
    "UNRATE": "失业率",
    "PAYEMS": "非农就业人数",
    "GDP": "GDP",
    "T10Y2Y": "10年/2年期国债利差",
    "DTWEXBGS": "美元指数（贸易加权）",
    "M2SL": "M2 货币供应量",
}


def fetch_fred_series(
    series_id: str,
    observation_start: Optional[str] = None,
    limit: int = 5,
) -> list[dict]:
    """
    从 FRED API 获取经济指标数据。
    series_id: FRED 数据系列 ID
    """
    config = get_settings().get("macro", {}).get("fred", {})
    if not config.get("enabled"):
        logger.debug("FRED API 未启用")
        return []

    api_key = config.get("api_key", "")
    if not api_key:
        logger.warning("FRED API Key 未配置，跳过宏观数据采集")
        return []

    base_url = config.get("base_url", "https://api.stlouisfed.org/fred")

    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "sort_order": "desc",
        "limit": limit,
    }
    if observation_start:
        params["observation_start"] = observation_start

    try:
        resp = requests.get(
            f"{base_url}/series/observations",
            params=params,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

        results = []
        for obs in data.get("observations", []):
            value = obs.get("value", ".")
            if value == ".":
                continue
            results.append({
                "date": obs["date"],
                "value": value,
                "series_id": series_id,
                "description": FRED_SERIES.get(series_id, series_id),
            })

        logger.info("FRED %s (%s): 获取 %d 条", series_id, FRED_SERIES.get(series_id, ""), len(results))
        return results

    except Exception as e:
        logger.error("FRED API 请求失败: series=%s, error=%s", series_id, e)
        return []


def fetch_all_macro_data() -> list[dict]:
    """采集所有关注的宏观经济指标"""
    all_data = []
    for series_id, desc in FRED_SERIES.items():
        data = fetch_fred_series(series_id, limit=3)
        all_data.extend(data)
    return all_data


def save_macro_events(data_list: list[dict]) -> int:
    """保存宏观数据为经济日历事件"""
    if not data_list:
        return 0

    sql = """
        INSERT INTO macro_calendar (event_name, event_time, country, importance, actual_value)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE actual_value = VALUES(actual_value)
    """
    params = [
        (
            f"{item['description']} ({item['series_id']})",
            datetime.strptime(item["date"], "%Y-%m-%d"),
            "US",
            "HIGH" if item["series_id"] in ("DFF", "CPIAUCSL", "UNRATE", "PAYEMS") else "MEDIUM",
            item["value"],
        )
        for item in data_list
    ]
    count = execute_many(sql, params)
    logger.info("写入宏观数据: %d 条", count)
    return count


def fetch_and_save() -> int:
    """采集并保存宏观经济数据"""
    data = fetch_all_macro_data()
    return save_macro_events(data)


def get_upcoming_events(days: int = 7) -> list[dict]:
    """获取未来 N 天的宏观经济事件"""
    return fetch_all(
        """
        SELECT * FROM macro_calendar
        WHERE event_time >= NOW()
          AND event_time <= DATE_ADD(NOW(), INTERVAL %s DAY)
        ORDER BY event_time ASC
        """,
        (days,),
    )
