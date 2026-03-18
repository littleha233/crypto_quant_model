"""
数据采集层单元测试
测试配置加载、数据库操作、各采集模块的基本逻辑
"""
import pytest
from datetime import datetime
from unittest.mock import patch, MagicMock

import pandas as pd


class TestConfig:
    """配置模块测试"""

    def test_load_settings_example(self):
        from src.utils.config import load_yaml, CONFIG_DIR
        config = load_yaml(CONFIG_DIR / "settings.example.yaml")
        assert "database" in config
        assert "exchange" in config
        assert "ai" in config

    def test_load_scoring_weights(self):
        from src.utils.config import get_scoring_weights
        weights = get_scoring_weights()
        w = weights["weights"]
        assert abs(w["technical"] + w["fund_flow"] + w["on_chain"] + w["news_ai"] - 1.0) < 0.01

    def test_load_risk_params(self):
        from src.utils.config import get_risk_params
        params = get_risk_params()
        assert params["stop_loss"]["hard_stop_pct"] == 8.0
        assert len(params["take_profit"]["levels"]) == 3

    def test_get_enabled_symbols(self):
        from src.utils.config import get_enabled_symbols
        symbols = get_enabled_symbols()
        assert len(symbols) > 0
        assert all(s["enabled"] for s in symbols)


class TestTimeUtils:
    """时间工具测试"""

    def test_now_utc(self):
        from src.utils.time_utils import now_utc
        dt = now_utc()
        assert dt.tzinfo is not None

    def test_ms_conversion(self):
        from src.utils.time_utils import ms_to_datetime, datetime_to_ms
        ts = 1700000000000
        dt = ms_to_datetime(ts)
        assert datetime_to_ms(dt) == ts

    def test_time_decay(self):
        from src.utils.time_utils import time_decay
        assert time_decay(0) == 1.0
        assert abs(time_decay(6) - 0.5) < 0.01
        assert abs(time_decay(12) - 0.25) < 0.01

    def test_timeframe_to_seconds(self):
        from src.utils.time_utils import timeframe_to_seconds
        assert timeframe_to_seconds("1m") == 60
        assert timeframe_to_seconds("1h") == 3600
        assert timeframe_to_seconds("1d") == 86400


class TestModels:
    """数据模型测试"""

    def test_module_signal_clamping(self):
        from src.models import ModuleSignal
        sig = ModuleSignal(score=150, confidence=1.5, signals={})
        assert sig.score == 100.0
        assert sig.confidence == 1.0

        sig2 = ModuleSignal(score=-200, confidence=-0.5, signals={})
        assert sig2.score == -100.0
        assert sig2.confidence == 0.0


class TestDatabase:
    """数据库操作测试"""

    def test_db_connection(self):
        from src.utils.db import fetch_all
        tables = fetch_all("SHOW TABLES")
        table_names = [t[list(t.keys())[0]] for t in tables]
        assert "kline" in table_names
        assert "trade_signals" in table_names
        assert "trades" in table_names

    def test_kline_insert_and_query(self):
        from src.utils.db import execute, fetch_one
        # 插入测试数据
        execute(
            """
            INSERT INTO kline (symbol, timeframe, open_time, open, high, low, close, volume)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE close = VALUES(close)
            """,
            ("TEST/USDT", "1h", "2024-01-01 00:00:00", 100, 110, 90, 105, 1000),
        )
        # 查询验证
        row = fetch_one(
            "SELECT * FROM kline WHERE symbol = %s AND timeframe = %s",
            ("TEST/USDT", "1h"),
        )
        assert row is not None
        assert float(row["close"]) == 105.0

        # 清理
        execute("DELETE FROM kline WHERE symbol = %s", ("TEST/USDT",))


class TestKlineFetcher:
    """K线采集模块测试"""

    @patch("src.data.kline_fetcher.get_exchange")
    def test_fetch_klines(self, mock_exchange):
        from src.data.kline_fetcher import fetch_klines

        mock_ex = MagicMock()
        mock_ex.fetch_ohlcv.return_value = [
            [1700000000000, 36000, 36500, 35800, 36200, 100],
            [1700003600000, 36200, 36800, 36100, 36700, 120],
        ]
        mock_exchange.return_value = mock_ex

        df = fetch_klines("BTC/USDT", "1h")
        assert len(df) == 2
        assert "open_time" in df.columns
        assert "close" in df.columns

    @patch("src.data.kline_fetcher.get_exchange")
    def test_fetch_klines_empty(self, mock_exchange):
        from src.data.kline_fetcher import fetch_klines

        mock_ex = MagicMock()
        mock_ex.fetch_ohlcv.return_value = []
        mock_exchange.return_value = mock_ex

        df = fetch_klines("BTC/USDT", "1h")
        assert df.empty


class TestFundingFetcher:
    """资金费率采集模块测试"""

    @patch("src.data.funding_fetcher.get_exchange")
    def test_fetch_funding_rate(self, mock_exchange):
        from src.data.funding_fetcher import fetch_funding_rate

        mock_ex = MagicMock()
        mock_ex.fetch_funding_rate.return_value = {
            "fundingRate": 0.0001,
            "fundingDatetime": "2024-01-01T08:00:00Z",
        }
        mock_exchange.return_value = mock_ex

        result = fetch_funding_rate("BTC/USDT")
        assert result is not None
        assert result["funding_rate"] == 0.0001


class TestOnchainFetcher:
    """链上数据采集模块测试"""

    @patch("src.data.onchain_fetcher.requests.get")
    def test_fetch_fear_greed(self, mock_get):
        from src.data.onchain_fetcher import fetch_fear_greed_index

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "data": [
                {"value": "72", "value_classification": "Greed", "timestamp": "1700000000"}
            ]
        }
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        result = fetch_fear_greed_index()
        assert result is not None
        assert result[0]["value"] == 72
        assert result[0]["classification"] == "Greed"


class TestRedis:
    """Redis 缓存测试"""

    def test_redis_set_get(self):
        from src.utils.redis_client import cache_set, cache_get, cache_delete
        cache_set("test_key", "test_value", ttl=10)
        assert cache_get("test_key") == "test_value"
        cache_delete("test_key")
        assert cache_get("test_key") is None

    def test_redis_json(self):
        from src.utils.redis_client import cache_set, cache_get, cache_delete
        data = {"score": 85, "signals": ["rsi_oversold", "macd_cross"]}
        cache_set("test_json", data, ttl=10)
        result = cache_get("test_json", as_json=True)
        assert result["score"] == 85
        cache_delete("test_json")
