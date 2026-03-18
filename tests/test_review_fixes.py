"""
Review 修复验证测试 - 覆盖 review_114e5bc.md 中 6 个问题的修复
"""
import json
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime

from src.models import Position, Order, Side


class TestFix1SchedulerRiskCheck:
    """Fix 1: run 模式下风控检查是否被调度"""

    def test_fetch_klines_and_risk_check_calls_risk(self):
        """验证 _fetch_klines_and_risk_check 会调用 run_risk_check"""
        from src.execution.portfolio import Portfolio

        portfolio = Portfolio(initial_capital=100000)
        portfolio.open_position("BTC/USDT", price=50000, quantity=1)

        with patch("main.run_risk_check", return_value=[]) as mock_risk, \
             patch("src.data.kline_fetcher.fetch_all_symbols"), \
             patch("src.data.kline_fetcher.get_latest_prices", return_value={"BTC/USDT": 51000}):
            from main import _fetch_klines_and_risk_check
            _fetch_klines_and_risk_check(portfolio)

            # 有持仓时必须调用风控检查
            mock_risk.assert_called_once_with(portfolio)

    def test_fetch_klines_and_risk_check_updates_prices(self):
        """验证风控检查前会先更新价格"""
        from src.execution.portfolio import Portfolio

        portfolio = Portfolio(initial_capital=100000)
        portfolio.open_position("BTC/USDT", price=50000, quantity=1)

        with patch("main.run_risk_check", return_value=[]), \
             patch("src.data.kline_fetcher.fetch_all_symbols"), \
             patch("src.data.kline_fetcher.get_latest_prices", return_value={"BTC/USDT": 55000}):
            from main import _fetch_klines_and_risk_check
            _fetch_klines_and_risk_check(portfolio)

            assert portfolio.positions["BTC/USDT"].current_price == 55000

    def test_no_risk_check_without_positions(self):
        """无持仓时不执行风控检查"""
        from src.execution.portfolio import Portfolio

        portfolio = Portfolio(initial_capital=100000)

        with patch("main.run_risk_check") as mock_risk, \
             patch("src.data.kline_fetcher.fetch_all_symbols"), \
             patch("src.data.kline_fetcher.get_latest_prices", return_value={}):
            from main import _fetch_klines_and_risk_check
            _fetch_klines_and_risk_check(portfolio)

            mock_risk.assert_not_called()


class TestFix2PortfolioRestore:
    """Fix 2: Portfolio 状态恢复"""

    @patch("src.execution.portfolio.fetch_all")
    @patch("src.execution.portfolio.fetch_one")
    def test_restore_from_snapshot(self, mock_fetch_one, mock_fetch_all):
        """从快照恢复 cash 和 daily_start_value"""
        from src.execution.portfolio import Portfolio

        mock_fetch_one.return_value = {
            "total_value": 12000,
            "cash": 8000,
            "positions": "{}",
            "daily_pnl": 200,
        }
        mock_fetch_all.return_value = []

        p = Portfolio.restore(default_capital=10000)
        assert p.cash == 8000
        assert p.daily_start_value == 12000

    @patch("src.execution.portfolio.fetch_all")
    @patch("src.execution.portfolio.fetch_one")
    def test_restore_with_open_trades(self, mock_fetch_one, mock_fetch_all):
        """从 trades 表恢复未平仓持仓"""
        from src.execution.portfolio import Portfolio

        mock_fetch_one.return_value = {
            "total_value": 10000,
            "cash": 5000,
            "positions": "{}",
            "daily_pnl": 0,
        }
        mock_fetch_all.return_value = [
            {"symbol": "BTC/USDT", "side": "BUY", "price": 50000, "quantity": 0.1},
        ]

        p = Portfolio.restore(default_capital=10000)
        assert "BTC/USDT" in p.positions
        assert p.positions["BTC/USDT"].quantity == 0.1
        assert p.positions["BTC/USDT"].entry_price == 50000

    @patch("src.execution.portfolio.fetch_all")
    @patch("src.execution.portfolio.fetch_one")
    def test_restore_no_snapshot_uses_default(self, mock_fetch_one, mock_fetch_all):
        """无快照时使用默认资金"""
        from src.execution.portfolio import Portfolio

        mock_fetch_one.return_value = None
        mock_fetch_all.return_value = []

        p = Portfolio.restore(default_capital=10000)
        assert p.cash == 10000
        assert len(p.positions) == 0

    @patch("src.execution.portfolio.fetch_all")
    @patch("src.execution.portfolio.fetch_one")
    def test_restore_multiple_trades_same_symbol(self, mock_fetch_one, mock_fetch_all):
        """多次买入同一币种时正确计算均价"""
        from src.execution.portfolio import Portfolio

        mock_fetch_one.return_value = None
        mock_fetch_all.return_value = [
            {"symbol": "BTC/USDT", "side": "BUY", "price": 50000, "quantity": 0.5},
            {"symbol": "BTC/USDT", "side": "BUY", "price": 60000, "quantity": 0.5},
        ]

        p = Portfolio.restore(default_capital=10000)
        assert p.positions["BTC/USDT"].quantity == 1.0
        assert p.positions["BTC/USDT"].entry_price == 55000  # 均价


