-- ============================================================
-- 加密货币量化交易系统 - MySQL 数据库初始化脚本
-- ============================================================

-- K线数据表
CREATE TABLE IF NOT EXISTS kline (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    open_time DATETIME NOT NULL,
    open DECIMAL(20,8) NOT NULL,
    high DECIMAL(20,8) NOT NULL,
    low DECIMAL(20,8) NOT NULL,
    close DECIMAL(20,8) NOT NULL,
    volume DECIMAL(20,8) NOT NULL,
    quote_volume DECIMAL(20,8) NOT NULL DEFAULT 0,
    UNIQUE KEY uk_kline (symbol, timeframe, open_time),
    INDEX idx_kline_time (open_time),
    INDEX idx_kline_symbol_time (symbol, open_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 技术指标缓存表
CREATE TABLE IF NOT EXISTS technical_indicators (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    timestamp DATETIME NOT NULL,
    indicator_name VARCHAR(50) NOT NULL,
    value DECIMAL(20,8),
    UNIQUE KEY uk_indicator (symbol, timeframe, timestamp, indicator_name),
    INDEX idx_indicator_time (timestamp),
    INDEX idx_indicator_name (indicator_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 资金流向表
CREATE TABLE IF NOT EXISTS fund_flow (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    timestamp DATETIME NOT NULL,
    exchange_inflow DECIMAL(20,8) DEFAULT 0,
    exchange_outflow DECIMAL(20,8) DEFAULT 0,
    net_flow DECIMAL(20,8) DEFAULT 0,
    funding_rate DECIMAL(10,6) DEFAULT 0,
    open_interest DECIMAL(20,8) DEFAULT 0,
    long_short_ratio DECIMAL(10,4) DEFAULT 0,
    liquidation_long DECIMAL(20,8) DEFAULT 0,
    liquidation_short DECIMAL(20,8) DEFAULT 0,
    UNIQUE KEY uk_fund_flow (symbol, timestamp),
    INDEX idx_fund_flow_time (timestamp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 链上数据表
CREATE TABLE IF NOT EXISTS on_chain (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    timestamp DATETIME NOT NULL,
    active_addresses INT DEFAULT 0,
    new_addresses INT DEFAULT 0,
    mvrv DECIMAL(10,4) DEFAULT 0,
    sopr DECIMAL(10,6) DEFAULT 0,
    nupl DECIMAL(10,6) DEFAULT 0,
    nvt DECIMAL(10,4) DEFAULT 0,
    fear_greed_index INT DEFAULT 0,
    UNIQUE KEY uk_on_chain (symbol, timestamp),
    INDEX idx_on_chain_time (timestamp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- AI 新闻评估表
CREATE TABLE IF NOT EXISTS news_sentiment (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    event_text TEXT NOT NULL,
    source VARCHAR(100) DEFAULT '',
    event_time DATETIME NOT NULL,
    content_hash VARCHAR(64) NOT NULL DEFAULT '' COMMENT 'SHA256(source+title+event_time) 用于去重',
    ai_score INT DEFAULT 0 COMMENT '-100 到 +100',
    confidence DECIMAL(3,2) DEFAULT 0.00,
    timeframe VARCHAR(20) DEFAULT '',
    category VARCHAR(50) DEFAULT '',
    affected_assets JSON,
    reasoning TEXT,
    model_used VARCHAR(50) DEFAULT '',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_content_hash (content_hash),
    INDEX idx_news_time (event_time),
    INDEX idx_news_category (category),
    INDEX idx_news_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 交易信号表
CREATE TABLE IF NOT EXISTS trade_signals (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    timestamp DATETIME NOT NULL,
    total_score DECIMAL(6,2) DEFAULT 0,
    technical_score DECIMAL(6,2) DEFAULT 0,
    fund_flow_score DECIMAL(6,2) DEFAULT 0,
    on_chain_score DECIMAL(6,2) DEFAULT 0,
    news_score DECIMAL(6,2) DEFAULT 0,
    action VARCHAR(20) NOT NULL,
    suggested_position DECIMAL(5,2) DEFAULT 0,
    details JSON,
    INDEX idx_signal_time (timestamp),
    INDEX idx_signal_symbol (symbol),
    INDEX idx_signal_action (action)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 交易记录表
CREATE TABLE IF NOT EXISTS trades (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    side VARCHAR(10) NOT NULL,
    price DECIMAL(20,8) NOT NULL,
    quantity DECIMAL(20,8) NOT NULL,
    signal_id BIGINT DEFAULT NULL,
    stop_loss_price DECIMAL(20,8) DEFAULT 0,
    take_profit_prices JSON,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    pnl DECIMAL(20,8) DEFAULT 0,
    pnl_pct DECIMAL(10,4) DEFAULT 0,
    opened_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    closed_at DATETIME DEFAULT NULL,
    INDEX idx_trade_symbol (symbol),
    INDEX idx_trade_status (status),
    INDEX idx_trade_opened (opened_at),
    CONSTRAINT fk_trade_signal FOREIGN KEY (signal_id) REFERENCES trade_signals(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 宏观经济日历表
CREATE TABLE IF NOT EXISTS macro_calendar (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    event_name VARCHAR(200) NOT NULL,
    event_time DATETIME NOT NULL,
    country VARCHAR(10) DEFAULT '',
    importance VARCHAR(10) DEFAULT 'MEDIUM',
    previous_value VARCHAR(50) DEFAULT '',
    forecast_value VARCHAR(50) DEFAULT '',
    actual_value VARCHAR(50) DEFAULT '',
    ai_pre_assessment INT DEFAULT NULL,
    ai_post_assessment INT DEFAULT NULL,
    INDEX idx_macro_time (event_time),
    INDEX idx_macro_importance (importance)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 每日投资组合快照表（用于风控和回测）
CREATE TABLE IF NOT EXISTS portfolio_snapshot (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    snapshot_date DATE NOT NULL,
    total_value DECIMAL(20,8) NOT NULL,
    cash DECIMAL(20,8) NOT NULL,
    positions JSON,
    daily_pnl DECIMAL(20,8) DEFAULT 0,
    daily_pnl_pct DECIMAL(10,4) DEFAULT 0,
    max_drawdown_pct DECIMAL(10,4) DEFAULT 0,
    UNIQUE KEY uk_snapshot_date (snapshot_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
