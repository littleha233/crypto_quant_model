"""
时间工具 - 时间格式转换、时区处理
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

import pytz

UTC = timezone.utc


def now_utc() -> datetime:
    """获取当前 UTC 时间"""
    return datetime.now(UTC)


def now_timestamp_ms() -> int:
    """获取当前 UTC 时间戳（毫秒）"""
    return int(now_utc().timestamp() * 1000)


def ms_to_datetime(timestamp_ms: int) -> datetime:
    """毫秒时间戳转 datetime（UTC）"""
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC)


def datetime_to_ms(dt: datetime) -> int:
    """datetime 转毫秒时间戳"""
    return int(dt.timestamp() * 1000)


def hours_ago(hours: float) -> datetime:
    """获取 N 小时前的 UTC 时间"""
    return now_utc() - timedelta(hours=hours)


def days_ago(days: int) -> datetime:
    """获取 N 天前的 UTC 时间"""
    return now_utc() - timedelta(days=days)


def time_decay(hours_elapsed: float, half_life_hours: float = 6.0) -> float:
    """
    时间衰减函数：每过 half_life_hours 小时权重减半。
    用于消息面评分的时间加权。
    """
    return 0.5 ** (hours_elapsed / half_life_hours)


def format_datetime(dt: datetime, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """格式化 datetime 为字符串"""
    return dt.strftime(fmt)


def parse_datetime(s: str, fmt: str = "%Y-%m-%d %H:%M:%S") -> datetime:
    """解析字符串为 datetime（UTC）"""
    dt = datetime.strptime(s, fmt)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


TIMEFRAME_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
    "1w": 604800,
}


def timeframe_to_seconds(timeframe: str) -> int:
    """将K线时间周期字符串转为秒数"""
    if timeframe in TIMEFRAME_SECONDS:
        return TIMEFRAME_SECONDS[timeframe]
    raise ValueError(f"不支持的时间周期: {timeframe}")
