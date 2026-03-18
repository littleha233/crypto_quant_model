"""
统一数据模型 - 所有模块的输入输出标准化
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class Action(str, Enum):
    STRONG_BUY = "STRONG_BUY"
    BUY = "BUY"
    LIGHT_BUY = "LIGHT_BUY"
    HOLD = "HOLD"
    SELL = "SELL"
    STRONG_SELL = "STRONG_SELL"
    CLOSE_ALL = "CLOSE_ALL"


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class TradeStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    STOPPED = "STOPPED"


class Timeframe(str, Enum):
    IMMEDIATE = "immediate"
    SHORT_TERM = "short_term"
    MEDIUM_TERM = "medium_term"
    LONG_TERM = "long_term"


@dataclass
class ModuleSignal:
    """所有分析模块的统一输出格式"""
    score: float              # -100 到 +100
    confidence: float         # 0.0 到 1.0
    signals: dict             # 具体触发的子信号
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self):
        self.score = max(-100.0, min(100.0, self.score))
        self.confidence = max(0.0, min(1.0, self.confidence))


@dataclass
class TradeSignal:
    """交易信号"""
    symbol: str
    total_score: float
    technical_score: float
    fund_flow_score: float
    on_chain_score: float
    news_score: float
    action: Action
    suggested_position: float   # 0.0 到 1.0
    details: dict
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class NewsEvent:
    """新闻事件"""
    event_text: str
    source: str
    event_time: datetime
    impact_score: int = 0       # -100 到 +100
    confidence: float = 0.0
    timeframe: str = "short_term"
    category: str = ""
    affected_assets: list[str] = field(default_factory=list)
    reasoning: str = ""


@dataclass
class Order:
    """交易订单"""
    symbol: str
    side: Side
    price: float
    quantity: float
    stop_loss_price: Optional[float] = None
    take_profit_prices: Optional[list[float]] = None
    signal_id: Optional[int] = None


@dataclass
class Position:
    """持仓信息"""
    symbol: str
    side: Side
    entry_price: float
    quantity: float
    current_price: float = 0.0
    highest_price: float = 0.0
    unrealized_pnl: float = 0.0
    unrealized_pnl_pct: float = 0.0
    stop_loss_price: float = 0.0
    take_profit_levels: list[tuple[float, float]] = field(default_factory=list)
    opened_at: Optional[datetime] = None
