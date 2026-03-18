"""
动态权重调整模块
根据市场状态自动调整四大维度的评分权重
"""
from typing import Optional

from src.models import ModuleSignal
from src.utils.config import get_scoring_weights
from src.utils.logger import get_logger

logger = get_logger("scoring.weight_adjuster")


def detect_market_regime(
    technical: Optional[ModuleSignal] = None,
    news: Optional[ModuleSignal] = None,
    volatility_pct: float = 0,
) -> str:
    """
    检测当前市场状态。
    返回: 'normal', 'major_event', 'high_volatility', 'sideways'
    """
    # 重大事件：新闻评分置信度高且分数极端
    if news and news.confidence > 0.8 and abs(news.score) > 60:
        logger.info("市场状态: major_event (news_score=%.1f)", news.score)
        return "major_event"

    # 高波动：日波动率 > 5%
    if volatility_pct > 5:
        logger.info("市场状态: high_volatility (volatility=%.1f%%)", volatility_pct)
        return "high_volatility"

    # 横盘：技术指标分数接近零且 ADX 较低
    if technical and abs(technical.score) < 10:
        adx = technical.signals.get("trend", {}).get("adx_trend", "")
        if adx == "weak":
            logger.info("市场状态: sideways")
            return "sideways"

    return "normal"


def get_adjusted_weights(regime: str) -> dict:
    """根据市场状态返回调整后的权重"""
    config = get_scoring_weights()
    regimes = config.get("market_regimes", {})

    if regime in regimes:
        weights = regimes[regime]
        logger.info("使用动态权重: regime=%s, weights=%s", regime, weights)
        return weights

    # 默认权重
    return config.get("weights", {
        "technical": 0.30,
        "fund_flow": 0.25,
        "on_chain": 0.20,
        "news_ai": 0.25,
    })
