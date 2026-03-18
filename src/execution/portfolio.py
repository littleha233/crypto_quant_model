"""
持仓管理模块 - 跟踪所有持仓和账户状态
"""
import json
from datetime import date, datetime
from typing import Optional

from src.models import Position, Side
from src.utils.db import execute, fetch_one, fetch_all
from src.utils.logger import get_logger

logger = get_logger("execution.portfolio")


class Portfolio:
    """投资组合管理"""

    def __init__(self, initial_capital: float = 10000):
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.positions: dict[str, Position] = {}
        self.daily_start_value = initial_capital

    @property
    def total_value(self) -> float:
        position_value = sum(
            p.current_price * p.quantity for p in self.positions.values()
        )
        return self.cash + position_value

    @property
    def daily_pnl(self) -> float:
        return self.total_value - self.daily_start_value

    @property
    def daily_pnl_pct(self) -> float:
        if self.daily_start_value == 0:
            return 0
        return self.daily_pnl / self.daily_start_value * 100

    def to_dict(self) -> dict:
        return {
            "total_value": self.total_value,
            "cash": self.cash,
            "positions": self.positions,
            "daily_pnl_pct": self.daily_pnl_pct,
        }

    def open_position(self, symbol: str, price: float, quantity: float):
        """开仓"""
        cost = price * quantity
        if cost > self.cash:
            logger.warning("资金不足: need=%.2f, cash=%.2f", cost, self.cash)
            return False

        self.cash -= cost

        if symbol in self.positions:
            # 加仓：更新均价
            pos = self.positions[symbol]
            total_qty = pos.quantity + quantity
            avg_price = (pos.entry_price * pos.quantity + price * quantity) / total_qty
            pos.entry_price = avg_price
            pos.quantity = total_qty
            pos.current_price = price
            if price > pos.highest_price:
                pos.highest_price = price
        else:
            self.positions[symbol] = Position(
                symbol=symbol,
                side=Side.BUY,
                entry_price=price,
                quantity=quantity,
                current_price=price,
                highest_price=price,
                opened_at=datetime.now(),
            )

        logger.info("开仓: symbol=%s, price=%.2f, qty=%.4f, cash=%.2f", symbol, price, quantity, self.cash)
        return True

    def close_position(self, symbol: str, price: float, quantity: Optional[float] = None) -> float:
        """平仓（全部或部分）"""
        if symbol not in self.positions:
            logger.warning("无此持仓: %s", symbol)
            return 0

        pos = self.positions[symbol]
        close_qty = quantity if quantity else pos.quantity

        if close_qty > pos.quantity:
            close_qty = pos.quantity

        proceeds = price * close_qty
        self.cash += proceeds

        pnl = (price - pos.entry_price) * close_qty
        pnl_pct = (price - pos.entry_price) / pos.entry_price * 100

        pos.quantity -= close_qty
        if pos.quantity <= 0.00000001:  # 浮点精度
            del self.positions[symbol]

        logger.info(
            "平仓: symbol=%s, price=%.2f, qty=%.4f, pnl=%.2f (%.2f%%), cash=%.2f",
            symbol, price, close_qty, pnl, pnl_pct, self.cash,
        )
        return pnl

    def update_prices(self, prices: dict[str, float]):
        """更新所有持仓的当前价格"""
        for symbol, price in prices.items():
            if symbol in self.positions:
                pos = self.positions[symbol]
                pos.current_price = price
                if price > pos.highest_price:
                    pos.highest_price = price
                pos.unrealized_pnl = (price - pos.entry_price) * pos.quantity
                pos.unrealized_pnl_pct = (price - pos.entry_price) / pos.entry_price * 100

    def save_snapshot(self):
        """保存每日快照"""
        positions_data = {
            s: {
                "entry_price": p.entry_price,
                "quantity": p.quantity,
                "current_price": p.current_price,
                "unrealized_pnl": p.unrealized_pnl,
            }
            for s, p in self.positions.items()
        }

        execute(
            """
            INSERT INTO portfolio_snapshot (snapshot_date, total_value, cash, positions, daily_pnl, daily_pnl_pct)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                total_value = VALUES(total_value),
                cash = VALUES(cash),
                positions = VALUES(positions),
                daily_pnl = VALUES(daily_pnl),
                daily_pnl_pct = VALUES(daily_pnl_pct)
            """,
            (
                date.today(), self.total_value, self.cash,
                json.dumps(positions_data, ensure_ascii=False),
                self.daily_pnl, self.daily_pnl_pct,
            ),
        )
        logger.info("投资组合快照已保存: total=%.2f, daily_pnl=%.2f%%", self.total_value, self.daily_pnl_pct)

    def reset_daily(self):
        """每日重置（用于日损统计）"""
        self.daily_start_value = self.total_value

    @classmethod
    def restore(cls, default_capital: float = 10000) -> "Portfolio":
        """
        从数据库恢复投资组合状态。
        优先从最新快照恢复 cash 和 daily 基准值，
        再从 trades 表重建当前未平仓持仓。
        """
        portfolio = cls(initial_capital=default_capital)

        # 1. 从最新快照恢复 cash 和 daily_start_value
        snapshot = fetch_one(
            "SELECT total_value, cash, positions, daily_pnl FROM portfolio_snapshot ORDER BY snapshot_date DESC LIMIT 1"
        )
        if snapshot:
            portfolio.cash = float(snapshot["cash"])
            portfolio.daily_start_value = float(snapshot["total_value"])
            logger.info("从快照恢复: cash=%.2f, daily_start=%.2f", portfolio.cash, portfolio.daily_start_value)

        # 2. 从 trades 表重建未平仓持仓
        open_trades = fetch_all(
            "SELECT symbol, side, price, quantity FROM trades WHERE status = 'OPEN'"
        )
        if open_trades:
            for trade in open_trades:
                symbol = trade["symbol"]
                price = float(trade["price"])
                qty = float(trade["quantity"])
                if symbol in portfolio.positions:
                    pos = portfolio.positions[symbol]
                    total_qty = pos.quantity + qty
                    avg_price = (pos.entry_price * pos.quantity + price * qty) / total_qty
                    pos.entry_price = avg_price
                    pos.quantity = total_qty
                    pos.current_price = price
                else:
                    portfolio.positions[symbol] = Position(
                        symbol=symbol,
                        side=Side.BUY,
                        entry_price=price,
                        quantity=qty,
                        current_price=price,
                        highest_price=price,
                        opened_at=datetime.now(),
                    )
            logger.info("从交易记录恢复 %d 个持仓", len(portfolio.positions))

        return portfolio
