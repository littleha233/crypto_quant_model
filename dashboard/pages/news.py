"""
消息面页面 - 新闻列表 + AI 评分
"""
import streamlit as st
import pandas as pd

from src.utils.db import fetch_all


def render():
    st.title("📰 消息面分析")

    # ---- 筛选 ----
    col1, col2 = st.columns(2)
    with col1:
        category = st.selectbox("类别筛选", [
            "全部", "monetary_policy", "regulation", "macro_data",
            "industry", "geopolitics", "institutional", "technical",
        ])
    with col2:
        hours = st.selectbox("时间范围", [24, 48, 72, 168], format_func=lambda h: f"最近 {h} 小时")

    # ---- 查询数据 ----
    if category == "全部":
        rows = fetch_all(
            """
            SELECT event_text, source, event_time, ai_score, confidence,
                   timeframe, category, reasoning, model_used
            FROM news_sentiment
            WHERE event_time >= DATE_SUB(NOW(), INTERVAL %s HOUR)
            ORDER BY event_time DESC
            LIMIT 100
            """,
            (hours,),
        )
    else:
        rows = fetch_all(
            """
            SELECT event_text, source, event_time, ai_score, confidence,
                   timeframe, category, reasoning, model_used
            FROM news_sentiment
            WHERE event_time >= DATE_SUB(NOW(), INTERVAL %s HOUR)
              AND category = %s
            ORDER BY event_time DESC
            LIMIT 100
            """,
            (hours, category),
        )

    if not rows:
        st.info("暂无新闻数据。")
        return

    df = pd.DataFrame(rows)

    # ---- 评分分布 ----
    scored = df[df["ai_score"] != 0]
    if not scored.empty:
        st.subheader("AI 评分分布")
        col1, col2, col3 = st.columns(3)
        with col1:
            avg_score = scored["ai_score"].astype(int).mean()
            st.metric("平均评分", f"{avg_score:+.1f}")
        with col2:
            bullish = len(scored[scored["ai_score"].astype(int) > 0])
            st.metric("利好新闻", f"{bullish} 条")
        with col3:
            bearish = len(scored[scored["ai_score"].astype(int) < 0])
            st.metric("利空新闻", f"{bearish} 条")

        score_dist = pd.DataFrame({
            "时间": scored["event_time"],
            "AI评分": scored["ai_score"].astype(int),
        }).set_index("时间")
        st.bar_chart(score_dist)

    st.markdown("---")

    # ---- 新闻列表 ----
    st.subheader(f"新闻列表（共 {len(df)} 条）")

    for _, row in df.iterrows():
        score = int(row["ai_score"]) if row["ai_score"] else 0
        confidence = float(row["confidence"]) if row["confidence"] else 0

        if score > 30:
            icon = "🟢"
        elif score > 0:
            icon = "🟡"
        elif score == 0:
            icon = "⚪"
        elif score > -30:
            icon = "🟠"
        else:
            icon = "🔴"

        with st.container():
            col1, col2 = st.columns([4, 1])
            with col1:
                st.markdown(f"**{icon} {row['event_text']}**")
                meta = f"📰 {row['source']} | 🕐 {row['event_time']}"
                if row.get("category"):
                    meta += f" | 📁 {row['category']}"
                st.caption(meta)
                if row.get("reasoning"):
                    st.caption(f"💬 {row['reasoning']}")
            with col2:
                if score != 0:
                    st.metric("评分", f"{score:+d}", delta=f"置信度 {confidence:.0%}")
                else:
                    st.caption("未评分")
            st.markdown("---")
