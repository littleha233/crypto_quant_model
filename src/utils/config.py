"""
配置加载工具 - 从 YAML 文件加载所有配置
"""
import os
from pathlib import Path
from typing import Any

import yaml


_config_cache: dict[str, Any] = {}

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


def load_yaml(file_path: str | Path) -> dict:
    """加载单个 YAML 文件"""
    with open(file_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def get_config(name: str = "settings", reload: bool = False) -> dict:
    """
    获取配置，支持缓存。
    name: 配置文件名（不含 .yaml 后缀）
    """
    if name not in _config_cache or reload:
        file_path = CONFIG_DIR / f"{name}.yaml"
        if not file_path.exists():
            raise FileNotFoundError(f"配置文件不存在: {file_path}")
        _config_cache[name] = load_yaml(file_path)
    return _config_cache[name]


def get_settings() -> dict:
    return get_config("settings")


def get_scoring_weights() -> dict:
    return get_config("scoring_weights")


def get_risk_params() -> dict:
    return get_config("risk_params")


def get_symbols() -> dict:
    return get_config("symbols")


def get_enabled_symbols() -> list[dict]:
    """获取所有启用的交易对"""
    symbols_config = get_symbols()
    return [s for s in symbols_config.get("symbols", []) if s.get("enabled")]


def get_db_config() -> dict:
    return get_settings().get("database", {})


def get_redis_config() -> dict:
    return get_settings().get("redis", {})


def get_exchange_config() -> dict:
    return get_settings().get("exchange", {})


def get_ai_config() -> dict:
    return get_settings().get("ai", {})
