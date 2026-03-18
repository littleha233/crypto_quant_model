"""
执行层单元测试 - 持仓管理、订单执行、通知
"""
import pytest
from src.models import Order, Side, TradeSignal, Action


class TestPortfolio:
    """持仓管理测试"""

    def test_initial_state(self):
        from src.execution.portfolio import Portfolio
        p = Portfolio(initial_capital=100000)
        assert p.cash == 100000
        assert p.total_value == 100000
        assert len(p.positions) == 0

    def test_open_position(self):
        from src.execution.portfolio import Portfolio
        p = Portfolio(initial_capital=100000)
        p.open_position("BTC/USDT", price=50000, quantity=1)
        assert p.cash == 50000
        assert "BTC/USDT" in p.positions
        assert p.positions["BTC/USDT"].quantity == 1
        assert p.total_value == 100000  # 价格没变

    def test_close_position(self):
        from src.execution.portfolio import Portfolio
        p = Portfolio(initial_capital=100000)
        p.open_position("BTC/USDT", price=50000, quantity=1)
        pnl = p.close_position("BTC/USDT", price=55000)
        assert pnl == 5000
        assert p.cash == 105000
        assert "BTC/USDT" not in p.positions

    def test_partial_close(self):
        from src.execution.portfolio import Portfolio
        p = Portfolio(initial_capital=100000)
        p.open_position("BTC/USDT", price=50000, quantity=2)
        pnl = p.close_position("BTC/USDT", price=55000, quantity=1)
        assert pnl == 5000
        assert p.positions["BTC/USDT"].quantity == 1

    def test_add_to_position(self):
        from src.execution.portfolio import Portfolio
        p = Portfolio(initial_capital=200000)
        p.open_position("BTC/USDT", price=50000, quantity=1)
        p.open_position("BTC/USDT", price=60000, quantity=1)
        # 均价 = (50000 + 60000) / 2 = 55000
        assert p.positions["BTC/USDT"].quantity == 2
        assert p.positions["BTC/USDT"].entry_price == 55000

    def test_update_prices(self):
        from src.execution.portfolio import Portfolio
        p = Portfolio(initial_capital=100000)
        p.open_position("BTC/USDT", price=50000, quantity=1)
        p.update_prices({"BTC/USDT": 55000})
        pos = p.positions["BTC/USDT"]
        assert pos.current_price == 55000
        assert pos.unrealized_pnl == 5000
        assert pos.highest_price == 55000

    def test_daily_pnl(self):
        from src.execution.portfolio import Portfolio
        p = Portfolio(initial_capital=100000)
        p.open_position("BTC/USDT", price=50000, quantity=1)
        p.update_prices({"BTC/USDT": 52000})
        assert p.daily_pnl == 2000
        assert abs(p.daily_pnl_pct - 2.0) < 0.01

    def test_insufficient_funds(self):
        from src.execution.portfolio import Portfolio
        p = Portfolio(initial_capital=1000)
        result = p.open_position("BTC/USDT", price=50000, quantity=1)
        assert result is False


class TestNotifier:
    """通知模块测试"""

    def test_format_signal_message(self):
        from src.execution.notifier import format_signal_message
        signal = TradeSignal(
            symbol="BTC/USDT", total_score=65,
            technical_score=50, fund_flow_score=40,
            on_chain_score=30, news_score=45,
            action=Action.BUY, suggested_position=0.5, details={},
        )
        msg = format_signal_message(signal)
        assert "BTC/USDT" in msg
        assert "BUY" in msg
        assert "+65.0" in msg