class TestFix3TakeProfitIdempotency:
    """Fix 3: 分批止盈幂等性"""

    def test_same_level_not_triggered_twice(self):
        """同一止盈档位不会重复触发"""
        from src.risk.take_profit import check_take_profit

        pos = Position(
            symbol="BTC/USDT", side=Side.BUY,
            entry_price=100, quantity=10, current_price=112,
            take_profit_levels=[],
        )
        actions1 = check_take_profit(pos)
        assert len(actions1) >= 1
        assert actions1[0]["level_pct"] == 10

        # 模拟记录已执行的档位（用 level_pct 标识）
        pos.take_profit_levels.append((10, actions1[0]["sell_quantity"]))

        # 再次检查，10% 档不应再触发
        actions2 = check_take_profit(pos)
        level_pcts = [a["level_pct"] for a in actions2]
        assert 10 not in level_pcts

    def test_executed_levels_use_pct_not_price(self):
        """确认去重使用 level_pct 而非 target_price"""
        from src.risk.take_profit import check_take_profit

        pos = Position(
            symbol="BTC/USDT", side=Side.BUY,
            entry_price=100, quantity=10, current_price=145,
            take_profit_levels=[(10, 2.5), (20, 2.5)],  # 10% 和 20% 已执行
        )
        actions = check_take_profit(pos)
        level_pcts = [a["level_pct"] for a in actions]
        # 10% 和 20% 不应出现，只有 40%
        assert 10 not in level_pcts
        assert 20 not in level_pcts
        assert 40 in level_pcts

    def test_all_levels_executed_returns_empty(self):
        """所有档位已执行时返回空"""
        from src.risk.take_profit import check_take_profit

        pos = Position(
            symbol="BTC/USDT", side=Side.BUY,
            entry_price=100, quantity=10, current_price=150,
            take_profit_levels=[(10, 2.5), (20, 2.5), (40, 2.5)],
        )
        actions = check_take_profit(pos)
        assert len(actions) == 0


class TestFix4DryRunSellValidation:
    """Fix 4: dry-run 模式下空仓卖出应失败"""

    def test_dry_run_sell_no_position_fails(self):
        """空仓卖出在 dry-run 下不应返回成功"""
        from src.execution.order_executor import execute_order
        from src.execution.portfolio import Portfolio

        portfolio = Portfolio(initial_capital=100000)
        order = Order(symbol="BTC/USDT", side=Side.SELL, price=50000, quantity=1)

        with patch("src.execution.order_executor._risk_guard") as mock_guard:
            mock_guard.approve_order.return_value = (True, "approved")
            result = execute_order(order, portfolio, dry_run=True)

        assert result["success"] is False
        assert "无持仓" in result["reason"]

    def test_dry_run_sell_with_position_succeeds(self):
        """有持仓时 dry-run 卖出应成功"""
        from src.execution.order_executor import execute_order
        from src.execution.portfolio import Portfolio

        portfolio = Portfolio(initial_capital=100000)
        portfolio.open_position("BTC/USDT", price=50000, quantity=1)
        order = Order(symbol="BTC/USDT", side=Side.SELL, price=55000, quantity=1)

        with patch("src.execution.order_executor._risk_guard") as mock_guard, \
             patch("src.execution.order_executor._save_trade"):
            mock_guard.approve_order.return_value = (True, "approved")
            result = execute_order(order, portfolio, dry_run=True)

        assert result["success"] is True
        assert result["pnl"] == 5000


