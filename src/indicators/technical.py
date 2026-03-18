"""
技术指标计算模块
使用 TA-Lib + pandas-ta 计算所有技术指标，输出 ModuleSignal
"""
from datetime import datetime
from typing import Optional

import numpy as np
import pandas as pd
import talib

from src.models import ModuleSignal
from src.utils.config import get_scoring_weights
from src.utils.db import fetch_all
from src.utils.logger import get_logger

logger = get_logger("indicators.technical")


# ============================================================
# 指标计算函数
# ============================================================

def calc_ma(close: pd.Series, periods: list[int] = None) -> dict:
    """移动均线"""
    if periods is None:
        periods = [7, 20, 50, 120, 200]
    return {f"ma_{p}": talib.SMA(close, timeperiod=p) for p in periods}


def calc_ema(close: pd.Series, periods: list[int] = None) -> dict:
    """指数移动均线"""
    if periods is None:
        periods = [12, 26, 50]
    return {f"ema_{p}": talib.EMA(close, timeperiod=p) for p in periods}


def calc_macd(close: pd.Series) -> dict:
    """MACD"""
    dif, dea, hist = talib.MACD(close, fastperiod=12, slowperiod=26, signalperiod=9)
    return {"macd_dif": dif, "macd_dea": dea, "macd_hist": hist}


def calc_rsi(close: pd.Series, period: int = 14) -> dict:
    """RSI"""
    return {"rsi": talib.RSI(close, timeperiod=period)}


def calc_kdj(high: pd.Series, low: pd.Series, close: pd.Series) -> dict:
    """KDJ"""
    k, d = talib.STOCH(high, low, close,
                       fastk_period=9, slowk_period=3, slowd_period=3)
    j = 3 * k - 2 * d
    return {"kdj_k": k, "kdj_d": d, "kdj_j": j}


def calc_bollinger(close: pd.Series, period: int = 20) -> dict:
    """布林带"""
    upper, middle, lower = talib.BBANDS(close, timeperiod=period, nbdevup=2, nbdevdn=2)
    width = (upper - lower) / middle
    return {
        "boll_upper": upper, "boll_middle": middle, "boll_lower": lower,
        "boll_width": width,
    }


def calc_adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> dict:
    """ADX"""
    return {"adx": talib.ADX(high, low, close, timeperiod=period)}


