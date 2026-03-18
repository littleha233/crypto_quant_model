"""
交易信号页面 - 信号历史 + 评分趋势
"""
import streamlit as st
import pandas as pd

from src.utils.db import fetch_all
from src.utils.config import get_enabled_symbols


def render():
    st.title("⚖️ 交易信号")

    symbols = [s["symbol"] for s in get_enabled_symbols()]
    col1, col2 = st.columns(2)
    with col1:
        symbol = st.selectbox("交易对", symbols, index=0)
    with col2:
        limit = st.selectbox("显示条数", [50, 100, 200], index=0)

    rows = fetch_all(
        """
        SELECT timestamp, total_score, technical_score, fund_flow_score,
               on_chain_score, news_score, action, suggested_position
        FROM trade_signals WHERE symbol = %s
        ORDER BY timestamp DESC LIMIT %s
        """,
        (symbol, limit),
    )

    if not rows:
        st.warning(f"暂无 {symbol} 交易信号。")
        return

    df = pd.DataFrame(rows).sort_values("timestamp").reset_index(drop=True)

    # ---- 综合评分趋势 ----
    st.subheader("综合评分趋势")
    score_data = pd.DataFrame({
        "时间": df["timestamp"],
        "总分": df["total_score"].astype(float),
        "技术": df["technical_score"].astype(float),
        "资金": df["fund_flow_score"].astype(float),
        "链上": df["on_chain_score"].astype(float),
        "消息": df["news_score"].astype(float),
    }).set_index("时间")
    st.line_chart(score_data)

    # ---- 动作分布 ----
    st.subheader("信号动作分布")
    action_counts = df["action"].value_counts()
    st.bar_chart(action_counts)

    # ---- 信号详情表 ----
    st.subheader("信号详情")

    def color_score(val):
        v = float(val)
        if v >= 40:
            return "background-color: #00c853; color: white"
        elif v >= 10:
            return "background-color: #b9f6ca"
        elif v >= -10:
            return ""
        elif v >= -40:
            return "background-color: #ff8a80"
        else:
            return "background-color: #ff1744; color: white"

    display_df = df[["timestamp", "total_score", "technical_score", "fund_flow_score",
                      "on_chain_score", "news_score", "action", "suggested_position"]].copy()
    display_df = display_df.sort_values("timestamp", ascending=False)

    score_cols = ["total_score", "technical_score", "fund_flow_score", "on_chain_score", "news_score"]
    styled = display_df.style.map(color_score, subset=score_cols)
    st.dataframe(styled, use_container_width=True, hide_index=True)
