"""
AI 消息面 + 综合评分层单元测试
"""
import json
import pytest
from unittest.mock import patch, MagicMock

from src.models import ModuleSignal, Action


class TestPrompts:
    """Prompt 模板测试"""

    def test_sentiment_prompt_format(self):
        from src.ai.prompts import SENTIMENT_PROMPT
        result = SENTIMENT_PROMPT.format(
            event_text="BTC ETF approved",
            btc_price="$100,000",
            btc_7d_change="+5.2%",
            fear_greed=72,
        )
        assert "BTC ETF approved" in result
        assert "$100,000" in result

    def test_macro_prompt_format(self):
        from src.ai.prompts import MACRO_EVENT_PROMPT
        result = MACRO_EVENT_PROMPT.format(
            event_name="Non-Farm Payrolls",
            forecast_value="180K",
            actual_value="200K",
            previous_value="170K",
            btc_price="$100,000",
            fear_greed=50,
        )
        assert "Non-Farm Payrolls" in result


class TestSentimentAnalyzer:
    """AI 情感分析测试"""

    def test_parse_sentiment_response_valid(self):
        from src.ai.sentiment_analyzer import parse_sentiment_response
        response = json.dumps({
            "impact_score": 75,
            "impact_timeframe": "short_term",
            "confidence": 0.85,
            "affected_assets": ["BTC", "ETH"],
            "reasoning": "BTC ETF获批是重大利好",
            "category": "regulation",
        })
        result = parse_sentiment_response(response)
        assert result["impact_score"] == 75
        assert result["confidence"] == 0.85

    def test_parse_sentiment_response_with_markdown(self):
        from src.ai.sentiment_analyzer import parse_sentiment_response
        response = '```json\n{"impact_score": -30, "confidence": 0.7}\n```'
        result = parse_sentiment_response(response)
        assert result["impact_score"] == -30

    def test_parse_sentiment_response_invalid(self):
        from src.ai.sentiment_analyzer import parse_sentiment_response
        result = parse_sentiment_response("This is not JSON")
        assert result is None

    @patch("src.ai.sentiment_analyzer.call_claude_api")
    def test_evaluate_news(self, mock_api):
        from src.ai.sentiment_analyzer import evaluate_news
        mock_api.return_value = json.dumps({
            "impact_score": 60,
            "impact_timeframe": "short_term",
            "confidence": 0.8,
            "affected_assets": ["BTC"],
            "reasoning": "利好消息",
            "category": "regulation",
        })
        event = evaluate_news("SEC approves BTC ETF", btc_price=100000)
        assert event is not None
        assert event.impact_score == 60
        assert event.confidence == 0.8

    @patch("src.ai.sentiment_analyzer.call_claude_api")
    def test_evaluate_news_api_failure(self, mock_api):
        from src.ai.sentiment_analyzer import evaluate_news
        mock_api.return_value = None
        event = evaluate_news("Some news")
        assert event is None


class TestScorer:
    """综合评分引擎测试"""

    def test_determine_action_strong_buy(self):
        from src.scoring.scorer import determine_action
        action, pos_range = determine_action(85)
        assert action == Action.STRONG_BUY
        assert pos_range is not None
        assert pos_range[0] >= 0.8

    def test_determine_action_hold(self):
        from src.scoring.scorer import determine_action
        action, pos_range = determine_action(0)
        assert action == Action.HOLD

    def test_determine_action_close_all(self):
        from src.scoring.scorer import determine_action
        action, pos_range = determine_action(-85)
        assert action == Action.CLOSE_ALL

    def test_composite_score_all_bullish(self):
        from src.scoring.scorer import calculate_composite_score
        tech = ModuleSignal(score=60, confidence=0.8, signals={})
        fund = ModuleSignal(score=40, confidence=0.7, signals={})
        chain = ModuleSignal(score=30, confidence=0.5, signals={})
        news = ModuleSignal(score=50, confidence=0.9, signals={})

        signal = calculate_composite_score("BTC/USDT", tech, fund, chain, news)
        assert signal.total_score > 0
        assert signal.action in (Action.BUY, Action.STRONG_BUY, Action.LIGHT_BUY)

    def test_composite_score_all_bearish(self):
        from src.scoring.scorer import calculate_composite_score
        tech = ModuleSignal(score=-60, confidence=0.8, signals={})
        fund = ModuleSignal(score=-40, confidence=0.7, signals={})
        chain = ModuleSignal(score=-30, confidence=0.5, signals={})
        news = ModuleSignal(score=-50, confidence=0.9, signals={})

        signal = calculate_composite_score("BTC/USDT", tech, fund, chain, news)
        assert signal.total_score < 0
        assert signal.action in (Action.SELL, Action.STRONG_SELL, Action.CLOSE_ALL)

    def test_composite_score_partial_modules(self):
        from src.scoring.scorer import calculate_composite_score
        tech = ModuleSignal(score=40, confidence=0.8, signals={})
        # 其他模块不可用
        signal = calculate_composite_score("BTC/USDT", technical=tech)
        assert signal.total_score > 0

    def test_composite_score_mixed_signals(self):
        from src.scoring.scorer import calculate_composite_score
        tech = ModuleSignal(score=50, confidence=0.9, signals={})
        fund = ModuleSignal(score=-30, confidence=0.6, signals={})
        signal = calculate_composite_score("BTC/USDT", technical=tech, fund_flow=fund)
        # 混合信号，分数应该介于两者之间
        assert -30 < signal.total_score < 50


class TestWeightAdjuster:
    """动态权重调整测试"""

    def test_detect_normal(self):
        from src.scoring.weight_adjuster import detect_market_regime
        regime = detect_market_regime()
        assert regime == "normal"

    def test_detect_major_event(self):
        from src.scoring.weight_adjuster import detect_market_regime
        news = ModuleSignal(score=80, confidence=0.9, signals={})
        regime = detect_market_regime(news=news)
        assert regime == "major_event"

    def test_detect_high_volatility(self):
        from src.scoring.weight_adjuster import detect_market_regime
        regime = detect_market_regime(volatility_pct=8.0)
        assert regime == "high_volatility"

    def test_get_adjusted_weights(self):
        from src.scoring.weight_adjuster import get_adjusted_weights
        weights = get_adjusted_weights("major_event")
        assert weights["news_ai"] > weights["technical"]  # 重大事件时新闻权重应更高

    def test_get_default_weights(self):
        from src.scoring.weight_adjuster import get_adjusted_weights
        weights = get_adjusted_weights("normal")
        total = sum(weights.values())
        assert abs(total - 1.0) < 0.01
