"""
资金流向指标模块
将资金费率/OI/多空比等原始数据转为标准化评分（-100 ~ +100）
"""
import numpy as np

from src.models import ModuleSignal
from src.utils.db import fetch_all, fetch_one
from src.utils.logger import get_logger

logger = get_logger("indicators.fund_flow")


def get_fund_flow_data(symbol: str, limit: int = 30) -> list[dict]:
    """从数据库获取资金流向历史数据"""
    return fetch_all(
        """
        SELECT * FROM fund_flow
        WHERE symbol = %s
        ORDER BY timestamp DESC
        LIMIT %s
        """,
        (symbol, limit),
    )


def score_funding_rate(current: float, history: list[float]) -> tuple[float, dict]:
    """
    资金费率评分。
    正值 = 多头付费 = 市场偏多（过高时警惕过热）
    负值 = 空头付费 = 市场偏空
    """
    signals = {"funding_rate": current}

    if abs(current) < 0.0001:
        return 0, {**signals, "status": "neutral"}

    # 极端资金费率
    if current > 0.05:  # >0.05% 极度过热
        return -60, {**signals, "status": "extremely_overheated"}
    elif current > 0.01:  # >0.01% 偏多但过热
        return -30, {**signals, "status": "overheated"}
    elif current > 0:
        return 15, {**signals, "status": "bullish"}
    elif current > -0.01:
        return -15, {**signals, "status": "bearish"}
    else:
        return 30, {**signals, "status": "extremely_bearish_reversal"}  # 极度恐慌可能反转


def score_open_interest(current: float, history: list[float]) -> tuple[float, dict]:
    """
    未平仓合约评分。
    OI 上升 + 价格上涨 = 趋势健康
    OI 上升 + 价格下跌 = 空头主导
    """
    signals = {"open_interest": current}

    if not history or len(history) < 2:
        return 0, signals

    avg = np.mean(history[-10:]) if len(history) >= 10 else np.mean(history)
    if avg == 0:
        return 0, signals

    change_pct = (current - avg) / avg

    signals["oi_change_pct"] = round(change_pct * 100, 2)

    if change_pct > 0.1:
        return 20, {**signals, "status": "rising_fast"}
    elif change_pct > 0:
        return 10, {**signals, "status": "rising"}
    elif change_pct > -0.1:
        return -10, {**signals, "status": "declining"}
    else:
        return -20, {**signals, "status": "declining_fast"}


def score_long_short_ratio(ratio: float) -> tuple[float, dict]:
    """
    多空比评分。
    极端偏多 (>2.0) → 小心轧空反转
    极端偏空 (<0.5) → 可能空头挤压
    """
    signals = {"long_short_ratio": ratio}

    if ratio == 0:
        return 0, signals

    if ratio > 2.5:
        return -50, {**signals, "status": "extreme_long_crowded"}
    elif ratio > 2.0:
        return -30, {**signals, "status": "long_crowded"}
    elif ratio > 1.2:
        return 10, {**signals, "status": "mild_bullish"}
    elif ratio > 0.8:
        return 0, {**signals, "status": "balanced"}
    elif ratio > 0.5:
        return -10, {**signals, "status": "mild_bearish"}
    else:
        return 30, {**signals, "status": "extreme_short_squeeze_potential"}


def score_net_flow(net_flow: float, history: list[float]) -> tuple[float, dict]:
    """
    交易所净流入评分。
    大量流入 → 抛压预期（利空）
    大量流出 → 囤币意愿（利好）
    """
    signals = {"net_flow": net_flow}

    if not history:
        return 0, signals

    avg = np.mean(history[-30:]) if len(history) >= 30 else np.mean(history)
    std = np.std(history[-30:]) if len(history) >= 30 else np.std(history)

    if std == 0:
        return 0, signals

    z_score = (net_flow - avg) / std
    signals["z_score"] = round(z_score, 2)

    if z_score > 2:
        return -40, {**signals, "status": "heavy_inflow"}
    elif z_score > 1:
        return -20, {**signals, "status": "inflow"}
    elif z_score < -2:
        return 40, {**signals, "status": "heavy_outflow"}
    elif z_score < -1:
        return 20, {**signals, "status": "outflow"}
    else:
        return 0, {**signals, "status": "normal"}


def calculate_fund_flow_signal(symbol: str) -> ModuleSignal:
    """计算资金流向综合评分"""
    data = get_fund_flow_data(symbol, limit=30)

    if not data:
        logger.warning("无资金流向数据: symbol=%s", symbol)
        return ModuleSignal(score=0, confidence=0.1, signals={"error": "no_data"})

    latest = data[0]
    funding_rates = [float(d["funding_rate"]) for d in data]
    oi_history = [float(d["open_interest"]) for d in data]
    net_flows = [float(d["net_flow"]) for d in data]

    # 各子维度评分
    fr_score, fr_signals = score_funding_rate(float(latest["funding_rate"]), funding_rates)
    oi_score, oi_signals = score_open_interest(float(latest["open_interest"]), oi_history)
    lsr_score, lsr_signals = score_long_short_ratio(float(latest["long_short_ratio"]))
    nf_score, nf_signals = score_net_flow(float(latest["net_flow"]), net_flows)

    # 加权总分
    total_score = fr_score * 0.30 + oi_score * 0.25 + lsr_score * 0.25 + nf_score * 0.20

    all_signals = {
        "funding_rate": fr_signals,
        "open_interest": oi_signals,
        "long_short_ratio": lsr_signals,
        "net_flow": nf_signals,
    }

    # 置信度：有越多数据源则越高
    data_sources = sum([
        1 if float(latest["funding_rate"]) != 0 else 0,
        1 if float(latest["open_interest"]) != 0 else 0,
        1 if float(latest["long_short_ratio"]) != 0 else 0,
        1 if float(latest["net_flow"]) != 0 else 0,
    ])
    confidence = data_sources / 4.0

    signal = ModuleSignal(score=total_score, confidence=confidence, signals=all_signals)

    logger.info(
        "资金流向评分: symbol=%s, score=%.2f, confidence=%.2f",
        symbol, signal.score, signal.confidence,
    )
    return signal
