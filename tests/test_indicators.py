"""
指标计算层单元测试
"""
import numpy as np
import pandas as pd
import pytest


def make_sample_df(n: int = 100) -> pd.DataFrame:
    """生成模拟 K 线数据"""
    np.random.seed(42)
    close = 100 + np.cumsum(np.random.randn(n) * 2)
    high = close + np.abs(np.random.randn(n)) * 1.5
    low = close - np.abs(np.random.randn(n)) * 1.5
    open_ = close + np.random.randn(n) * 0.5
    volume = np.random.rand(n) * 1000 + 500

    return pd.DataFrame({
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    })


class TestTechnicalIndicators:
    """技术指标计算测试"""

    def test_calc_ma(self):
        from src.indicators.technical import calc_ma
        df = make_sample_df()
        result = calc_ma(df["close"], [7, 20])
        assert "ma_7" in result
        assert "ma_20" in result
        assert len(result["ma_7"]) == len(df)

    def test_calc_ema(self):
        from src.indicators.technical import calc_ema
        df = make_sample_df()
        result = calc_ema(df["close"], [12, 26])
        assert "ema_12" in result
        assert not np.isnan(result["ema_12"].iloc[-1])

    def test_calc_macd(self):
        from src.indicators.technical import calc_macd
        df = make_sample_df()
        result = calc_macd(df["close"])
        assert "macd_dif" in result
        assert "macd_dea" in result
        assert "macd_hist" in result

    def test_calc_rsi(self):
        from src.indicators.technical import calc_rsi
        df = make_sample_df()
        result = calc_rsi(df["close"])
        rsi_last = result["rsi"].iloc[-1]
        assert not np.isnan(rsi_last)
        assert 0 <= rsi_last <= 100

    def test_calc_kdj(self):
        from src.indicators.technical import calc_kdj
        df = make_sample_df()
        result = calc_kdj(df["high"], df["low"], df["close"])
        assert "kdj_k" in result
        assert "kdj_d" in result
        assert "kdj_j" in result

    def test_calc_bollinger(self):
        from src.indicators.technical import calc_bollinger
        df = make_sample_df()
        result = calc_bollinger(df["close"])
        assert "boll_upper" in result
        assert "boll_lower" in result
        last_upper = result["boll_upper"].iloc[-1]
        last_lower = result["boll_lower"].iloc[-1]
        if not np.isnan(last_upper):
            assert last_upper > last_lower

    def test_calc_atr(self):
        from src.indicators.technical import calc_atr
        df = make_sample_df()
        result = calc_atr(df["high"], df["low"], df["close"])
        atr_last = result["atr"].iloc[-1]
        assert not np.isnan(atr_last)
        assert atr_last > 0

    def test_calculate_all_indicators(self):
        from src.indicators.technical import calculate_all_indicators
        df = make_sample_df()
        result = calculate_all_indicators(df)
        expected_cols = ["rsi", "macd_dif", "boll_upper", "atr", "obv", "adx"]
        for col in expected_cols:
            assert col in result.columns

    def test_score_trend(self):
        from src.indicators.technical import calculate_all_indicators, score_trend
        df = make_sample_df()
        df = calculate_all_indicators(df)
        score, signals = score_trend(df)
        assert -100 <= score <= 100
        assert isinstance(signals, dict)

    def test_score_momentum(self):
        from src.indicators.technical import calculate_all_indicators, score_momentum
        df = make_sample_df()
        df = calculate_all_indicators(df)
        score, signals = score_momentum(df)
        assert -100 <= score <= 100

    def test_score_volume(self):
        from src.indicators.technical import calculate_all_indicators, score_volume
        df = make_sample_df()
        df = calculate_all_indicators(df)
        score, signals = score_volume(df)
        assert -100 <= score <= 100

    def test_score_volatility(self):
        from src.indicators.technical import calculate_all_indicators, score_volatility
        df = make_sample_df()
        df = calculate_all_indicators(df)
        score, signals = score_volatility(df)
        assert -100 <= score <= 100


