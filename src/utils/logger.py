"""
日志工具 - 统一日志格式，支持文件和控制台输出
"""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.utils.config import get_settings, PROJECT_ROOT


_loggers: dict[str, logging.Logger] = {}


def _ensure_log_dir(log_dir: str) -> Path:
    """确保日志目录存在"""
    path = PROJECT_ROOT / log_dir
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_logger(name: str) -> logging.Logger:
    """
    获取 logger 实例。
    name: 模块名称，如 'data.kline_fetcher'
    """
    if name in _loggers:
        return _loggers[name]

    log_config = get_settings().get("logging", {})
    level = getattr(logging, log_config.get("level", "INFO").upper(), logging.INFO)
    log_dir = _ensure_log_dir(log_config.get("log_dir", "logs"))
    max_bytes = log_config.get("max_file_size", 50) * 1024 * 1024
    backup_count = log_config.get("backup_count", 30)
    console_output = log_config.get("console_output", True)

    logger = logging.getLogger(f"crypto_quant.{name}")
    logger.setLevel(level)

    # 避免重复添加 handler
    if logger.handlers:
        _loggers[name] = logger
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 文件 handler（按模块分文件）
    module_name = name.split(".")[0] if "." in name else name
    file_handler = RotatingFileHandler(
        filename=log_dir / f"{module_name}.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # 全局日志文件（所有模块汇总）
    global_handler = RotatingFileHandler(
        filename=log_dir / "app.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    global_handler.setLevel(level)
    global_handler.setFormatter(formatter)
    logger.addHandler(global_handler)

    # 控制台 handler
    if console_output:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # 防止日志向上传播
    logger.propagate = False

    _loggers[name] = logger
    return logger
