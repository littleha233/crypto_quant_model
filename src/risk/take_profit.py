"""
分批止盈逻辑 - 解决"早早下船"问题
"""
from src.models import Position
from src.utils.config import get_risk_params
from src.utils.logger import get_logger

logger = get_logger("risk.take_profit")


def get_take_profit_levels() -> list[dict]:
    """获取止盈档位配置"""
    params = get_risk_params().get("take_profit", {})
    levels = params.get("levels", [])
    return [
        {"profit_pct": l["profit_pct"], "sell_ratio": l["sell_ratio"]}
        for l in levels
    ]


def check_take_profit(position: Position) -> list[dict]:
    """
    检查是否触发分批止盈。
    返回应该执行的止盈操作列表。
    """
    if position.entry_price == 0:
        return []

    current_pnl_pct = (position.current_price - position.entry_price) / position.entry_price * 100
    levels = get_take_profit_levels()
    actions = []

    # 已经执行过的止盈档位（通过 level_pct 标识，避免浮点比较问题）
    executed_pcts = set()
    for level_pct, _ in position.take_profit_levels:
        executed_pcts.add(level_pct)

    for level in levels:
        if level["profit_pct"] in executed_pcts:
            continue

        if current_pnl_pct >= level["profit_pct"]:
            sell_qty = position.quantity * level["sell_ratio"]
            target = position.entry_price * (1 + level["profit_pct"] / 100)
            actions.append({
                "type": "take_profit",
                "level_pct": level["profit_pct"],
                "sell_ratio": level["sell_ratio"],
                "sell_quantity": sell_qty,
                "target_price": target,
            })
            logger.info(
                "触发止盈: symbol=%s, level=%.1f%%, sell_ratio=%.0f%%, qty=%.4f",
                position.symbol, level["profit_pct"],
                level["sell_ratio"] * 100, sell_qty,
            )

    return actions
