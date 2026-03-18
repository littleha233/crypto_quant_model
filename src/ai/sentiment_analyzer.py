"""
AI 消息面评估模块 - 调用 Claude API 对新闻事件进行情感分析
"""
import json
from datetime import datetime
from typing import Optional

from src.ai.prompts import SENTIMENT_PROMPT
from src.models import ModuleSignal, NewsEvent
from src.utils.config import get_ai_config, get_scoring_weights
from src.utils.db import execute, fetch_all
from src.utils.logger import get_logger
from src.utils.time_utils import now_utc, time_decay

logger = get_logger("ai.sentiment")


def call_claude_api(prompt: str) -> Optional[str]:
    """调用 Claude API"""
    config = get_ai_config()
    api_key = config.get("api_key", "")

    if not api_key:
        logger.warning("Claude API Key 未配置，跳过 AI 评估")
        return None

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        message = client.messages.create(
            model=config.get("model", "claude-sonnet-4-20250514"),
            max_tokens=config.get("max_tokens", 1024),
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text
    except Exception as e:
        logger.error("Claude API 调用失败: %s", e)
        return None


def parse_sentiment_response(response: str) -> Optional[dict]:
    """解析 AI 评估的 JSON 响应"""
    try:
        # 尝试从响应中提取 JSON
        text = response.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return json.loads(text)
    except (json.JSONDecodeError, IndexError) as e:
        logger.error("解析 AI 响应失败: %s, response=%s", e, response[:200])
        return None


def evaluate_news(
    event_text: str,
    btc_price: float = 0,
    btc_7d_change: float = 0,
    fear_greed: int = 50,
) -> Optional[NewsEvent]:
    """评估单条新闻"""
    prompt = SENTIMENT_PROMPT.format(
        event_text=event_text,
        btc_price=f"${btc_price:,.2f}" if btc_price else "未知",
        btc_7d_change=f"{btc_7d_change:+.2f}%" if btc_7d_change else "未知",
        fear_greed=fear_greed,
    )

    response = call_claude_api(prompt)
    if not response:
        return None

    parsed = parse_sentiment_response(response)
    if not parsed:
        return None

    return NewsEvent(
        event_text=event_text,
        source="ai_evaluation",
        event_time=now_utc(),
        impact_score=int(parsed.get("impact_score", 0)),
        confidence=float(parsed.get("confidence", 0.5)),
        timeframe=parsed.get("impact_timeframe", "short_term"),
        category=parsed.get("category", ""),
        affected_assets=parsed.get("affected_assets", []),
        reasoning=parsed.get("reasoning", ""),
    )


def update_news_score(news_id: int, event: NewsEvent):
    """更新数据库中新闻的 AI 评分"""
    config = get_ai_config()
    execute(
        """
        UPDATE news_sentiment
        SET ai_score = %s, confidence = %s, timeframe = %s,
            category = %s, affected_assets = %s, reasoning = %s,
            model_used = %s
        WHERE id = %s
        """,
        (
            event.impact_score, event.confidence, event.timeframe,
            event.category, json.dumps(event.affected_assets, ensure_ascii=False),
            event.reasoning, config.get("model", "claude-sonnet-4-20250514"),
            news_id,
        ),
    )


def evaluate_unscored_news(
    btc_price: float = 0,
    btc_7d_change: float = 0,
    fear_greed: int = 50,
) -> int:
    """批量评估未打分的新闻"""
    from src.data.news_fetcher import get_unscored_news
    unscored = get_unscored_news(limit=10)

    count = 0
    for news in unscored:
        event = evaluate_news(
            news["event_text"],
            btc_price=btc_price,
            btc_7d_change=btc_7d_change,
            fear_greed=fear_greed,
        )
        if event:
            update_news_score(news["id"], event)
            count += 1
            logger.info(
                "AI 评估: id=%d, score=%d, confidence=%.2f, category=%s",
                news["id"], event.impact_score, event.confidence, event.category,
            )

    logger.info("AI 新闻评估完成: %d/%d", count, len(unscored))
    return count


def _extract_base_asset(symbol: str) -> str:
    """从交易对提取基础资产名称，如 'BTC/USDT' -> 'BTC'"""
    return symbol.split("/")[0].upper() if "/" in symbol else symbol.upper()


def calculate_news_score(hours: int = 24, symbol: str = None) -> ModuleSignal:
    """
    汇总最近 N 小时的新闻评分，输出 ModuleSignal。
    采用时间衰减加权。
    symbol: 可选，指定时只计算与该资产相关的新闻（全市场宏观新闻保留）。
    """
    news_list = fetch_all(
        """
        SELECT ai_score, confidence, category, event_time, affected_assets
        FROM news_sentiment
        WHERE ai_score != 0
          AND event_time >= DATE_SUB(NOW(), INTERVAL %s HOUR)
        ORDER BY event_time DESC
        """,
        (hours,),
    )

    # 按资产过滤
    if symbol and news_list:
        base_asset = _extract_base_asset(symbol)
        filtered = []
        for news in news_list:
            assets = news.get("affected_assets")
            if assets:
                if isinstance(assets, str):
                    try:
                        assets = json.loads(assets)
                    except (json.JSONDecodeError, TypeError):
                        assets = []
            else:
                assets = []
            # 保留：无特定资产标注的新闻（视为全市场宏观）或包含目标资产的新闻
            if not assets or base_asset in [a.upper() for a in assets]:
                filtered.append(news)
        news_list = filtered

    if not news_list:
        logger.info("无已评分新闻数据")
        return ModuleSignal(score=0, confidence=0.1, signals={"news_count": 0})

    category_weights = get_scoring_weights().get("news_category_weights", {})

    total_score = 0
    total_weight = 0
    signals_detail = []

    for news in news_list:
        event_time = news["event_time"]
        if isinstance(event_time, str):
            event_time = datetime.fromisoformat(event_time)

        hours_elapsed = (now_utc().replace(tzinfo=None) - event_time).total_seconds() / 3600
        decay = time_decay(hours_elapsed, half_life_hours=6.0)

        cat_weight = category_weights.get(news["category"], 0.5)
        weight = decay * float(news["confidence"]) * cat_weight

        total_score += int(news["ai_score"]) * weight
        total_weight += weight

        signals_detail.append({
            "score": int(news["ai_score"]),
            "category": news["category"],
            "weight": round(weight, 3),
        })

    final_score = total_score / total_weight if total_weight > 0 else 0
    avg_confidence = sum(float(n["confidence"]) for n in news_list) / len(news_list)

    signal = ModuleSignal(
        score=final_score,
        confidence=avg_confidence,
        signals={
            "news_count": len(news_list),
            "details": signals_detail[:10],
        },
    )

    logger.info(
        "消息面评分: score=%.2f, confidence=%.2f, news_count=%d",
        signal.score, signal.confidence, len(news_list),
    )
    return signal
