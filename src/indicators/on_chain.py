"""
链上指标模块
将恐惧贪婪指数/MVRV/SOPR/NUPL/NVT 等数据转为标准化评分
"""
import numpy as np

from src.models import ModuleSignal
from src.utils.db import fetch_all
from src.utils.logger import get_logger

logger = get_logger("indicators.on_chain")


def get_onchain_data(symbol: str, limit: int = 30) -> list[dict]:
    """从数据库获取链上数据"""
    return fetch_all(
        """
        SELECT * FROM on_chain
        WHERE symbol = %s
        ORDER BY timestamp DESC
        LIMIT %s
        """,
        (symbol, limit),
    )


def score_fear_greed(value: int) -> tuple[float, dict]:
    """
    恐惧贪婪指数评分 (0-100)。
    反向指标：极度恐惧时买入，极度贪婪时卖出。
    """
    signals = {"fear_greed_index": value}

    if value >= 80:
        return -60, {**signals, "status": "extreme_greed"}
    elif value >= 60:
        return -25, {**signals, "status": "greed"}
    elif value >= 40:
        return 0, {**signals, "status": "neutral"}
    elif value >= 20:
        return 25, {**signals, "status": "fear"}
    else:
        return 60, {**signals, "status": "extreme_fear"}


def score_mvrv(value: float) -> tuple[float, dict]:
    """
    MVRV 比率评分。
    > 3.5 → 历史顶部区域
    < 1.0 → 低估
    """
    signals = {"mvrv": value}

    if value == 0:
        return 0, {**signals, "status": "no_data"}

    if value > 3.5:
        return -80, {**signals, "status": "extremely_overvalued"}
    elif value > 2.5:
        return -40, {**signals, "status": "overvalued"}
    elif value > 1.5:
        return 10, {**signals, "status": "fair_value"}
    elif value > 1.0:
        return 30, {**signals, "status": "undervalued"}
    else:
        return 60, {**signals, "status": "deeply_undervalued"}


def score_sopr(value: float) -> tuple[float, dict]:
    """
    SOPR 评分。
    > 1 → 市场整体盈利
    < 1 → 亏损抛售
    """
    signals = {"sopr": value}

    if value == 0:
        return 0, {**signals, "status": "no_data"}

    if value > 1.05:
        return -20, {**signals, "status": "profit_taking"}
    elif value > 1.0:
        return 10, {**signals, "status": "healthy_profit"}
    elif value > 0.95:
        return -10, {**signals, "status": "slight_loss"}
    else:
        return 30, {**signals, "status": "capitulation"}  # 投降式抛售可能是底部


def score_nupl(value: float) -> tuple[float, dict]:
    """
    NUPL 评分（未实现净利润/损失）。
    > 0.75 → 极度贪婪
    < 0 → 投降
    """
    signals = {"nupl": value}

    if value == 0:
        return 0, {**signals, "status": "no_data"}

    if value > 0.75:
        return -70, {**signals, "status": "euphoria"}
    elif value > 0.5:
        return -30, {**signals, "status": "belief"}
    elif value > 0.25:
        return 10, {**signals, "status": "optimism"}
    elif value > 0:
        return 20, {**signals, "status": "hope"}
    elif value > -0.25:
        return 30, {**signals, "status": "anxiety"}
    else:
        return 60, {**signals, "status": "capitulation"}


def score_nvt(value: float) -> tuple[float, dict]:
    """
    NVT 比率评分（类似 PE）。
    高 NVT → 高估
    低 NVT → 低估
    """
    signals = {"nvt": value}

    if value == 0:
        return 0, {**signals, "status": "no_data"}

    if value > 150:
        return -50, {**signals, "status": "extremely_overvalued"}
    elif value > 90:
        return -20, {**signals, "status": "overvalued"}
    elif value > 30:
        return 10, {**signals, "status": "fair"}
    else:
        return 40, {**signals, "status": "undervalued"}


def calculate_onchain_signal(symbol: str) -> ModuleSignal:
    """计算链上数据综合评分"""
    data = get_onchain_data(symbol, limit=10)

    if not data:
        logger.warning("无链上数据: symbol=%s", symbol)
        return ModuleSignal(score=0, confidence=0.1, signals={"error": "no_data"})

    latest = data[0]

    # 各子维度评分
    fg_score, fg_signals = score_fear_greed(int(latest["fear_greed_index"]))
    mvrv_score, mvrv_signals = score_mvrv(float(latest["mvrv"]))
    sopr_score, sopr_signals = score_sopr(float(latest["sopr"]))
    nupl_score, nupl_signals = score_nupl(float(latest["nupl"]))
    nvt_score, nvt_signals = score_nvt(float(latest["nvt"]))

    # 加权：免费版主要依赖恐惧贪婪指数
    has_paid = any([
        float(latest["mvrv"]) != 0,
        float(latest["sopr"]) != 0,
        float(latest["nupl"]) != 0,
    ])

    if has_paid:
        # 付费数据可用时的权重分配
        total_score = (
            fg_score * 0.20 +
            mvrv_score * 0.25 +
            sopr_score * 0.15 +
            nupl_score * 0.25 +
            nvt_score * 0.15
        )
        confidence = 0.8
    else:
        # 仅恐惧贪婪指数可用
        total_score = fg_score
        confidence = 0.4  # 单一数据源，置信度较低

    all_signals = {
        "fear_greed": fg_signals,
        "mvrv": mvrv_signals,
        "sopr": sopr_signals,
        "nupl": nupl_signals,
        "nvt": nvt_signals,
    }

    signal = ModuleSignal(score=total_score, confidence=confidence, signals=all_signals)

    logger.info(
        "链上指标评分: symbol=%s, score=%.2f, confidence=%.2f, fear_greed=%d",
        symbol, signal.score, signal.confidence, int(latest["fear_greed_index"]),
    )
    return signal
