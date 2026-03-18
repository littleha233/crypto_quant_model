"""
Prompt 模板管理 - AI 消息面评估用到的所有 Prompt
"""

SENTIMENT_PROMPT = """你是一位专业的加密货币宏观分析师。请分析以下新闻/事件对加密货币市场的影响。

## 待分析事件
{event_text}

## 当前市场背景
- BTC 价格: {btc_price}
- 近7天涨跌幅: {btc_7d_change}
- 恐惧贪婪指数: {fear_greed}

## 请严格按以下 JSON 格式输出（不要包含其他文字）

{{
  "impact_score": <-100到+100的整数>,
  "impact_timeframe": "<immediate/short_term/medium_term/long_term>",
  "confidence": <0.0-1.0>,
  "affected_assets": ["BTC", "ETH", ...],
  "reasoning": "<50字以内的简要分析>",
  "category": "<monetary_policy/macro_data/regulation/industry/geopolitics/institutional/technical>"
}}

评分标准:
- +80 to +100: 极度利好（如 BTC ETF 获批）
- +40 to +79:  明确利好（如降息 50bp）
- +1 to +39:   温和利好
- 0:            中性
- -1 to -39:   温和利空
- -40 to -79:  明确利空（如加息超预期）
- -80 to -100: 极度利空（如主要交易所暴雷）"""


MACRO_EVENT_PROMPT = """你是一位专业的宏观经济分析师。请分析以下宏观经济数据对加密货币市场的影响。

## 宏观数据
事件名称: {event_name}
预期值: {forecast_value}
实际值: {actual_value}
前值: {previous_value}

## 当前市场背景
- BTC 价格: {btc_price}
- 恐惧贪婪指数: {fear_greed}

## 请严格按以下 JSON 格式输出（不要包含其他文字）

{{
  "impact_score": <-100到+100的整数>,
  "impact_timeframe": "<immediate/short_term/medium_term/long_term>",
  "confidence": <0.0-1.0>,
  "reasoning": "<50字以内的简要分析>",
  "hawkish_dovish": "<hawkish/neutral/dovish>"
}}

评分思路:
- 低于预期的通胀数据 → 利好（可能降息）
- 高于预期的就业数据 → 利空（可能加息或延迟降息）
- 注意"预期差"比绝对值更重要"""
