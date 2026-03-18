"""
仓位计算模块 - 根据信号和风控规则计算最优仓位
"""
from src.models import TradeSignal, Action
from src.utils.config import get_risk_params, get_symbols
from src.utils.logger import get_logger

logger = get_logger("risk.position_sizer")


def calculate_position_size(
    signal: TradeSignal,
    total_capital: float,
    current_positions: dict[str, float] = None,
) -> dict:
    """
    计算建议仓位大小。
    返回: {quantity, capital_to_use, reason}
    """
    if current_positions is None:
        current_positions = {}

    params = get_risk_params().get("position", {})
    max_single = params.get("max_single_position", 0.20)
    max_exposure = params.get("max_total_exposure", 0.80)

    # 检查交易对特殊风控参数
    symbols_config = get_symbols().get("symbols", [])
    for sym in symbols_config:
        if sym["symbol"] == signal.symbol:
            override = sym.get("risk_override", {})
            if "max_single_position" in override:
                max_single = override["max_single_position"]
            break

    # 当前总仓位
    current_total_exposure = sum(current_positions.values()) / total_capital if total_capital > 0 else 0
    current_symbol_exposure = current_positions.get(signal.symbol, 0) / total_capital if total_capital > 0 else 0

    result = {
        "symbol": signal.symbol,
        "action": signal.action.value,
        "capital_to_use": 0,
        "reason": "",
    }

    # 不交易的动作
    if signal.action == Action.HOLD:
        result["reason"] = "HOLD: 维持现有仓位"
        return result

    # 买入逻辑
    if signal.action in (Action.STRONG_BUY, Action.BUY, Action.LIGHT_BUY):
        # 检查总仓位上限
        available_exposure = max_exposure - current_total_exposure
        if available_exposure <= 0:
            result["reason"] = "总仓位已达上限 (%.0f%%)" % (current_total_exposure * 100)
            return result

        # 检查单币种上限
        available_single = max_single - current_symbol_exposure
        if available_single <= 0:
            result["reason"] = "%s 仓位已达上限 (%.0f%%)" % (signal.symbol, current_symbol_exposure * 100)
            return result

        # 建议仓位 = min(信号建议, 单币上限剩余, 总仓位剩余)
        target_ratio = min(signal.suggested_position, available_single, available_exposure)
        result["capital_to_use"] = total_capital * target_ratio
        result["reason"] = "买入 %.0f%% 资金" % (target_ratio * 100)

    # 卖出逻辑
    elif signal.action in (Action.SELL, Action.STRONG_SELL, Action.CLOSE_ALL):
        current_value = current_positions.get(signal.symbol, 0)
        if current_value <= 0:
            result["reason"] = "无持仓可卖出"
            return result

        if signal.action == Action.CLOSE_ALL:
            result["capital_to_use"] = -current_value  # 负值表示卖出
            result["reason"] = "清仓"
        elif signal.action == Action.STRONG_SELL:
            result["capital_to_use"] = -current_value * 0.8
            result["reason"] = "减仓 80%"
        else:
            result["capital_to_use"] = -current_value * 0.5
            result["reason"] = "减仓 50%"

    logger.info(
        "仓位计算: symbol=%s, action=%s, capital=%.2f, reason=%s",
        signal.symbol, signal.action.value, result["capital_to_use"], result["reason"],
    )
    return result


def calculate_pyramid_size(
    entry_price: float,
    current_price: float,
    planned_capital: float,
) -> float:
    """
    金字塔加仓计算。
    仅在盈利时允许加仓。
    """
    params = get_risk_params().get("pyramid", {})

    if current_price <= entry_price:
        logger.info("当前价格未盈利，不允许加仓")
        return 0

    pnl_pct = (current_price - entry_price) / entry_price * 100

    if pnl_pct >= 10:
        ratio = params.get("add_at_profit_10pct", 0.30)
    elif pnl_pct >= 5:
        ratio = params.get("add_at_profit_5pct", 0.30)
    else:
        return 0  # 未到加仓阈值

    add_capital = planned_capital * ratio
    logger.info(
        "金字塔加仓: pnl=%.2f%%, ratio=%.0f%%, capital=%.2f",
        pnl_pct, ratio * 100, add_capital,
    )
    return add_capital
