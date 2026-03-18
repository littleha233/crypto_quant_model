"""
技术指标页面 - K线图 + 各类技术指标可视化
"""
import streamlit as st
import pandas as pd
import numpy as np

from src.utils.db import fetch_all
from src.utils.config import get_enabled_symbols
from src.indicators.technical import calculate_all_indicators


def render():
    st.title("📈 技术指标分析")

    # 交易对和时间周期选择
    symbols = [s["symbol"] for s in get_enabled_symbols()]
    col1, col2, col3 = st.columns(3)
    with col1:
        symbol = st.selectbox("交易对", symbols, index=0)
    with col2:
        timeframe = st.selectbox("时间周期", ["1h", "4h", "1d", "15m", "5m"], index=0)
    with col3:
        limit = st.selectbox("数据量", [100, 200, 500], index=1)

    # 加载数据
    rows = fetch_all(
        """
        SELECT open_time, open, high, low, close, volume
        FROM kline WHERE symbol = %s AND timeframe = %s
        ORDER BY open_time DESC LIMIT %s
        """,
        (symbol, timeframe, limit),
    )

    if not rows:
        st.warning(f"暂无 {symbol} {timeframe} K线数据。请先运行数据采集。")
        return

    df = pd.DataFrame(rows).sort_values("open_time").reset_index(drop=True)
    df = calculate_all_indicators(df)

    # ---- 价格走势 + 布林带 ----
    st.subheader("价格走势 & 布林带")
    price_data = pd.DataFrame({
        "时间": df["open_time"],
        "收盘价": df["close"].astype(float),
        "MA7": df.get("ma_7", pd.Series(dtype=float)),
        "MA20": df.get("ma_20", pd.Series(dtype=float)),
        "MA50": df.get("ma_50", pd.Series(dtype=float)),
        "布林上轨": df.get("boll_upper", pd.Series(dtype=float)),
        "布林下轨": df.get("boll_lower", pd.Series(dtype=float)),
    }).set_index("时间")
    st.line_chart(price_data)

    # ---- MACD ----
    st.subheader("MACD")
    macd_data = pd.DataFrame({
        "时间": df["open_time"],
        "DIF": df.get("macd_dif", pd.Series(dtype=float)),
        "DEA": df.get("macd_dea", pd.Series(dtype=float)),
        "柱状图": df.get("macd_hist", pd.Series(dtype=float)),
    }).set_index("时间")
    st.line_chart(macd_data)

    # ---- RSI ----
    st.subheader("RSI")
    rsi_data = pd.DataFrame({
        "时间": df["open_time"],
        "RSI": df.get("rsi", pd.Series(dtype=float)),
    }).set_index("时间")
    st.line_chart(rsi_data)

    # 超买超卖参考线说明
    rsi_last = df["rsi"].iloc[-1] if "rsi" in df.columns else None
    if rsi_last and not np.isnan(rsi_last):
        rsi_val = float(rsi_last)
        if rsi_val > 70:
            st.error(f"RSI = {rsi_val:.1f} — 超买区域，注意回调风险")
        elif rsi_val < 30:
            st.success(f"RSI = {rsi_val:.1f} — 超卖区域，关注反弹机会")
        else:
            st.info(f"RSI = {rsi_val:.1f}")

    # ---- KDJ ----
    st.subheader("KDJ")
    kdj_data = pd.DataFrame({
        "时间": df["open_time"],
        "K": df.get("kdj_k", pd.Series(dtype=float)),
        "D": df.get("kdj_d", pd.Series(dtype=float)),
        "J": df.get("kdj_j", pd.Series(dtype=float)),
    }).set_index("时间")
    st.line_chart(kdj_data)

    # ---- 成交量 ----
    st.subheader("成交量")
    vol_data = pd.DataFrame({
        "时间": df["open_time"],
        "成交量": df["volume"].astype(float),
    }).set_index("时间")
    st.bar_chart(vol_data)

    # ---- ATR ----
    st.subheader("ATR（波动率）")
    atr_data = pd.DataFrame({
        "时间": df["open_time"],
        "ATR": df.get("atr", pd.Series(dtype=float)),
    }).set_index("时间")
    st.line_chart(atr_data)

    # ---- 当前指标值汇总 ----
    st.subheader("📊 当前指标值")
    latest = df.iloc[-1]
    indicators_summary = {}
    indicator_keys = [
        "ma_7", "ma_20", "ma_50", "ema_12", "ema_26",
        "macd_dif", "macd_dea", "rsi", "kdj_k", "kdj_d", "kdj_j",
        "cci", "willr", "adx", "atr",
        "boll_upper", "boll_middle", "boll_lower", "boll_width",
        "obv", "vwap",
    ]
    for key in indicator_keys:
        val = latest.get(key)
        if val is not None and not (isinstance(val, float) and np.isnan(val)):
            indicators_summary[key] = f"{float(val):.4f}"

    col1, col2 = st.columns(2)
    items = list(indicators_summary.items())
    mid = len(items) // 2
    with col1:
        for k, v in items[:mid]:
            st.text(f"{k}: {v}")
    with col2:
        for k, v in items[mid:]:
            st.text(f"{k}: {v}")
