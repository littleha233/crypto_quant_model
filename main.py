"""
加密货币量化交易系统 - 主入口
支持模式：数据采集、信号生成、完整运行、初始化数据库
"""
import argparse
import sys
import time

from apscheduler.schedulers.blocking import BlockingScheduler

from src.utils.config import get_settings, get_enabled_symbols
from src.utils.logger import get_logger

logger = get_logger("main")


def init_db():
    """初始化数据库"""
    from src.utils.db import init_database
    init_database()
    logger.info("数据库初始化完成")


def fetch_data():
    """运行一次数据采集"""
    from src.data.kline_fetcher import fetch_all_symbols as fetch_klines
    from src.data.funding_fetcher import fetch_all_symbols as fetch_funding
    from src.data.onchain_fetcher import fetch_all_symbols as fetch_onchain
    from src.data.news_fetcher import fetch_and_save as fetch_news

    logger.info("=== 开始数据采集 ===")
    fetch_klines()
    fetch_funding()
    fetch_onchain()
    fetch_news()
    logger.info("=== 数据采集完成 ===")


def generate_signals():
    """运行一次信号生成"""
    from src.scoring.signal_generator import generate_all_signals
    from src.execution.notifier import notify_signal

    logger.info("=== 开始信号生成 ===")
    signals = generate_all_signals()
    for signal in signals:
        notify_signal(signal)
    logger.info("=== 信号生成完成: %d 个 ===", len(signals))
    return signals


def run_risk_check(portfolio):
    """运行风控检查"""
    from src.risk.risk_manager import RiskGuard
    from src.execution.notifier import notify_stop_loss, notify_take_profit
    from src.execution.order_executor import execute_order
    from src.models import Order, Side

    guard = RiskGuard()
    actions = guard.check_positions(portfolio.positions)

    for action in actions:
        if action["type"] == "stop_loss":
            pos = action["position"]
            pnl = portfolio.close_position(pos.symbol, pos.current_price)
            pnl_pct = (pos.current_price - pos.entry_price) / pos.entry_price * 100
            notify_stop_loss(pos.symbol, action["reason"], pnl, pnl_pct)
            guard.trigger_cooldown(pos.symbol, action["reason"])
            guard.record_loss()

        elif action["type"] == "take_profit":
            symbol = action["symbol"]
            if symbol not in portfolio.positions:
                continue
            pos = portfolio.positions[symbol]
            pnl = portfolio.close_position(symbol, pos.current_price, action["sell_quantity"])
            notify_take_profit(symbol, action["level_pct"], action["sell_quantity"], pnl)
            guard.reset_loss_count()
            # 记录已执行的止盈档位（用 level_pct 标识，保证幂等性）
            if symbol in portfolio.positions:
                portfolio.positions[symbol].take_profit_levels.append(
                    (action["level_pct"], action["sell_quantity"])
                )

    return actions


def _fetch_klines_and_risk_check(portfolio):
    """先更新K线和价格，再执行风控检查"""
    from src.data.kline_fetcher import fetch_all_symbols as fetch_klines
    from src.data.kline_fetcher import get_latest_prices

    fetch_klines()

    # 用最新价格更新持仓
    prices = get_latest_prices()
    if prices:
        portfolio.update_prices(prices)

    # 风控检查（使用同一个 portfolio 对象）
    if portfolio.positions:
        actions = run_risk_check(portfolio)
        if actions:
            logger.info("风控检查触发 %d 个操作", len(actions))


def start_scheduler():
    """启动定时调度器"""
    from src.data.funding_fetcher import fetch_all_symbols as fetch_funding
    from src.data.onchain_fetcher import fetch_all_symbols as fetch_onchain
    from src.data.news_fetcher import fetch_and_save as fetch_news
    from src.execution.portfolio import Portfolio

    scheduler_config = get_settings().get("scheduler", {})
    portfolio = Portfolio.restore(default_capital=10000)
    logger.info("投资组合已恢复: cash=%.2f, positions=%d, total=%.2f",
                portfolio.cash, len(portfolio.positions), portfolio.total_value)

    scheduler = BlockingScheduler()

    # 每分钟：K线 + 价格更新 + 止盈止损检查
    scheduler.add_job(
        lambda: _fetch_klines_and_risk_check(portfolio),
        "interval",
        seconds=scheduler_config.get("kline_interval", 60),
        id="kline_and_risk_check",
        name="K线采集+风控检查",
    )

    # 每 5 分钟：资金流向
    scheduler.add_job(
        fetch_funding,
        "interval",
        seconds=scheduler_config.get("fund_flow_interval", 300),
        id="funding_fetch",
        name="资金流向采集",
    )

    # 每小时：链上数据 + 新闻 + 综合评分
    scheduler.add_job(
        fetch_onchain,
        "interval",
        seconds=scheduler_config.get("on_chain_interval", 3600),
        id="onchain_fetch",
        name="链上数据采集",
    )

    scheduler.add_job(
        fetch_news,
        "interval",
        seconds=scheduler_config.get("news_interval", 3600),
        id="news_fetch",
        name="新闻采集",
    )

    scheduler.add_job(
        generate_signals,
        "interval",
        seconds=scheduler_config.get("scoring_interval", 3600),
        id="signal_gen",
        name="信号生成",
    )

    # 每日：投资组合快照 + 日损重置
    scheduler.add_job(
        portfolio.save_snapshot,
        "cron",
        hour=0, minute=0,
        id="daily_snapshot",
        name="每日快照",
    )

    scheduler.add_job(
        portfolio.reset_daily,
        "cron",
        hour=0, minute=0,
        id="daily_reset",
        name="日损重置",
    )

    logger.info("调度器已启动，监控交易对: %s", [s["symbol"] for s in get_enabled_symbols()])
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("调度器已停止")


def main():
    parser = argparse.ArgumentParser(description="加密货币量化交易系统")
    parser.add_argument(
        "command",
        choices=["init", "fetch", "signal", "run", "backtest"],
        help="init=初始化数据库, fetch=采集数据, signal=生成信号, run=完整运行, backtest=回测",
    )
    parser.add_argument("--dry-run", action="store_true", default=True, help="模拟模式（默认）")

    args = parser.parse_args()

    logger.info("启动命令: %s", args.command)

    if args.command == "init":
        init_db()
    elif args.command == "fetch":
        fetch_data()
    elif args.command == "signal":
        generate_signals()
    elif args.command == "run":
        start_scheduler()
    elif args.command == "backtest":
        logger.info("回测功能待开发（P6 阶段）")


if __name__ == "__main__":
    main()
