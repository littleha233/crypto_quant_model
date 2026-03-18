"""
数据库工具 - MySQL 连接池管理
"""
from contextlib import contextmanager
from typing import Optional, Any

import mysql.connector
from mysql.connector import pooling

from src.utils.config import get_db_config
from src.utils.logger import get_logger

logger = get_logger("db")

_pool: Optional[pooling.MySQLConnectionPool] = None


def get_pool() -> pooling.MySQLConnectionPool:
    """获取或创建数据库连接池"""
    global _pool
    if _pool is None:
        db_config = get_db_config()
        _pool = pooling.MySQLConnectionPool(
            pool_name="crypto_quant_pool",
            pool_size=db_config.get("pool_size", 10),
            pool_reset_session=True,
            host=db_config.get("host", "127.0.0.1"),
            port=db_config.get("port", 3306),
            user=db_config.get("user", "root"),
            password=db_config.get("password", ""),
            database=db_config.get("database", "crypto_quant"),
            charset=db_config.get("charset", "utf8mb4"),
            autocommit=False,
        )
        logger.info("数据库连接池已创建 (pool_size=%d)", db_config.get("pool_size", 10))
    return _pool


@contextmanager
def get_connection():
    """获取数据库连接（上下文管理器）"""
    conn = get_pool().get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def get_cursor(dictionary: bool = True):
    """获取数据库游标（上下文管理器）"""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=dictionary)
        try:
            yield cursor
        finally:
            cursor.close()


def execute(sql: str, params: tuple = (), fetch: bool = False) -> Optional[list[dict]]:
    """执行 SQL，可选获取结果"""
    with get_cursor() as cursor:
        cursor.execute(sql, params)
        if fetch:
            return cursor.fetchall()
        return None


def execute_many(sql: str, params_list: list[tuple]) -> int:
    """批量执行 SQL，返回影响行数"""
    with get_cursor() as cursor:
        cursor.executemany(sql, params_list)
        return cursor.rowcount


def fetch_one(sql: str, params: tuple = ()) -> Optional[dict]:
    """查询单条记录"""
    with get_cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()


def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    """查询多条记录"""
    with get_cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def init_database():
    """初始化数据库（创建库 + 建表）"""
    db_config = get_db_config()

    # 先连接 MySQL（不指定数据库）创建数据库
    conn = mysql.connector.connect(
        host=db_config.get("host", "127.0.0.1"),
        port=db_config.get("port", 3306),
        user=db_config.get("user", "root"),
        password=db_config.get("password", ""),
        charset=db_config.get("charset", "utf8mb4"),
    )
    cursor = conn.cursor()
    db_name = db_config.get("database", "crypto_quant")
    cursor.execute(
        f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
        f"DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    cursor.close()
    conn.close()
    logger.info("数据库 '%s' 已就绪", db_name)

    # 执行建表脚本
    from src.utils.config import PROJECT_ROOT
    init_sql_path = PROJECT_ROOT / "scripts" / "init_db.sql"
    if init_sql_path.exists():
        with open(init_sql_path, "r", encoding="utf-8") as f:
            sql_content = f.read()

        with get_connection() as conn:
            cursor = conn.cursor()
            for statement in sql_content.split(";"):
                statement = statement.strip()
                if statement:
                    cursor.execute(statement)
            cursor.close()
        logger.info("数据库表已初始化")
    else:
        logger.warning("建表脚本不存在: %s", init_sql_path)
