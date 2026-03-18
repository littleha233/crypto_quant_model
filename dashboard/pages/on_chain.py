"""
链上数据页面
"""
import streamlit as st
import pandas as pd

from src.utils.db import fetch_all
from src.utils.config import get_enabled_symbols


def render():
    st.title("🔗 链上数据分析")

    symbols = [s["symbol"] for s in get_enabled_symbols()]
    symbol = st.selectbox("交易对", symbols, index=0)

    rows = fetch_all(
        """
        SELECT timestamp, active_addresses, new_addresses,
               mvrv, sopr, nupl, nvt, fear_greed_index
        FROM on_chain WHERE symbol = %s
        ORDER BY timestamp DESC LIMIT 200
        """,
        (symbol,),
    )

    if not rows:
        st.warning(f"暂无 {symbol} 链上数据。")
        return

    df = pd.DataFrame(rows).sort_values("timestamp").reset_index(drop=True)

    # ---- 恐惧贪婪指数 ----
    latest = df.iloc[-1]
    fgi = int(latest["fear_greed_index"])

    st.subheader("恐惧贪婪指数")
    col1, col2 = st.columns([1, 3])
    with col1:
        if fgi >= 80:
            label = "极度贪婪 🔴"
        elif fgi >= 60:
            label = "贪婪 🟠"
        elif fgi >= 40:
            label = "中性 🟡"
        elif fgi >= 20:
            label = "恐惧 🟢"
        else:
            label = "极度恐惧 🟢🟢"
        st.metric("当前值", f"{fgi}", delta=label)

    with col2:
        fgi_data = pd.DataFrame({
            "时间": df["timestamp"],
            "恐惧贪婪指数": df["fear_greed_index"].astype(int),
        }).set_index("时间")
        st.line_chart(fgi_data)

    st.markdown("---")

    # ---- 付费指标（如有数据则显示） ----
    has_paid_data = float(latest["mvrv"]) != 0 or float(latest["sopr"]) != 0

    if has_paid_data:
        st.subheader("链上核心指标")

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            mvrv = float(latest["mvrv"])
            st.metric("MVRV", f"{mvrv:.4f}",
                       delta="高估" if mvrv > 2.5 else "低估" if mvrv < 1 else "合理")
        with col2:
            st.metric("SOPR", f"{float(latest['sopr']):.6f}")
        with col3:
            st.metric("NUPL", f"{float(latest['nupl']):.6f}")
        with col4:
            st.metric("NVT", f"{float(latest['nvt']):.4f}")

        # MVRV 趋势
        st.subheader("MVRV 趋势")
        mvrv_data = pd.DataFrame({
            "时间": df["timestamp"],
            "MVRV": df["mvrv"].astype(float),
        }).set_index("时间")
        mvrv_filtered = mvrv_data[mvrv_data["MVRV"] != 0]
        if not mvrv_filtered.empty:
            st.line_chart(mvrv_filtered)
    else:
        st.info(
            "💡 MVRV/SOPR/NUPL/NVT 等高级链上指标需要付费 API（Glassnode/CryptoQuant）。\n\n"
            "在 `config/settings.yaml` 中启用相关数据源并填入 API Key 即可。"
        )

    # ---- 原始数据 ----
    with st.expander("查看原始数据"):
        st.dataframe(df, use_container_width=True, hide_index=True)
