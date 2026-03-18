"""
交易记录页面
"""
import streamlit as st
import pandas as pd

from src.utils.db import fetch_all


def render():
    st.title("📋 交易记录")

    # ---- 筛选 ----
    col1, col2 = st.columns(2)
    with col1:
        status = st.selectbox("状态", ["全部", "OPEN", "CLOSED", "STOPPED"])
    with col2:
        limit = st.selectbox("显示条数", [50, 100, 200], index=0)

    # ---- 查询 ----
    if status == "全部":
        rows = fetch_all(
            "SELECT * FROM trades ORDER BY opened_at DESC LIMIT %s",
            (limit,),
        )
    else:
        rows = fetch_all(
            "SELECT * FROM trades WHERE status = %s ORDER BY opened_at DESC LIMIT %s",
            (status, limit),
        )

    if not rows:
        st.info("暂无交易记录。")
        return

    df = pd.DataFrame(rows)

    # ---- 汇总统计 ----
    st.subheader("交易统计")
    closed_df = df[df["status"].isin(["CLOSED", "STOPPED"])]

    if not closed_df.empty:
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            total_trades = len(closed_df)
            st.metric("已完成交易", total_trades)
        with col2:
            win_trades = len(closed_df[closed_df["pnl"].astype(float) > 0])
            win_rate = win_trades / total_trades * 100 if total_trades > 0 else 0
            st.metric("胜率", f"{win_rate:.1f}%")
        with col3:
            total_pnl = closed_df["pnl"].astype(float).sum()
            st.metric("总盈亏", f"${total_pnl:+,.2f}")
        with col4:
            avg_pnl_pct = closed_df["pnl_pct"].astype(float).mean()
            st.metric("平均盈亏", f"{avg_pnl_pct:+.2f}%")

    st.markdown("---")

    # ---- 盈亏趋势 ----
    if not closed_df.empty:
        st.subheader("累计盈亏趋势")
        pnl_series = closed_df.sort_values("closed_at")
        cumulative = pnl_series["pnl"].astype(float).cumsum()
        pnl_chart = pd.DataFrame({
            "时间": pnl_series["closed_at"].values,
            "累计盈亏": cumulative.values,
        }).set_index("时间")
        st.line_chart(pnl_chart)

    # ---- 交易明细 ----
    st.subheader("交易明细")
    display_cols = ["symbol", "side", "price", "quantity", "pnl", "pnl_pct", "status", "opened_at", "closed_at"]
    available_cols = [c for c in display_cols if c in df.columns]
    display_df = df[available_cols].copy()

    def color_pnl(val):
        try:
            v = float(val)
            if v > 0:
                return "color: green"
            elif v < 0:
                return "color: red"
        except (ValueError, TypeError):
            pass
        return ""

    pnl_cols = [c for c in ["pnl", "pnl_pct"] if c in display_df.columns]
    if pnl_cols:
        styled = display_df.style.map(color_pnl, subset=pnl_cols)
        st.dataframe(styled, use_container_width=True, hide_index=True)
    else:
        st.dataframe(display_df, use_container_width=True, hide_index=True)
