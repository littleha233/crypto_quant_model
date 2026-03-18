"""
风控引擎（最高优先级守卫层）
所有交易指令必须经过 RiskGuard 审批，任何信号都不能绕过。
"""
from datetime import datetime
from typing import Optional

from src.models import Order, Position, Side
from src.risk.stop_loss import should_stop_loss
from src.risk.take_profit import check_take_profit
from src.utils.config import get_risk_params
from src.utils.db import fetch_one
from src.utils.logger import get_logger
from src.utils.redis_client import cache_get, cache_set
from src.utils.time_utils import now_utc

logger = get_logger("risk.manager")


class RiskGuard:
    """
    风控守卫 - 不可绕过的安全层。
    所有交易操作必须通过此类审批。
    """

    def __init__(self):
        self.params = get_risk_params()

    def approve_order(self, order: Order, portfolio: dict) -> tuple[bool, str]:
        """
        审批订单。
        portfolio: {"total_value": float, "cash": float, "positions": {symbol: Position}, "daily_pnl_pct": float}
        返回: (是否批准, 原因)
        """
        checks = [
            self._check_daily_loss_limit(portfolio),
            self._check_cooldown(order.symbol),
            self._check_max_position(order, portfolio),
            self._check_max_exposure(order, portfolio),
            self._check_consecutive_losses(),
        ]

        for approved, reason in checks:
            if not approved:
                logger.warning("订单被拒绝: symbol=%s, reason=%s", order.symbol, reason)
                return False, reason

        logger.info("订单已批准: symbol=%s, side=%s, qty=%.4f", order.symbol, order.side.value, order.quantity)
        return True, "approved"

    def _check_daily_loss_limit(self, portfolio: dict) -> tuple[bool, str]:
        """检查当日亏损是否超限"""
        max_daily_loss = self.params.get("position", {}).get("max_daily_loss_pct", 5.0)
        daily_pnl = portfolio.get("daily_pnl_pct", 0)

        if daily_pnl <= -max_daily_loss:
            return False, f"当日亏损已达 {daily_pnl:.2f}%，超过上限 {max_daily_loss}%，暂停交易"
        return True, ""

    def _check_cooldown(self, symbol: str) -> tuple[bool, str]:
        """检查止损后冷静期"""
        cooldown_key = f"risk:cooldown:{symbol}"
        cooldown_until = cache_get(cooldown_key)

        if cooldown_until:
            return False, f"冷静期中，解除时间: {cooldown_until}"
        return True, ""

    def _check_max_position(self, order: Order, portfolio: dict) -> tuple[bool, str]:
        """检查单币种仓位上限"""
        if order.side == Side.SELL:
            return True, ""

        max_single = self.params.get("position", {}).get("max_single_position", 0.20)
        total_value = portfolio.get("total_value", 0)
        if total_value == 0:
            return True, ""

        positions = portfolio.get("positions", {})
        current_position_value = 0
        if order.symbol in positions:
            pos = positions[order.symbol]
            current_position_value = pos.current_price * pos.quantity

        new_value = current_position_value + order.price * order.quantity
        new_ratio = new_value / total_value

        if new_ratio > max_single:
            return False, f"{order.symbol} 仓位将达 {new_ratio:.0%}，超过上限 {max_single:.0%}"
        return True, ""

    def _check_max_exposure(self, order: Order, portfolio: dict) -> tuple[bool, str]:
        """检查总仓位上限"""
        if order.side == Side.SELL:
            return True, ""

        max_exposure = self.params.get("position", {}).get("max_total_exposure", 0.80)
        total_value = portfolio.get("total_value", 0)
        cash = portfolio.get("cash", 0)
        if total_value == 0:
            return True, ""

        current_exposure = (total_value - cash) / total_value
        add_exposure = (order.price * order.quantity) / total_value
        new_exposure = current_exposure + add_exposure

        if new_exposure > max_exposure:
            return False, f"总仓位将达 {new_exposure:.0%}，超过上限 {max_exposure:.0%}"
        return True, ""

    def _check_consecutive_losses(self) -> tuple[bool, str]:
        """检查连续亏损次数"""
        max_consecutive = self.params.get("emergency", {}).get("max_consecutive_losses", 3)

        count_key = "risk:consecutive_losses"
        count = cache_get(count_key)
        if count and int(count) >= max_consecutive:
            return False, f"连续亏损 {count} 次，已达上限 {max_consecutive}，暂停自动交易"
        return True, ""

    def trigger_cooldown(self, symbol: str, reason: str = "stop_loss"):
        """触发冷静期"""
        cooldown_config = self.params.get("cooldown", {})
        if reason == "stop_loss":
            hours = cooldown_config.get("after_stop_loss_hours", 4)
        else:
            hours = cooldown_config.get("after_daily_limit_hours", 24)

        cooldown_key = f"risk:cooldown:{symbol}"
        cache_set(cooldown_key, str(now_utc()), ttl=int(hours * 3600))
        logger.warning("触发冷静期: symbol=%s, hours=%d, reason=%s", symbol, hours, reason)

    def record_loss(self):
        """记录一次亏损（连续亏损计数器）"""
        count_key = "risk:consecutive_losses"
        count = cache_get(count_key)
        new_count = (int(count) + 1) if count else 1
        cache_set(count_key, str(new_count), ttl=86400)  # 24 小时后重置

    def reset_loss_count(self):
        """重置连续亏损计数（盈利后调用）"""
        from src.utils.redis_client import cache_delete
        cache_delete("risk:consecutive_losses")

    def check_positions(self, positions: dict[str, Position], atr_map: dict[str, float] = None) -> list[dict]:
        """
        检查所有持仓的止盈止损状态。
        返回需要执行的操作列表。
        """
        if atr_map is None:
            atr_map = {}

        actions = []

        for symbol, position in positions.items():
            # 更新最高价
            if position.current_price > position.highest_price:
                position.highest_price = position.current_price

            # 止损检查
            atr = atr_map.get(symbol, 0)
            stop, reason = should_stop_loss(position, current_atr=atr)
            if stop:
                actions.append({
                    "type": "stop_loss",
                    "symbol": symbol,
                    "reason": reason,
                    "position": position,
                })
                continue

            # 止盈检查
            tp_actions = check_take_profit(position)
            for tp in tp_actions:
                actions.append({
                    "type": "take_profit",
                    "symbol": symbol,
                    **tp,
                })

        return actions
