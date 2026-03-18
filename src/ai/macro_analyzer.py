"""
宏观事件 AI 评估模块
对宏观经济数据公布后的市场影响进行评估
"""
import json
from typing import Optional

from src.ai.prompts import MACRO_EVENT_PROMPT
from src.ai.sentiment_analyzer import call_claude_api, parse_sentiment_response
from src.utils.db import execute, fetch_all
from src.utils.logger import get_logger

logger = get_logger("ai.macro")


def evaluate_macro_event(
    event_name: str,
    forecast_value: str = "",
    actual_value: str = "",
    previous_value: str = "",
    btc_price: float = 0,
    fear_greed: int = 50,
) -> Optional[dict]:
    """评估宏观经济事件"""
    prompt = MACRO_EVENT_PROMPT.format(
        event_name=event_name,
        forecast_value=forecast_value or "未知",
        actual_value=actual_value or "未知",
        previous_value=previous_value or "未知",
        btc_price=f"${btc_price:,.2f}" if btc_price else "未知",
        fear_greed=fear_greed,
    )

    response = call_claude_api(prompt)
    if not response:
        return None

    parsed = parse_sentiment_response(response)
    if not parsed:
        return None

    return parsed


def evaluate_pending_events(btc_price: float = 0, fear_greed: int = 50) -> int:
    """评估有实际值但尚未 AI 评估的宏观事件"""
    events = fetch_all(
        """
        SELECT id, event_name, previous_value, forecast_value, actual_value
        FROM macro_calendar
        WHERE actual_value != '' AND actual_value IS NOT NULL
          AND ai_post_assessment IS NULL
        ORDER BY event_time DESC
        LIMIT 5
        """,
    )

    count = 0
    for event in events:
        result = evaluate_macro_event(
            event_name=event["event_name"],
            forecast_value=event.get("forecast_value", ""),
            actual_value=event.get("actual_value", ""),
            previous_value=event.get("previous_value", ""),
            btc_price=btc_price,
            fear_greed=fear_greed,
        )
        if result:
            execute(
                "UPDATE macro_calendar SET ai_post_assessment = %s WHERE id = %s",
                (int(result.get("impact_score", 0)), event["id"]),
            )
            count += 1
            logger.info(
                "宏观事件评估: %s, score=%d",
                event["event_name"], result.get("impact_score", 0),
            )

    return count
