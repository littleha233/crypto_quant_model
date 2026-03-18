"""
资金流向页面
"""
import streamlit as st
import pandas as pd

from src.utils.db import fetch_all
from src.utils.config import get_enabled_symbols


def render():
    st.title("💰 资金流向分析")

    symbols = [s["symbol"] for s in get_enabled_symbols()]
    symbol = st.selectbox("交易对", symbols, index=0)

    rows = fetch_all(
        """
        SELECT timestamp, funding_rate, open_interest, long_short_ratio,
               net_flow, exchange_inflow, exchange_outflow,
               liquidation_long, liquidation_short
        FROM fund_flow WHERE symbol = %s
        ORDER BY timestamp DESC LIMIT 200
        """,
        (symbol,),
    )

    if not rows:
        st.warning(f"暂无 {symbol} 资金流向数据。")
        return

    df = pd.DataFrame(rows).sort_values("timestamp").reset_index(drop=True)

    # ---- 当前数据卡片 ----
    latest = df.iloc[-1]
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        fr = float(latest["funding_rate"])
        color = "🟢" if fr > 0 else "🔴" if fr < 0 else "⚪"
        st.metric(f"{color} 资金费率", f"{fr:.6f}")
    with col2:
        st.metric("未平仓合约", f"{float(latest['open_interest']):,.0f}")
    with col3:
        lsr = float(latest["long_short_ratio"])
        st.metric("多空比", f"{lsr:.4f}")
    with col4:
        nf = float(latest["net_flow"])
        st.metric("净流入", f"{nf:+,.0f}")

    st.markdown("---")

    # ---- 资金费率趋势 ----
    st.subheader("资金费率趋势")
    fr_data = pd.DataFrame({
        "时间": df["timestamp"],
        "资金费率": df["funding_rate"].astype(float),
    }).set_index("时间")
    st.line_chart(fr_data)

    # ---- 未平仓合约 ----
    st.subheader("未平仓合约 (OI)")
    oi_data = pd.DataFrame({
        "时间": df["timestamp"],
        "OI": df["open_interest"].astype(float),
    }).set_index("时间")
    st.line_chart(oi_data)

    # ---- 多空比 ----
    st.subheader("多空比")
    lsr_data = pd.DataFrame({
        "时间": df["timestamp"],
        "多空比": df["long_short_ratio"].astype(float),
    }).set_index("时间")
    st.line_chart(lsr_data)

    # ---- 净流入流出 ----
    nf_vals = df["net_flow"].astype(float)
    if nf_vals.abs().sum() > 0:
        st.subheader("交易所净流入")
        nf_data = pd.DataFrame({
            "时间": df["timestamp"],
            "净流入": nf_vals,
        }).set_index("时间")
        st.bar_chart(nf_data)

    # ---- 原始数据表 ----
    with st.expander("查看原始数据"):
        st.dataframe(df, use_container_width=True, hide_index=True)
