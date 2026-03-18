"""
通知告警模块 - Telegram / 钉钉 / 控制台
"""
from typing import Optional

import requests

from src.models import TradeSignal
from src.utils.config import get_settings
from src.utils.logger import get_logger

logger = get_logger("execution.notifier")


def send_telegram(message: str) -> bool:
    """发送 Telegram 通知"""
    config = get_settings().get("notification", {}).get("telegram", {})
    if not config.get("enabled"):
        return False

    bot_token = config.get("bot_token", "")
    chat_id = config.get("chat_id", "")
    if not bot_token or not chat_id:
        logger.warning("Telegram 配置不完整")
        return False

    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": message, "parse_mode": "Markdown"},
            timeout=10,
        )
        resp.raise_for_status()
        logger.info("Telegram 通知已发送")
        return True
    except Exception as e:
        logger.error("Telegram 发送失败: %s", e)
        return False


def send_dingtalk(message: str) -> bool:
    """发送钉钉通知"""
    config = get_settings().get("notification", {}).get("dingtalk", {})
    if not config.get("enabled"):
        return False

    webhook_url = config.get("webhook_url", "")
    if not webhook_url:
        logger.warning("钉钉 Webhook 未配置")
        return False

    try:
        resp = requests.post(
            webhook_url,
            json={"msgtype": "text", "text": {"content": message}},
            timeout=10,
        )
        resp.raise_for_status()
        logger.info("钉钉通知已发送")
        return True
    except Exception as e:
        logger.error("钉钉发送失败: %s", e)
        return False


def format_signal_message(signal: TradeSignal) -> str:
    """将交易信号格式化为通知消息"""
    emoji_map = {
        "STRONG_BUY": "🟢🟢",
        "BUY": "🟢",
        "LIGHT_BUY": "🟡🟢",
        "HOLD": "⚪",
        "SELL": "🔴",
        "STRONG_SELL": "🔴🔴",
        "CLOSE_ALL": "🚨",
    }
    emoji = emoji_map.get(signal.action.value, "")

    return (
        f"{emoji} *{signal.symbol}* - {signal.action.value}\n"
        f"📊 综合评分: {signal.total_score:+.1f}\n"
        f"  技术指标: {signal.technical_score:+.1f}\n"
        f"  资金流向: {signal.fund_flow_score:+.1f}\n"
        f"  链上数据: {signal.on_chain_score:+.1f}\n"
        f"  消息面: {signal.news_score:+.1f}\n"
        f"💰 建议仓位: {signal.suggested_position:.0%}"
    )


def notify_signal(signal: TradeSignal):
    """发送交易信号通知"""
    message = format_signal_message(signal)

    # 控制台输出
    logger.info("交易信号通知:\n%s", message)

    # Telegram
    send_telegram(message)

    # 钉钉
    send_dingtalk(message)


def notify_stop_loss(symbol: str, reason: str, pnl: float, pnl_pct: float):
    """发送止损通知"""
    message = (
        f"🚨 *止损触发* - {symbol}\n"
        f"原因: {reason}\n"
        f"盈亏: {pnl:+.2f} ({pnl_pct:+.2f}%)"
    )
    logger.warning("止损通知:\n%s", message)
    send_telegram(message)
    send_dingtalk(message)


def notify_take_profit(symbol: str, level_pct: float, sell_qty: float, pnl: float):
    """发送止盈通知"""
    message = (
        f"💰 *止盈触发* - {symbol}\n"
        f"档位: {level_pct:.0f}%\n"
        f"卖出数量: {sell_qty:.4f}\n"
        f"盈利: {pnl:+.2f}"
    )
    logger.info("止盈通知:\n%s", message)
    send_telegram(message)
    send_dingtalk(message)