def calc_cci(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> dict:
    """CCI"""
    return {"cci": talib.CCI(high, low, close, timeperiod=period)}


def calc_williams_r(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> dict:
    """%R 威廉指标"""
    return {"willr": talib.WILLR(high, low, close, timeperiod=period)}


def calc_obv(close: pd.Series, volume: pd.Series) -> dict:
    """OBV"""
    return {"obv": talib.OBV(close, volume)}


def calc_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> dict:
    """ATR"""
    return {"atr": talib.ATR(high, low, close, timeperiod=period)}


def calc_vwap(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series) -> dict:
    """VWAP（当前周期）"""
    typical_price = (high + low + close) / 3
    cumulative_tp_vol = (typical_price * volume).cumsum()
    cumulative_vol = volume.cumsum()
    vwap = cumulative_tp_vol / cumulative_vol
    return {"vwap": vwap}


def calculate_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    计算所有技术指标。
    输入 DataFrame 需包含: open, high, low, close, volume
    返回附加指标列的 DataFrame
    """
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)
    volume = df["volume"].astype(float)

    indicators = {}

    # 趋势类
    indicators.update(calc_ma(close))
    indicators.update(calc_ema(close))
    indicators.update(calc_macd(close))
    indicators.update(calc_adx(high, low, close))

    # 动量/超买超卖类
    indicators.update(calc_rsi(close))
    indicators.update(calc_kdj(high, low, close))
    indicators.update(calc_cci(high, low, close))
    indicators.update(calc_williams_r(high, low, close))

    # 量价类
    indicators.update(calc_obv(close, volume))
    indicators.update(calc_vwap(high, low, close, volume))

    # 波动率
    indicators.update(calc_bollinger(close))
    indicators.update(calc_atr(high, low, close))

    for name, series in indicators.items():
        df[name] = series

    return df


# ============================================================
# 信号评分
# ============================================================

def score_trend(df: pd.DataFrame) -> tuple[float, dict]:
    """趋势类指标评分（-100 到 +100）"""
    latest = df.iloc[-1]
    signals = {}
    scores = []

    # MA 金叉/死叉
    if not np.isnan(latest.get("ma_7", np.nan)) and not np.isnan(latest.get("ma_50", np.nan)):
        if latest["ma_7"] > latest["ma_50"]:
            scores.append(30)
            signals["ma_cross"] = "golden"
        else:
            scores.append(-30)
            signals["ma_cross"] = "death"

    # MACD
    if not np.isnan(latest.get("macd_dif", np.nan)) and not np.isnan(latest.get("macd_dea", np.nan)):
        if latest["macd_dif"] > latest["macd_dea"]:
            scores.append(25)
            signals["macd"] = "bullish"
        else:
            scores.append(-25)
            signals["macd"] = "bearish"

        # MACD 柱状图方向
        if len(df) >= 2 and not np.isnan(df.iloc[-2].get("macd_hist", np.nan)):
            if latest["macd_hist"] > df.iloc[-2]["macd_hist"]:
                scores.append(10)
                signals["macd_hist_trend"] = "expanding"
            else:
                scores.append(-10)
                signals["macd_hist_trend"] = "contracting"

    # ADX 趋势强度
    if not np.isnan(latest.get("adx", np.nan)):
        if latest["adx"] > 25:
            signals["adx_trend"] = "strong"
            scores.append(15)
        else:
            signals["adx_trend"] = "weak"

    # EMA 排列
    if not np.isnan(latest.get("ema_12", np.nan)) and not np.isnan(latest.get("ema_26", np.nan)):
        if latest["ema_12"] > latest["ema_26"]:
            scores.append(20)
            signals["ema_arrangement"] = "bullish"
        else:
            scores.append(-20)
            signals["ema_arrangement"] = "bearish"

    score = np.clip(np.mean(scores) if scores else 0, -100, 100)
    return float(score), signals


def score_momentum(df: pd.DataFrame) -> tuple[float, dict]:
    """动量类指标评分"""
    latest = df.iloc[-1]
    signals = {}
    scores = []

    # RSI
    rsi = latest.get("rsi", np.nan)
    if not np.isnan(rsi):
        signals["rsi"] = float(rsi)
        if rsi > 70:
            scores.append(-40)
            signals["rsi_status"] = "overbought"
        elif rsi < 30:
            scores.append(40)
            signals["rsi_status"] = "oversold"
        elif rsi > 50:
            scores.append(15)
            signals["rsi_status"] = "bullish"
        else:
            scores.append(-15)
            signals["rsi_status"] = "bearish"

    # KDJ
    j = latest.get("kdj_j", np.nan)
    if not np.isnan(j):
        signals["kdj_j"] = float(j)
        if j > 100:
            scores.append(-30)
            signals["kdj_status"] = "overbought"
        elif j < 0:
            scores.append(30)
            signals["kdj_status"] = "oversold"

    # CCI
    cci = latest.get("cci", np.nan)
    if not np.isnan(cci):
        signals["cci"] = float(cci)
        if cci > 100:
            scores.append(-20)
            signals["cci_status"] = "overbought"
        elif cci < -100:
            scores.append(20)
            signals["cci_status"] = "oversold"

    # Williams %R
    willr = latest.get("willr", np.nan)
    if not np.isnan(willr):
        signals["willr"] = float(willr)
        if willr > -20:
            scores.append(-20)
            signals["willr_status"] = "overbought"
        elif willr < -80:
            scores.append(20)
            signals["willr_status"] = "oversold"

    score = np.clip(np.mean(scores) if scores else 0, -100, 100)
    return float(score), signals


def score_volume(df: pd.DataFrame) -> tuple[float, dict]:
    """量价类指标评分"""
    latest = df.iloc[-1]
    signals = {}
    scores = []
    close = float(latest["close"])

    # OBV 趋势
    if len(df) >= 10 and "obv" in df.columns:
        obv_now = df["obv"].iloc[-1]
        obv_prev = df["obv"].iloc[-10]
        if not np.isnan(obv_now) and not np.isnan(obv_prev):
            if obv_now > obv_prev:
                scores.append(20)
                signals["obv_trend"] = "rising"
            else:
                scores.append(-20)
                signals["obv_trend"] = "falling"

    # VWAP
    vwap = latest.get("vwap", np.nan)
    if not np.isnan(vwap):
        signals["vwap"] = float(vwap)
        if close > vwap:
            scores.append(15)
            signals["vwap_position"] = "above"
        else:
            scores.append(-15)
            signals["vwap_position"] = "below"

    # 成交量异常（与 20 周期均值对比）
    if len(df) >= 20 and "volume" in df.columns:
        avg_vol = df["volume"].iloc[-20:].astype(float).mean()
        curr_vol = float(latest["volume"])
        if avg_vol > 0:
            vol_ratio = curr_vol / avg_vol
            signals["volume_ratio"] = round(vol_ratio, 2)
            if vol_ratio > 2:
                scores.append(20)  # 放量
                signals["volume_status"] = "high"
            elif vol_ratio < 0.5:
                scores.append(-10)  # 缩量
                signals["volume_status"] = "low"

    score = np.clip(np.mean(scores) if scores else 0, -100, 100)
    return float(score), signals


def score_volatility(df: pd.DataFrame) -> tuple[float, dict]:
    """波动率指标评分"""
    latest = df.iloc[-1]
    signals = {}
    scores = []
    close = float(latest["close"])

    # 布林带位置
    boll_upper = latest.get("boll_upper", np.nan)
    boll_lower = latest.get("boll_lower", np.nan)
    boll_middle = latest.get("boll_middle", np.nan)
    if not np.isnan(boll_upper) and not np.isnan(boll_lower):
        if close >= boll_upper:
            scores.append(-30)
            signals["bollinger_position"] = "above_upper"
        elif close <= boll_lower:
            scores.append(30)
            signals["bollinger_position"] = "below_lower"
        elif close > boll_middle:
            scores.append(10)
            signals["bollinger_position"] = "upper_half"
        else:
            scores.append(-10)
            signals["bollinger_position"] = "lower_half"

    # 布林带宽度（收窄预警）
    boll_width = latest.get("boll_width", np.nan)
    if not np.isnan(boll_width):
        signals["boll_width"] = float(boll_width)
        if len(df) >= 20 and "boll_width" in df.columns:
            avg_width = df["boll_width"].iloc[-20:].mean()
            if not np.isnan(avg_width) and avg_width > 0:
                if boll_width < avg_width * 0.5:
                    signals["boll_squeeze"] = True

    # ATR
    atr = latest.get("atr", np.nan)
    if not np.isnan(atr):
        signals["atr"] = float(atr)

    score = np.clip(np.mean(scores) if scores else 0, -100, 100)
    return float(score), signals


# ============================================================
# 综合技术指标评分
# ============================================================

def get_kline_data(symbol: str, timeframe: str, limit: int = 200) -> pd.DataFrame:
    """从数据库读取 K 线数据"""
    rows = fetch_all(
        """
        SELECT open_time, open, high, low, close, volume
        FROM kline
        WHERE symbol = %s AND timeframe = %s
        ORDER BY open_time DESC
        LIMIT %s
        """,
        (symbol, timeframe, limit),
    )
    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df = df.sort_values("open_time").reset_index(drop=True)
    return df


def calculate_technical_signal(symbol: str, timeframe: str = "1h") -> Optional[ModuleSignal]:
    """
    计算技术指标综合评分，返回 ModuleSignal。
    """
    df = get_kline_data(symbol, timeframe)
    if df.empty or len(df) < 50:
        logger.warning("K 线数据不足: symbol=%s, timeframe=%s, count=%d", symbol, timeframe, len(df))
        return None

    # 计算所有指标
    df = calculate_all_indicators(df)

    # 子权重
    sub_weights = get_scoring_weights().get("technical_sub_weights", {})
    w_trend = sub_weights.get("trend", 0.30)
    w_momentum = sub_weights.get("momentum", 0.25)
    w_volume = sub_weights.get("volume", 0.20)
    w_volatility = sub_weights.get("volatility", 0.10)
    # support_resistance 在单独模块处理

    # 各子维度评分
    trend_score, trend_signals = score_trend(df)
    momentum_score, momentum_signals = score_momentum(df)
    volume_score, volume_signals = score_volume(df)
    volatility_score, volatility_signals = score_volatility(df)

    # 加权总分
    total_weight = w_trend + w_momentum + w_volume + w_volatility
    total_score = (
        trend_score * w_trend +
        momentum_score * w_momentum +
        volume_score * w_volume +
        volatility_score * w_volatility
    ) / total_weight

    # 置信度：基于信号一致性
    sub_scores = [trend_score, momentum_score, volume_score, volatility_score]
    same_direction = sum(1 for s in sub_scores if s * total_score > 0)
    confidence = same_direction / len(sub_scores)

    all_signals = {
        "trend": {"score": trend_score, **trend_signals},
        "momentum": {"score": momentum_score, **momentum_signals},
        "volume": {"score": volume_score, **volume_signals},
        "volatility": {"score": volatility_score, **volatility_signals},
        "price": float(df.iloc[-1]["close"]),
    }

    signal = ModuleSignal(
        score=total_score,
        confidence=confidence,
        signals=all_signals,
    )

    logger.info(
        "技术指标评分: symbol=%s, score=%.2f, confidence=%.2f, trend=%.1f, momentum=%.1f, volume=%.1f, volatility=%.1f",
        symbol, signal.score, signal.confidence,
        trend_score, momentum_score, volume_score, volatility_score,
    )

    return signal
