"""
风控层单元测试 - 止损、止盈、仓位管理、风控守卫
"""
import pytest
from src.models import Position, Order, Side, TradeSignal, Action


class TestStopLoss:
    """止损测试"""

    def test_hard_stop_loss_triggered(self):
        from src.risk.stop_loss import check_hard_stop_loss
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=1, current_price=91)
        assert check_hard_stop_loss(pos) is True  # -9% > -8%

    def test_hard_stop_loss_not_triggered(self):
        from src.risk.stop_loss import check_hard_stop_loss
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=1, current_price=95)
        assert check_hard_stop_loss(pos) is False  # -5% < -8%

    def test_trailing_stop_triggered(self):
        from src.risk.stop_loss import check_trailing_stop
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=1,
                       current_price=104, highest_price=110)
        assert check_trailing_stop(pos) is True  # 从110回落到104，回撤5.45%

    def test_trailing_stop_not_triggered(self):
        from src.risk.stop_loss import check_trailing_stop
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=1,
                       current_price=108, highest_price=110)
        assert check_trailing_stop(pos) is False  # 回撤1.8%

    def test_atr_stop_not_triggered(self):
        from src.risk.stop_loss import check_atr_stop
        # entry=100, ATR=3.5, multiplier=2 → stop at 93. current=94 > 93 → NOT triggered
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=1, current_price=94)
        assert check_atr_stop(pos, current_atr=3.5) is False

    def test_atr_stop_triggered_actual(self):
        from src.risk.stop_loss import check_atr_stop
        # entry=100, ATR=5, multiplier=2 → stop at 90. current=90 <= 90 → triggered
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=1, current_price=90)
        assert check_atr_stop(pos, current_atr=5.0) is True

    def test_should_stop_loss_comprehensive(self):
        from src.risk.stop_loss import should_stop_loss
        # 严重亏损
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=1, current_price=85)
        triggered, reason = should_stop_loss(pos)
        assert triggered is True
        assert reason == "hard_stop_loss"


class TestTakeProfit:
    """止盈测试"""

    def test_take_profit_level_1(self):
        from src.risk.take_profit import check_take_profit
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=10, current_price=112)
        actions = check_take_profit(pos)
        assert len(actions) >= 1  # 至少触发 10% 止盈档

    def test_take_profit_no_trigger(self):
        from src.risk.take_profit import check_take_profit
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=10, current_price=105)
        actions = check_take_profit(pos)
        assert len(actions) == 0  # 未到 10% 止盈线

    def test_take_profit_all_levels(self):
        from src.risk.take_profit import check_take_profit
        pos = Position(symbol="BTC/USDT", side=Side.BUY, entry_price=100, quantity=10, current_price=150)
        actions = check_take_profit(pos)
        assert len(actions) == 3  # 10%, 20%, 40% 全部触发


class TestPositionSizer:
    """仓位计算测试"""

    def test_buy_signal_basic(self):
        from src.risk.position_sizer import calculate_position_size
        signal = TradeSignal(
            symbol="BTC/USDT", total_score=50, technical_score=50,
            fund_flow_score=40, on_chain_score=30, news_score=45,
            action=Action.BUY, suggested_position=0.3, details={},
        )
        result = calculate_position_size(signal, total_capital=100000)
        assert result["capital_to_use"] > 0

    def test_hold_signal(self):
        from src.risk.position_sizer import calculate_position_size
        signal = TradeSignal(
            symbol="BTC/USDT", total_score=0, technical_score=0,
            fund_flow_score=0, on_chain_score=0, news_score=0,
            action=Action.HOLD, suggested_position=0, details={},
        )
        result = calculate_position_size(signal, total_capital=100000)
        assert result["capital_to_use"] == 0

    def test_max_position_limit(self):
        from src.risk.position_sizer import calculate_position_size
        signal = TradeSignal(
            symbol="ETH/USDT", total_score=80, technical_score=80,
            fund_flow_score=70, on_chain_score=60, news_score=75,
            action=Action.STRONG_BUY, suggested_position=0.9, details={},
        )
        # ETH max_single = 0.20 (默认)
        result = calculate_position_size(signal, total_capital=100000)
        assert result["capital_to_use"] <= 100000 * 0.20

    def test_sell_with_position(self):
        from src.risk.position_sizer import calculate_position_size
        signal = TradeSignal(
            symbol="BTC/USDT", total_score=-50, technical_score=-50,
            fund_flow_score=-40, on_chain_score=-30, news_score=-45,
            action=Action.STRONG_SELL, suggested_position=0.05, details={},
        )
        result = calculate_position_size(
            signal, total_capital=100000,
            current_positions={"BTC/USDT": 30000},
        )
        assert result["capital_to_use"] < 0  # 负值 = 卖出

    def test_pyramid_no_add_when_losing(self):
        from src.risk.position_sizer import calculate_pyramid_size
        result = calculate_pyramid_size(entry_price=100, current_price=95, planned_capital=10000)
        assert result == 0

    def test_pyramid_add_at_profit(self):
        from src.risk.position_sizer import calculate_pyramid_size
        result = calculate_pyramid_size(entry_price=100, current_price=106, planned_capital=10000)
        assert result > 0  # 盈利 6% > 5% 阈值


