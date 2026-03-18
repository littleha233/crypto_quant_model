"""
总览页面 - 系统状态、综合评分、持仓概览
"""
import streamlit as st
import pandas as pd
from datetime import datetime

from src.utils.db import fetch_all, fetch_one
from src.utils.config import get_enabled_symbols


def render():
    st.title("🏠 系统总览")

    # ---- 顶部指标卡片 ----
    col1, col2, col3, col4 = st.columns(4)

    # 最新综合评分
    for sym_config in get_enabled_symbols():
        symbol = sym_config["symbol"]
        latest_signal = fetch_one(
            "SELECT * FROM trade_signals WHERE symbol = %s ORDER BY timestamp DESC LIMIT 1",
            (symbol,),
        )
        if latest_signal:
            with col1:
                score = float(latest_signal["total_score"])
                st.metric(
                    label=f"{symbol} 综合评分",
                    value=f"{score:+.1f}",
                    delta=latest_signal["action"],
                )
            with col2:
                st.metric("技术指标", f"{float(latest_signal['technical_score']):+.1f}")
            with col3:
                st.metric("资金流向", f"{float(latest_signal['fund_flow_score']):+.1f}")
            with col4:
                st.metric("消息面", f"{float(latest_signal['news_score']):+.1f}")
            break  # 只显示第一个交易对

    st.markdown("---")

    # ---- 最近信号列表 ----
    st.subheader("📡 最近交易信号")
    signals = fetch_all(
        """
        SELECT symbol, timestamp, total_score, technical_score,
               fund_flow_score, on_chain_score, news_score, action, suggested_position
        FROM trade_signals
        ORDER BY timestamp DESC
        LIMIT 20
        """,
    )

    if signals:
        df = pd.DataFrame(signals)
        df["timestamp"] = pd.to_datetime(df["timestamp"])

        # 颜色标注
        def color_action(val):
            colors = {
                "STRONG_BUY": "background-color: #00c853",
                "BUY": "background-color: #69f0ae",
                "LIGHT_BUY": "background-color: #b9f6ca",
                "HOLD": "background-color: #eeeeee",
                "SELL": "background-color: #ff8a80",
                "STRONG_SELL": "background-color: #ff1744",
                "CLOSE_ALL": "background-color: #d50000; color: white",
            }
            return colors.get(val, "")

        styled = df.style.map(color_action, subset=["action"])
        st.dataframe(styled, use_container_width=True, hide_index=True)
    else:
        st.info("暂无信号数据。请先运行 `python main.py fetch && python main.py signal` 采集数据并生成信号。")

    # ---- 投资组合快照 ----
    st.subheader("💼 投资组合")
    snapshot = fetch_one(
        "SELECT * FROM portfolio_snapshot ORDER BY snapshot_date DESC LIMIT 1",
    )
    if snapshot:
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("总资产", f"${float(snapshot['total_value']):,.2f}")
        with col2:
            st.metric("可用现金", f"${float(snapshot['cash']):,.2f}")
        with col3:
            pnl = float(snapshot["daily_pnl_pct"])
            st.metric("当日盈亏", f"{pnl:+.2f}%")
    else:
        st.info("暂无投资组合数据。")

    # ---- 数据采集状态 ----
    st.subheader("📡 数据采集状态")
    # (表名, 显示名, 时间列名)
    tables_info = [
        ("kline", "K线数据", "open_time"),
        ("fund_flow", "资金流向", "timestamp"),
        ("on_chain", "链上数据", "timestamp"),
        ("news_sentiment", "新闻数据", "event_time"),
        ("trade_signals", "交易信号", "timestamp"),
        ("trades", "交易记录", "opened_at"),
    ]
    status_data = []
    for table, name, time_col in tables_info:
        try:
            row = fetch_one(f"SELECT COUNT(*) as cnt, MAX(`{time_col}`) as latest FROM `{table}`")
        except Exception:
            row = None
        status_data.append({
            "数据表": name,
            "记录数": row["cnt"] if row else 0,
            "最新时间": str(row.get("latest", "无数据")) if row else "无数据",
        })

    st.dataframe(pd.DataFrame(status_data), use_container_width=True, hide_index=True)