class TestFundFlowIndicators:
    """资金流向指标测试"""

    def test_score_funding_rate_neutral(self):
        from src.indicators.fund_flow import score_funding_rate
        score, signals = score_funding_rate(0.00005, [])
        assert score == 0  # 几乎为零

    def test_score_funding_rate_overheated(self):
        from src.indicators.fund_flow import score_funding_rate
        score, signals = score_funding_rate(0.06, [])
        assert score < 0  # 过热应该看空

    def test_score_funding_rate_bearish_reversal(self):
        from src.indicators.fund_flow import score_funding_rate
        score, signals = score_funding_rate(-0.02, [])
        assert score > 0  # 极度恐慌可能反转

    def test_score_long_short_ratio_crowded(self):
        from src.indicators.fund_flow import score_long_short_ratio
        score, signals = score_long_short_ratio(3.0)
        assert score < 0  # 多头过于拥挤

    def test_score_long_short_ratio_balanced(self):
        from src.indicators.fund_flow import score_long_short_ratio
        score, signals = score_long_short_ratio(1.0)
        assert score == 0

    def test_score_open_interest(self):
        from src.indicators.fund_flow import score_open_interest
        score, signals = score_open_interest(1000, [800, 850, 900, 950])
        assert score > 0  # OI 上升


class TestOnChainIndicators:
    """链上指标测试"""

    def test_score_fear_greed_extreme_fear(self):
        from src.indicators.on_chain import score_fear_greed
        score, signals = score_fear_greed(10)
        assert score > 0  # 极度恐惧 → 反向看多

    def test_score_fear_greed_extreme_greed(self):
        from src.indicators.on_chain import score_fear_greed
        score, signals = score_fear_greed(90)
        assert score < 0  # 极度贪婪 → 反向看空

    def test_score_mvrv_overvalued(self):
        from src.indicators.on_chain import score_mvrv
        score, signals = score_mvrv(4.0)
        assert score < 0

    def test_score_mvrv_undervalued(self):
        from src.indicators.on_chain import score_mvrv
        score, signals = score_mvrv(0.8)
        assert score > 0

    def test_score_nupl_euphoria(self):
        from src.indicators.on_chain import score_nupl
        score, signals = score_nupl(0.8)
        assert score < 0

    def test_score_nupl_capitulation(self):
        from src.indicators.on_chain import score_nupl
        score, signals = score_nupl(-0.3)
        assert score > 0


class TestSupportResistance:
    """支撑阻力位测试"""

    def test_fibonacci_levels(self):
        from src.indicators.support_resistance import calc_fibonacci_levels
        fib = calc_fibonacci_levels(100, 80)
        assert fib["fib_0"] == 100
        assert fib["fib_1"] == 80
        assert abs(fib["fib_500"] - 90) < 0.01
        assert abs(fib["fib_618"] - 87.64) < 0.01

    def test_pivot_points(self):
        from src.indicators.support_resistance import calc_pivot_points
        pivot = calc_pivot_points(high=105, low=95, close=100)
        assert pivot["pivot"] == 100.0
        assert pivot["r1"] > pivot["pivot"]
        assert pivot["s1"] < pivot["pivot"]
        assert pivot["r2"] > pivot["r1"]
        assert pivot["s2"] < pivot["s1"]

    def test_swing_highs_lows(self):
        from src.indicators.support_resistance import find_swing_highs_lows
        df = make_sample_df(100)
        highs, lows = find_swing_highs_lows(df, window=3)
        assert isinstance(highs, list)
        assert isinstance(lows, list)

    def test_calculate_support_resistance(self):
        from src.indicators.support_resistance import calculate_support_resistance
        df = make_sample_df(100)
        result = calculate_support_resistance(df)
        assert "fibonacci" in result
        assert "pivot_points" in result
        assert "current_price" in result

    def test_score_support_resistance(self):
        from src.indicators.support_resistance import score_support_resistance
        levels = {
            "nearest_support": 95,
            "nearest_resistance": 105,
            "support_distance_pct": 0.5,
            "resistance_distance_pct": 5.0,
        }
        score, signals = score_support_resistance(levels)
        assert score > 0  # 靠近支撑位应该看多