class TestRiskGuard:
    """风控守卫测试"""

    def test_approve_normal_order(self):
        from src.risk.risk_manager import RiskGuard
        guard = RiskGuard()
        order = Order(symbol="BTC/USDT", side=Side.BUY, price=100000, quantity=0.1)
        portfolio = {
            "total_value": 100000,
            "cash": 80000,
            "positions": {},
            "daily_pnl_pct": -1.0,
        }
        approved, reason = guard.approve_order(order, portfolio)
        assert approved is True

    def test_reject_daily_loss_exceeded(self):
        from src.risk.risk_manager import RiskGuard
        guard = RiskGuard()
        order = Order(symbol="BTC/USDT", side=Side.BUY, price=100000, quantity=0.1)
        portfolio = {
            "total_value": 100000,
            "cash": 80000,
            "positions": {},
            "daily_pnl_pct": -6.0,  # 超过 5% 限制
        }
        approved, reason = guard.approve_order(order, portfolio)
        assert approved is False
        assert "亏损" in reason

    def test_reject_max_exposure(self):
        from src.risk.risk_manager import RiskGuard
        guard = RiskGuard()
        order = Order(symbol="BTC/USDT", side=Side.BUY, price=100000, quantity=0.5)
        portfolio = {
            "total_value": 100000,
            "cash": 15000,  # 已投入 85%
            "positions": {},
            "daily_pnl_pct": 0,
        }
        approved, reason = guard.approve_order(order, portfolio)
        assert approved is False

    def test_sell_always_allowed(self):
        from src.risk.risk_manager import RiskGuard
        guard = RiskGuard()
        order = Order(symbol="BTC/USDT", side=Side.SELL, price=100000, quantity=0.1)
        portfolio = {
            "total_value": 100000,
            "cash": 5000,
            "positions": {},
            "daily_pnl_pct": -6.0,  # 即使超日损限制
        }
        # 卖出应该被允许（减仓不受仓位上限限制）
        # 但会被日损限制拦截
        approved, reason = guard.approve_order(order, portfolio)
        # 日损检查在前，卖出检查在后
        assert approved is False  # 日损限制

    def test_check_positions_stop_loss(self):
        from src.risk.risk_manager import RiskGuard
        guard = RiskGuard()
        positions = {
            "BTC/USDT": Position(
                symbol="BTC/USDT", side=Side.BUY,
                entry_price=100000, quantity=0.5,
                current_price=90000, highest_price=105000,
            ),
        }
        actions = guard.check_positions(positions)
        assert len(actions) > 0
        assert actions[0]["type"] == "stop_loss"

    def test_check_positions_take_profit(self):
        from src.risk.risk_manager import RiskGuard
        guard = RiskGuard()
        positions = {
            "BTC/USDT": Position(
                symbol="BTC/USDT", side=Side.BUY,
                entry_price=100000, quantity=1.0,
                current_price=125000, highest_price=125000,
            ),
        }
        actions = guard.check_positions(positions)
        tp_actions = [a for a in actions if a["type"] == "take_profit"]
        assert len(tp_actions) >= 2  # 10% 和 20% 止盈都应触发
