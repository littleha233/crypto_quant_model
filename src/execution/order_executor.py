"""
订单执行模块 - 通过交易所 API 下单
"""
import json
from typing import Optional

from src.data.kline_fetcher import get_exchange
from src.models import Order, Side
from src.risk.risk_manager import RiskGuard
from src.execution.portfolio import Portfolio
from src.utils.db import execute
from src.utils.logger import get_logger

logger = get_logger("execution.order")

_risk_guard = RiskGuard()


def execute_order(order: Order, portfolio: Portfolio, dry_run: bool = True) -> dict:
    """
    执行订单。
    dry_run=True 时仅模拟，不实际下单。
    """
    # 风控审批
    approved, reason = _risk_guard.approve_order(order, portfolio.to_dict())
    if not approved:
        return {"success": False, "reason": reason}

    result = {
        "success": False,
        "order_id": None,
        "filled_price": order.price,
        "filled_quantity": order.quantity,
        "reason": "",
    }

    if dry_run:
        # 模拟执行
        if order.side == Side.BUY:
            success = portfolio.open_position(order.symbol, order.price, order.quantity)
        else:
            # 卖出前校验持仓是否存在
            if order.symbol not in portfolio.positions:
                result["reason"] = f"无持仓: {order.symbol}"
                return result
            pnl = portfolio.close_position(order.symbol, order.price, order.quantity)
            success = True
            result["pnl"] = pnl

        result["success"] = success
        result["reason"] = "dry_run"
        result["order_id"] = "DRY_RUN"

    else:
        # 实盘执行
        try:
            exchange = get_exchange()
            if order.side == Side.BUY:
                ex_order = exchange.create_market_buy_order(order.symbol, order.quantity)
            else:
                ex_order = exchange.create_market_sell_order(order.symbol, order.quantity)

            result["success"] = True
            result["order_id"] = ex_order.get("id")
            result["filled_price"] = float(ex_order.get("average", order.price))
            result["filled_quantity"] = float(ex_order.get("filled", order.quantity))
            result["reason"] = "executed"

            # 更新 portfolio
            if order.side == Side.BUY:
                portfolio.open_position(order.symbol, result["filled_price"], result["filled_quantity"])
            else:
                portfolio.close_position(order.symbol, result["filled_price"], result["filled_quantity"])

        except Exception as e:
            result["reason"] = str(e)
            logger.error("订单执行失败: %s", e)

    # 记录交易
    _save_trade(order, result)

    logger.info(
        "订单执行: symbol=%s, side=%s, price=%.2f, qty=%.4f, success=%s, reason=%s",
        order.symbol, order.side.value, result["filled_price"],
        result["filled_quantity"], result["success"], result["reason"],
    )
    return result


def _save_trade(order: Order, result: dict):
    """保存交易记录"""
    if not result["success"]:
        return

    execute(
        """
        INSERT INTO trades (symbol, side, price, quantity, signal_id, stop_loss_price, take_profit_prices, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            order.symbol, order.side.value,
            result["filled_price"], result["filled_quantity"],
            order.signal_id, order.stop_loss_price or 0,
            json.dumps(order.take_profit_prices or [], ensure_ascii=False),
            "OPEN" if order.side == Side.BUY else "CLOSED",
        ),
    )
