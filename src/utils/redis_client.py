"""
Redis 工具 - 缓存管理
"""
import json
from typing import Optional, Any

import redis

from src.utils.config import get_redis_config
from src.utils.logger import get_logger

logger = get_logger("redis")

_client: Optional[redis.Redis] = None


def get_redis() -> redis.Redis:
    """获取 Redis 客户端"""
    global _client
    if _client is None:
        config = get_redis_config()
        _client = redis.Redis(
            host=config.get("host", "127.0.0.1"),
            port=config.get("port", 6379),
            db=config.get("db", 0),
            password=config.get("password") or None,
            decode_responses=True,
        )
        _client.ping()
        logger.info("Redis 连接成功")
    return _client


def cache_set(key: str, value: Any, ttl: int = 3600):
    """设置缓存（默认 1 小时过期）"""
    r = get_redis()
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    r.set(key, value, ex=ttl)


def cache_get(key: str, as_json: bool = False) -> Optional[Any]:
    """获取缓存"""
    r = get_redis()
    value = r.get(key)
    if value is None:
        return None
    if as_json:
        return json.loads(value)
    return value


def cache_delete(key: str):
    """删除缓存"""
    get_redis().delete(key)


def cache_exists(key: str) -> bool:
    """检查缓存是否存在"""
    return bool(get_redis().exists(key))
