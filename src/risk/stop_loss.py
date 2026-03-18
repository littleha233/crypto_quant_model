"""
止损逻辑 - 硬止损 + 移动止损 + ATR 动态止损
"""
from src.models import Position
from src.utils.config import get_risk_params
from src.utils.logger import get_logger

logger = get_logger("risk.stop_loss")


def calculate_stop_loss_price(
    entry_price: float,
    current_atr: float = 0,
) -> dict:
    """
    计算止损价格（取最严格的）。
    返回各类止损价格。
    """
    params = get_risk_params().get("stop_loss", {})

    hard_stop_pct = params.get("hard_stop_pct", 8.0) / 100
    atr_multiplier = params.get("atr_multiplier", 2.0)

    result = {
        "hard_stop": entry_price * (1 - hard_stop_pct),
    }

    if current_atr > 0:
        result["atr_stop"] = entry_price - atr_multiplier * current_atr

    # 取最高的止损价（最严格的）
    result["effective_stop"] = max(result.values())

    return result


def check_hard_stop_loss(position: Position) -> bool:
    """检查是否触发硬止损"""
    params = get_risk_params().get("stop_loss", {})
    hard_stop_pct = params.get("hard_stop_pct", 8.0)

    if position.entry_price == 0:
        return False

    pnl_pct = (position.current_price - position.entry_price) / position.entry_price * 100

    if pnl_pct <= -hard_stop_pct:
        logger.warning(
            "触发硬止损: symbol=%s, entry=%.2f, current=%.2f, pnl=%.2f%%",
            position.symbol, position.entry_price, position.current_price, pnl_pct,
        )
        return True
    return False


def check_trailing_stop(position: Position) -> bool:
    """检查是否触发移动止损"""
    params = get_risk_params().get("stop_loss", {})
    trailing_pct = params.get("trailing_stop_pct", 5.0)

    if position.highest_price == 0:
        return False

    drawdown_pct = (position.highest_price - position.current_price) / position.highest_price * 100

    if drawdown_pct >= trailing_pct:
        logger.warning(
            "触发移动止损: symbol=%s, highest=%.2f, current=%.2f, drawdown=%.2f%%",
            position.symbol, position.highest_price, position.current_price, drawdown_pct,
        )
        return True
    return False


def check_atr_stop(position: Position, current_atr: float) -> bool:
    """检查是否触发 ATR 止损"""
    params = get_risk_params().get("stop_loss", {})
    atr_multiplier = params.get("atr_multiplier", 2.0)

    if current_atr <= 0:
        return False

    atr_stop_price = position.entry_price - atr_multiplier * current_atr

    if position.current_price <= atr_stop_price:
        logger.warning(
            "触发 ATR 止损: symbol=%s, entry=%.2f, current=%.2f, atr_stop=%.2f",
            position.symbol, position.entry_price, position.current_price, atr_stop_price,
        )
        return True
    return False


def should_stop_loss(position: Position, current_atr: float = 0) -> tuple[bool, str]:
    """
    综合止损检查。
    返回 (是否触发, 触发原因)
    """
    if check_hard_stop_loss(position):
        return True, "hard_stop_loss"

    if check_trailing_stop(position):
        return True, "trailing_stop"

    if current_atr > 0 and check_atr_stop(position, current_atr):
        return True, "atr_stop"

    return False, ""