class TestFix5NewsDedup:
    """Fix 5: 新闻去重机制"""

    def test_content_hash_generation(self):
        """内容 hash 生成一致性"""
        from src.data.news_fetcher import _compute_content_hash

        h1 = _compute_content_hash("CoinDesk", "BTC hits 100k", "2024-01-01 00:00:00")
        h2 = _compute_content_hash("CoinDesk", "BTC hits 100k", "2024-01-01 00:00:00")
        h3 = _compute_content_hash("CoinDesk", "BTC hits 100k", "2024-01-02 00:00:00")

        assert h1 == h2  # 相同内容 hash 一致
        assert h1 != h3  # 不同时间 hash 不同

    def test_content_hash_different_source(self):
        """不同来源同标题 hash 不同"""
        from src.data.news_fetcher import _compute_content_hash

        h1 = _compute_content_hash("CoinDesk", "BTC hits 100k", "2024-01-01 00:00:00")
        h2 = _compute_content_hash("CoinTelegraph", "BTC hits 100k", "2024-01-01 00:00:00")
        assert h1 != h2

    def test_save_news_includes_hash(self):
        """save_news SQL 包含 content_hash 字段"""
        from src.data.news_fetcher import save_news

        news_list = [
            {"title": "Test News", "source": "Test", "published_at": "2024-01-01 00:00:00", "currencies": ["BTC"]},
        ]

        with patch("src.data.news_fetcher.execute_many", return_value=1) as mock_exec:
            save_news(news_list)
            # 验证 SQL 和参数中包含 content_hash
            call_args = mock_exec.call_args
            sql = call_args[0][0]
            params = call_args[0][1]
            assert "content_hash" in sql
            assert len(params[0]) == 5  # event_text, source, event_time, affected_assets, content_hash


class TestFix6NewsScoreByAsset:
    """Fix 6: 新闻评分按资产过滤"""

    def test_extract_base_asset(self):
        """交易对提取基础资产"""
        from src.ai.sentiment_analyzer import _extract_base_asset
        assert _extract_base_asset("BTC/USDT") == "BTC"
        assert _extract_base_asset("ETH/USDT") == "ETH"
        assert _extract_base_asset("SOL") == "SOL"

    @patch("src.ai.sentiment_analyzer.fetch_all")
    def test_btc_news_not_affect_eth(self, mock_fetch):
        """BTC 新闻不应影响 ETH 信号"""
        from src.ai.sentiment_analyzer import calculate_news_score

        mock_fetch.return_value = [
            {
                "ai_score": 80,
                "confidence": 0.9,
                "category": "regulatory",
                "event_time": datetime(2024, 1, 1, 12, 0),
                "affected_assets": '["BTC"]',
            },
        ]

        # BTC 信号应包含该新闻
        btc_signal = calculate_news_score(hours=24, symbol="BTC/USDT")
        assert btc_signal.signals["news_count"] == 1

        # ETH 信号不应包含 BTC 专属新闻
        eth_signal = calculate_news_score(hours=24, symbol="ETH/USDT")
        assert eth_signal.signals["news_count"] == 0

    @patch("src.ai.sentiment_analyzer.fetch_all")
    def test_macro_news_affects_all(self, mock_fetch):
        """无特定资产标注的宏观新闻应影响所有交易对"""
        from src.ai.sentiment_analyzer import calculate_news_score

        mock_fetch.return_value = [
            {
                "ai_score": -50,
                "confidence": 0.8,
                "category": "macro",
                "event_time": datetime(2024, 1, 1, 12, 0),
                "affected_assets": "[]",  # 空 = 全市场
            },
        ]

        btc_signal = calculate_news_score(hours=24, symbol="BTC/USDT")
        eth_signal = calculate_news_score(hours=24, symbol="ETH/USDT")

        assert btc_signal.signals["news_count"] == 1
        assert eth_signal.signals["news_count"] == 1

    @patch("src.ai.sentiment_analyzer.fetch_all")
    def test_no_symbol_returns_all_news(self, mock_fetch):
        """不指定 symbol 时返回所有新闻（向后兼容）"""
        from src.ai.sentiment_analyzer import calculate_news_score

        mock_fetch.return_value = [
            {
                "ai_score": 50,
                "confidence": 0.9,
                "category": "regulatory",
                "event_time": datetime(2024, 1, 1, 12, 0),
                "affected_assets": '["BTC"]',
            },
            {
                "ai_score": -30,
                "confidence": 0.7,
                "category": "macro",
                "event_time": datetime(2024, 1, 1, 10, 0),
                "affected_assets": "[]",
            },
        ]

        signal = calculate_news_score(hours=24)
        assert signal.signals["news_count"] == 2
