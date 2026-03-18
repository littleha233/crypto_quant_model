"""
支撑阻力位计算模块
斐波那契回撤、枢轴点、前高前低
"""
import numpy as np
import pandas as pd

from src.utils.logger import get_logger

logger = get_logger("indicators.support_resistance")


def calc_fibonacci_levels(high: float, low: float) -> dict:
    """
    计算斐波那契回撤位。
    基于一段行情的高低点计算关键支撑阻力位。
    """
    diff = high - low
    return {
        "fib_0": high,
        "fib_236": high - diff * 0.236,
        "fib_382": high - diff * 0.382,
        "fib_500": high - diff * 0.500,
        "fib_618": high - diff * 0.618,
        "fib_786": high - diff * 0.786,
        "fib_1": low,
    }


def calc_pivot_points(high: float, low: float, close: float) -> dict:
    """
    计算枢轴点（标准法）。
    基于前一周期的高/低/收盘价。
    """
    pivot = (high + low + close) / 3
    r1 = 2 * pivot - low
    r2 = pivot + (high - low)
    r3 = high + 2 * (pivot - low)
    s1 = 2 * pivot - high
    s2 = pivot - (high - low)
    s3 = low - 2 * (high - pivot)

    return {
        "pivot": pivot,
        "r1": r1, "r2": r2, "r3": r3,
        "s1": s1, "s2": s2, "s3": s3,
    }


def find_swing_highs_lows(
    df: pd.DataFrame,
    window: int = 5,
) -> tuple[list[float], list[float]]:
    """
    寻找摆动高点和低点（前高前低）。
    window: 左右各需要多少根 K 线确认
    """
    highs_col = df["high"].astype(float)
    lows_col = df["low"].astype(float)

    swing_highs = []
    swing_lows = []

    for i in range(window, len(df) - window):
        is_high = True
        is_low = True
        for j in range(1, window + 1):
            if highs_col.iloc[i] <= highs_col.iloc[i - j] or highs_col.iloc[i] <= highs_col.iloc[i + j]:
                is_high = False
            if lows_col.iloc[i] >= lows_col.iloc[i - j] or lows_col.iloc[i] >= lows_col.iloc[i + j]:
                is_low = False

        if is_high:
            swing_highs.append(float(highs_col.iloc[i]))
        if is_low:
            swing_lows.append(float(lows_col.iloc[i]))

    return swing_highs, swing_lows


def calculate_support_resistance(df: pd.DataFrame) -> dict:
    """
    综合计算支撑阻力位。
    返回所有关键价格水平。
    """
    if df.empty or len(df) < 20:
        return {}

    high_series = df["high"].astype(float)
    low_series = df["low"].astype(float)
    close_series = df["close"].astype(float)

    period_high = float(high_series.max())
    period_low = float(low_series.min())
    current_close = float(close_series.iloc[-1])

    result = {}

    # 斐波那契回撤
    fib = calc_fibonacci_levels(period_high, period_low)
    result["fibonacci"] = fib

    # 枢轴点（基于最近一根日线 / 最近一根 K 线）
    last_high = float(high_series.iloc[-1])
    last_low = float(low_series.iloc[-1])
    last_close = float(close_series.iloc[-1])
    pivot = calc_pivot_points(last_high, last_low, last_close)
    result["pivot_points"] = pivot

    # 前高前低
    swing_highs, swing_lows = find_swing_highs_lows(df)
    result["swing_highs"] = sorted(swing_highs, reverse=True)[:5]
    result["swing_lows"] = sorted(swing_lows)[:5]

    # 当前价格与支撑阻力位的关系
    nearest_support = None
    nearest_resistance = None

    all_levels = sorted(
        list(fib.values()) + list(pivot.values()) + swing_highs + swing_lows
    )
    for level in all_levels:
        if level < current_close and (nearest_support is None or level > nearest_support):
            nearest_support = level
        if level > current_close and (nearest_resistance is None or level < nearest_resistance):
            nearest_resistance = level

    result["current_price"] = current_close
    result["nearest_support"] = nearest_support
    result["nearest_resistance"] = nearest_resistance

    # 距支撑/阻力的百分比
    if nearest_support and current_close > 0:
        result["support_distance_pct"] = round(
            (current_close - nearest_support) / current_close * 100, 2
        )
    if nearest_resistance and current_close > 0:
        result["resistance_distance_pct"] = round(
            (nearest_resistance - current_close) / current_close * 100, 2
        )

    logger.info(
        "支撑阻力: price=%.2f, support=%.2f, resistance=%.2f",
        current_close,
        nearest_support or 0,
        nearest_resistance or 0,
    )

    return result


def score_support_resistance(levels: dict) -> tuple[float, dict]:
    """
    支撑阻力位评分。
    靠近强支撑 → 看多
    靠近强阻力 → 看空
    """
    if not levels:
        return 0, {}

    support_dist = levels.get("support_distance_pct", 50)
    resistance_dist = levels.get("resistance_distance_pct", 50)

    score = 0
    signals = {
        "nearest_support": levels.get("nearest_support"),
        "nearest_resistance": levels.get("nearest_resistance"),
        "support_distance_pct": support_dist,
        "resistance_distance_pct": resistance_dist,
    }

    # 越靠近支撑位越看多
    if support_dist < 1:
        score += 30
        signals["near_support"] = True
    elif support_dist < 3:
        score += 15

    # 越靠近阻力位越看空
    if resistance_dist < 1:
        score -= 30
        signals["near_resistance"] = True
    elif resistance_dist < 3:
        score -= 15

    score = float(np.clip(score, -100, 100))
    return score, signals
