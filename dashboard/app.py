"""
加密货币量化交易系统 - Streamlit 可视化看板
"""
import sys
from pathlib import Path

# 确保项目根目录在 sys.path 中
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

st.set_page_config(
    page_title="Crypto Quant Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# 侧边栏导航
# ============================================================
st.sidebar.title("📊 Crypto Quant")
st.sidebar.markdown("---")

pages = {
    "🏠 总览": "overview",
    "📈 技术指标": "technical",
    "💰 资金流向": "fund_flow",
    "🔗 链上数据": "on_chain",
    "📰 消息面": "news",
    "⚖️ 交易信号": "signals",
    "🛡️ 风控状态": "risk",
    "📋 交易记录": "trades",
    "❓ 使用说明": "guide",
}

selected = st.sidebar.radio("导航", list(pages.keys()), label_visibility="collapsed")
page = pages[selected]

st.sidebar.markdown("---")
st.sidebar.caption("Crypto Quant Model v1.0")
st.sidebar.caption("by Nicola & cc")

# ============================================================
# 页面路由
# ============================================================
if page == "overview":
    from dashboard.pages import overview
    overview.render()
elif page == "technical":
    from dashboard.pages import technical
    technical.render()
elif page == "fund_flow":
    from dashboard.pages import fund_flow
    fund_flow.render()
elif page == "on_chain":
    from dashboard.pages import on_chain
    on_chain.render()
elif page == "news":
    from dashboard.pages import news
    news.render()
elif page == "signals":
    from dashboard.pages import signals
    signals.render()
elif page == "risk":
    from dashboard.pages import risk
    risk.render()
elif page == "trades":
    from dashboard.pages import trades
    trades.render()
elif page == "guide":
    from dashboard.pages import guide
    guide.render()
