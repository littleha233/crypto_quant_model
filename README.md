# Crypto Quant Model

加密货币量化交易系统 —— 多维度指标分析 + AI 消息面评估 + 严格风控。

## 技术栈

- Python 3.12
- MySQL 9.x
- Redis
- ccxt (Binance)
- TA-Lib + pandas-ta
- Claude API (消息面评估)
- Streamlit (可视化看板)

## 快速开始

```bash
# 1. 创建虚拟环境
python3.12 -m venv .venv
source .venv/bin/activate

# 2. 安装依赖
brew install ta-lib redis
pip install -r requirements.txt

# 3. 配置
cp config/settings.example.yaml config/settings.yaml
# 编辑 settings.yaml 填入真实配置

# 4. 初始化数据库
python -c "from src.utils.db import init_database; init_database()"

# 5. 启动 Redis
brew services start redis
```

## 项目结构

```
config/          # 配置文件 (YAML)
src/
  data/          # L1: 数据采集层
  indicators/    # L2: 指标计算层
  ai/            # L3: AI 消息面评估层
  scoring/       # L4: 综合评分层
  risk/          # L5: 风控层
  execution/     # L6: 执行层
  utils/         # 工具模块
backtest/        # 回测框架
dashboard/       # Streamlit 可视化
scripts/         # 数据库初始化、历史回填等脚本
tests/           # 单元测试
```
