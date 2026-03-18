"""
使用说明页面
"""
import streamlit as st


def render():
    st.title("❓ 使用说明")

    st.markdown("""
    ## 快速开始

    ### 1. 环境准备

    ```bash
    cd ~/PycharmProjects/crypto_quant_model
    source .venv/bin/activate
    ```

    确保以下服务已启动：
    - **MySQL**: 默认已在本机运行
    - **Redis**: `brew services start redis`

    ### 2. 配置 API Key

    编辑 `config/settings.yaml`，填入以下配置：

    | 配置项 | 说明 | 是否必须 |
    |--------|------|----------|
    | `exchange.api_key` / `api_secret` | Binance API Key | 实盘必须，模拟可跳过 |
    | `ai.api_key` | Claude API Key | 消息面 AI 评估必须 |
    | `news_sources.cryptopanic.api_key` | CryptoPanic API Key | 新闻采集（免费注册） |
    | `macro.fred.api_key` | FRED API Key | 宏观数据（免费注册） |
    | `notification.telegram.*` | Telegram Bot Token | 可选，用于通知 |

    > 注意：`settings.yaml` 已在 `.gitignore` 中，不会被提交到 Git。

    ### 3. 初始化数据库

    ```bash
    python main.py init
    ```

    这会创建 `crypto_quant` 数据库和所有数据表。

    ### 4. 采集数据

    ```bash
    python main.py fetch
    ```

    首次运行会采集最近 30 天的历史 K 线数据、当前资金费率、恐惧贪婪指数、新闻等。

    ### 5. 生成交易信号

    ```bash
    python main.py signal
    ```

    基于已采集的数据，运行四维分析（技术/资金/链上/消息面），输出综合评分和交易建议。

    ### 6. 启动看板

    ```bash
    streamlit run dashboard/app.py
    ```

    浏览器会自动打开 `http://localhost:8501`。

    ### 7. 完整自动运行

    ```bash
    python main.py run
    ```

    启动调度器，按以下频率自动采集和分析：
    - 每 1 分钟：更新 K 线
    - 每 5 分钟：更新资金费率/OI
    - 每 1 小时：更新链上数据 + 新闻 + 生成信号

    ---

    ## 看板页面说明

    ### 🏠 总览
    系统状态一览：最新综合评分、各维度分数、投资组合概况、数据采集状态。
    **建议**：每次打开看板先看这里，快速了解系统运行状态。

    ### 📈 技术指标
    K 线图 + 所有技术指标可视化：
    - **价格走势**：收盘价 + MA7/MA20/MA50 + 布林带
    - **MACD**：DIF/DEA/柱状图
    - **RSI**：超买（>70）/ 超卖（<30）提示
    - **KDJ**：K/D/J 三线
    - **成交量**：柱状图
    - **ATR**：波动率

    可切换不同交易对和时间周期。

    ### 💰 资金流向
    - **资金费率**：正值=多头付费（市场偏多），过高时警惕过热
    - **未平仓合约 (OI)**：OI 上升+价格上涨=趋势健康
    - **多空比**：极端偏多（>2.0）小心反转
    - **净流入**：大量流入交易所=抛压预期

    ### 🔗 链上数据
    - **恐惧贪婪指数**（免费）：0-100，反向指标
    - **MVRV/SOPR/NUPL/NVT**（付费 API）：需启用 Glassnode

    ### 📰 消息面
    新闻列表 + AI 评分。每条新闻会被 Claude 打分 (-100~+100)。
    支持按类别和时间范围筛选。

    ### ⚖️ 交易信号
    综合评分趋势图 + 历史信号列表。颜色编码：
    - 🟢 绿色：看多信号
    - 🔴 红色：看空信号

    ### 🛡️ 风控状态
    风控参数总览 + 实时状态（冷静期、连续亏损计数、当日盈亏）。
    近期止损/止盈记录。

    ### 📋 交易记录
    所有交易的完整历史，包含胜率、累计盈亏趋势图。

    ---

    ## 评分体系说明

    ### 四维分析权重（默认）

    | 维度 | 权重 | 数据来源 |
    |------|------|----------|
    | 技术指标 | 30% | K 线数据计算 |
    | 资金流向 | 25% | 交易所 API |
    | 链上数据 | 20% | Alternative.me + Glassnode |
    | AI 消息面 | 25% | 新闻 + Claude API |

    ### 总分 → 动作映射

    | 分数区间 | 动作 | 仓位建议 |
    |----------|------|----------|
    | +70 ~ +100 | 强烈看多 | 80-100% |
    | +40 ~ +69 | 看多 | 50-80% |
    | +10 ~ +39 | 轻度看多 | 20-50% |
    | -10 ~ +9 | 观望 | 保持不变 |
    | -40 ~ -11 | 看空 | 减至 10-20% |
    | -70 ~ -41 | 强烈看空 | 减至 0-10% |
    | -100 ~ -71 | 极度看空 | 清仓 |

    ### 风控铁律

    1. **硬止损 -8%**：无条件执行，不可人为覆盖
    2. **移动止损 -5%**：从最高盈利点回落 5% 触发
    3. **分批止盈**：10%/20%/40% 各卖 25%，最后 25% 靠移动止损
    4. **日损上限 -5%**：达到后当日暂停交易
    5. **金字塔加仓**：仅盈利时加仓，亏损绝不加仓

    ---

    ## 配置文件说明

    | 文件 | 用途 |
    |------|------|
    | `config/settings.yaml` | API Key、数据库连接、调度频率（**不提交 Git**） |
    | `config/settings.example.yaml` | 配置模板（已提交 Git，供参考） |
    | `config/scoring_weights.yaml` | 评分权重、动态权重、动作映射 |
    | `config/risk_params.yaml` | 止盈止损参数、仓位限制 |
    | `config/symbols.yaml` | 监控的交易对列表 |

    修改配置后无需重启看板，刷新页面即可生效（评分和风控配置会重新加载）。

    ---

    ## 常见问题

    **Q: 看板没有数据怎么办？**
    A: 先运行 `python main.py fetch` 采集数据，再运行 `python main.py signal` 生成信号。

    **Q: AI 消息面评估没有分数？**
    A: 需要在 `settings.yaml` 中配置 Claude API Key。没有 Key 时新闻只会被采集，不会评分。

    **Q: 如何添加新的交易对？**
    A: 编辑 `config/symbols.yaml`，添加条目并设置 `enabled: true`。

    **Q: 看板和自动交易可以同时运行吗？**
    A: 可以。在一个终端运行 `python main.py run`（自动采集+信号），在另一个终端运行 `streamlit run dashboard/app.py`（看板）。
    """)
