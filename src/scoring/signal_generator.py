"""
交易信号生成器 - 组织各模块运行并生成最终交易信号
"""
import json
from typing import Optional

from src.models import TradeSignal
from src.indicators.technical import calculate_technical_signal
from src.indicators.fund_flow import calculate_fund_flow_signal
from src.indicators.on_chain import calculate_onchain_signal
from src.ai.sentiment_analyzer import calculate_news_score
from src.scoring.scorer import calculate_composite_score
from src.utils.config import get_enabled_symbols
from src.utils.db import execute
from src.utils.logger import get_logger

logger = get_logger("scoring.signal_generator")


def generate_signal(symbol: str, timeframe: str = "1h") -> Optional[TradeSignal]:
    """为单个交易对生成交易信号"""
    logger.info("开始生成信号: symbol=%s, timeframe=%s", symbol, timeframe)

    # L2: 计算各模块指标
    technical = calculate_technical_signal(symbol, timeframe)
    fund_flow = calculate_fund_flow_signal(symbol)
    on_chain = calculate_onchain_signal(symbol)
    news = calculate_news_score(hours=24, symbol=symbol)

    # L4: 综合评分
    signal = calculate_composite_score(
        symbol=symbol,
        technical=technical,
        fund_flow=fund_flow,
        on_chain=on_chain,
        news_ai=news,
    )

    # 保存到数据库
    save_signal(signal)

    return signal


def save_signal(signal: TradeSignal) -> int:
    """保存交易信号到数据库"""
    sql = """
        INSERT INTO trade_signals (
            symbol, timestamp, total_score, technical_score,
            fund_flow_score, on_chain_score, news_score,
            action, suggested_position, details
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    execute(sql, (
        signal.symbol, signal.timestamp, signal.total_score,
        signal.technical_score, signal.fund_flow_score,
        signal.on_chain_score, signal.news_score,
        signal.action.value, signal.suggested_position,
        json.dumps(signal.details, ensure_ascii=False, default=str),
    ))
    logger.info("信号已保存: symbol=%s, action=%s", signal.symbol, signal.action.value)
    return 1


def generate_all_signals(timeframe: str = "1h") -> list[TradeSignal]:
    """为所有启用交易对生成信号"""
    symbols = get_enabled_symbols()
    signals = []

    for sym_config in symbols:
        symbol = sym_config["symbol"]
        signal = generate_signal(symbol, timeframe)
        if signal:
            signals.append(signal)

    logger.info("全部信号生成完毕: %d 个交易对", len(signals))
    return signals
