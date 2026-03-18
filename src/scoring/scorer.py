"""
综合评分引擎 - 将四大模块的信号加权汇总
"""
from typing import Optional

from src.models import ModuleSignal, TradeSignal, Action
from src.utils.config import get_scoring_weights
from src.utils.logger import get_logger

logger = get_logger("scoring.scorer")


def determine_action(score: float) -> tuple[Action, Optional[tuple[float, float]]]:
    """根据总分确定交易动作和仓位范围"""
    action_map = get_scoring_weights().get("score_action_map", [])

    for entry in action_map:
        if entry["min"] <= score <= entry["max"]:
            action = Action(entry["action"])
            position_range = tuple(entry["position_range"]) if entry.get("position_range") else None
            return action, position_range

    return Action.HOLD, None


def calculate_composite_score(
    symbol: str,
    technical: Optional[ModuleSignal] = None,
    fund_flow: Optional[ModuleSignal] = None,
    on_chain: Optional[ModuleSignal] = None,
    news_ai: Optional[ModuleSignal] = None,
) -> TradeSignal:
    """
    综合评分：将四大模块的 ModuleSignal 加权汇总为 TradeSignal。
    """
    weights_config = get_scoring_weights()
    weights = weights_config.get("weights", {})

    # 各模块分数和权重
    modules = {
        "technical": (technical, weights.get("technical", 0.30)),
        "fund_flow": (fund_flow, weights.get("fund_flow", 0.25)),
        "on_chain": (on_chain, weights.get("on_chain", 0.20)),
        "news_ai": (news_ai, weights.get("news_ai", 0.25)),
    }

    total_score = 0
    total_weight = 0
    details = {}

    for name, (signal, weight) in modules.items():
        if signal is None:
            details[name] = {"score": 0, "confidence": 0, "status": "unavailable"}
            continue

        # 置信度加权：低置信度的信号影响力降低
        effective_weight = weight * signal.confidence
        total_score += signal.score * effective_weight
        total_weight += effective_weight

        details[name] = {
            "score": round(signal.score, 2),
            "confidence": round(signal.confidence, 2),
            "weight": round(effective_weight, 4),
            "signals": signal.signals,
        }

    # 归一化
    final_score = total_score / total_weight if total_weight > 0 else 0

    # 确定交易动作
    action, position_range = determine_action(final_score)
    suggested_position = 0.0
    if position_range:
        # 在区间内线性插值
        range_min, range_max = position_range
        suggested_position = (range_min + range_max) / 2

    trade_signal = TradeSignal(
        symbol=symbol,
        total_score=round(final_score, 2),
        technical_score=round(technical.score, 2) if technical else 0,
        fund_flow_score=round(fund_flow.score, 2) if fund_flow else 0,
        on_chain_score=round(on_chain.score, 2) if on_chain else 0,
        news_score=round(news_ai.score, 2) if news_ai else 0,
        action=action,
        suggested_position=round(suggested_position, 2),
        details=details,
    )

    logger.info(
        "综合评分: symbol=%s, score=%.2f, action=%s, position=%.2f",
        symbol, final_score, action.value, suggested_position,
    )

    return trade_signal
