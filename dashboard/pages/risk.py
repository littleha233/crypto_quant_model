"""
风控状态页面
"""
import streamlit as st
import pandas as pd

from src.utils.config import get_risk_params
from src.utils.db import fetch_all, fetch_one
from src.utils.redis_client import cache_get


def render():
    st.title("🛡️ 风控状态")

    params = get_risk_params()

    # ---- 风控参数总览 ----
    st.subheader("风控参数配置")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("**止损规则**")
        sl = params.get("stop_loss", {})
        st.text(f"硬止损: -{sl.get('hard_stop_pct', 8)}%")
        st.text(f"移动止损: -{sl.get('trailing_stop_pct', 5)}%")
        st.text(f"ATR 倍数: {sl.get('atr_multiplier', 2)}x")

    with col2:
        st.markdown("**仓位控制**")
        pos = params.get("position", {})
        st.text(f"单币上限: {pos.get('max_single_position', 0.2):.0%}")
        st.text(f"总仓位上限: {pos.get('max_total_exposure', 0.8):.0%}")
        st.text(f"日损上限: -{pos.get('max_daily_loss_pct', 5)}%")

    with col3:
        st.markdown("**止盈档位**")
        tp = params.get("take_profit", {}).get("levels", [])
        for level in tp:
            st.text(f"+{level['profit_pct']}% → 卖出 {level['sell_ratio']:.0%}")
        st.text("剩余 → 移动止损保护")

    st.markdown("---")

    # ---- 实时风控状态 ----
    st.subheader("实时风控状态")

    col1, col2, col3 = st.columns(3)

    with col1:
        # 冷静期检查
        cooldown_status = "正常 ✅"
        from src.utils.config import get_enabled_symbols
        for sym in get_enabled_symbols():
            cd = cache_get(f"risk:cooldown:{sym['symbol']}")
            if cd:
                cooldown_status = f"冷静期中 ⏸️ ({sym['symbol']})"
                break
        st.metric("冷静期", cooldown_status)

    with col2:
        # 连续亏损
        losses = cache_get("risk:consecutive_losses")
        max_losses = params.get("emergency", {}).get("max_consecutive_losses", 3)
        loss_count = int(losses) if losses else 0
        st.metric("连续亏损", f"{loss_count}/{max_losses}")

    with col3:
        # 当日盈亏
        snapshot = fetch_one(
            "SELECT daily_pnl_pct FROM portfolio_snapshot ORDER BY snapshot_date DESC LIMIT 1"
        )
        daily_pnl = float(snapshot["daily_pnl_pct"]) if snapshot else 0
        max_daily = pos.get("max_daily_loss_pct", 5)
        st.metric("当日盈亏", f"{daily_pnl:+.2f}%", delta=f"上限 -{max_daily}%")

    st.markdown("---")

    # ---- 近期止损/止盈记录 ----
    st.subheader("近期平仓记录")
    closed = fetch_all(
        """
        SELECT symbol, side, price, quantity, pnl, pnl_pct, status, opened_at, closed_at
        FROM trades
        WHERE status IN ('CLOSED', 'STOPPED')
        ORDER BY closed_at DESC
        LIMIT 20
        """,
    )
    if closed:
        df = pd.DataFrame(closed)

        def color_pnl(val):
            v = float(val)
            if v > 0:
                return "color: green"
            elif v < 0:
                return "color: red"
            return ""

        styled = df.style.map(color_pnl, subset=["pnl", "pnl_pct"])
        st.dataframe(styled, use_container_width=True, hide_index=True)
    else:
        st.info("暂无平仓记录。")

    # ---- 金字塔加仓规则 ----
    with st.expander("金字塔加仓规则"):
        pyramid = params.get("pyramid", {})
        st.markdown(f"""
        | 条件 | 加仓比例 |
        |------|----------|
        | 首次建仓 | {pyramid.get('first_entry', 0.4):.0%} |
        | 盈利 5% | +{pyramid.get('add_at_profit_5pct', 0.3):.0%} |
        | 盈利 10% | +{pyramid.get('add_at_profit_10pct', 0.3):.0%} |

        **规则**: 仅在盈利时加仓，亏损时绝不加仓。
        """)
