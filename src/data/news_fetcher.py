"""
新闻数据采集模块
免费版：CryptoPanic API
付费版预留：LunarCrush, Santiment
"""
from datetime import datetime
from typing import Optional

import requests

from src.utils.config import get_settings
from src.utils.db import execute_many, fetch_all
from src.utils.logger import get_logger
from src.utils.time_utils import now_utc, hours_ago

logger = get_logger("data.news")


def fetch_cryptopanic_news(
    currencies: str = "BTC,ETH",
    kind: str = "news",
    limit: int = 20,
) -> list[dict]:
    """
    从 CryptoPanic 获取新闻。
    kind: news / media / all
    返回: [{"title": str, "source": str, "published_at": datetime, "url": str, "currencies": [str]}, ...]
    """
    config = get_settings().get("news_sources", {}).get("cryptopanic", {})
    if not config.get("enabled"):
        logger.debug("CryptoPanic 未启用")
        return []

    api_key = config.get("api_key", "")
    base_url = config.get("base_url", "https://cryptopanic.com/api/v1")

    params = {
        "auth_token": api_key,
        "currencies": currencies,
        "kind": kind,
        "public": "true",
    }

    # 没有 API key 时用公开接口
    if not api_key:
        params.pop("auth_token", None)

    try:
        resp = requests.get(
            f"{base_url}/posts/",
            params=params,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("results", [])[:limit]:
            published = item.get("published_at", "")
            try:
                pub_time = datetime.fromisoformat(published.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                pub_time = now_utc()

            currencies_list = [
                c.get("code", "") for c in item.get("currencies", [])
            ]

            results.append({
                "title": item.get("title", ""),
                "source": item.get("source", {}).get("title", "unknown"),
                "published_at": pub_time,
                "url": item.get("url", ""),
                "currencies": currencies_list,
                "votes": item.get("votes", {}),
            })

        logger.info("CryptoPanic 新闻: 获取 %d 条", len(results))
        return results

    except Exception as e:
        logger.error("CryptoPanic 请求失败: %s", e)
        return []


def fetch_rss_news() -> list[dict]:
    """
    RSS 新闻采集（备用方案）
    CoinDesk, CoinTelegraph 等 RSS 源
    """
    rss_feeds = [
        {"url": "https://www.coindesk.com/arc/outboundfeeds/rss/", "source": "CoinDesk"},
        {"url": "https://cointelegraph.com/rss", "source": "CoinTelegraph"},
    ]

    results = []
    for feed_config in rss_feeds:
        try:
            resp = requests.get(feed_config["url"], timeout=15)
            resp.raise_for_status()

            # 简单解析 RSS XML（避免引入额外依赖）
            import xml.etree.ElementTree as ET
            root = ET.fromstring(resp.text)

            # 支持 RSS 2.0 和 Atom
            items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")

            for item in items[:10]:
                title_el = item.find("title") or item.find("{http://www.w3.org/2005/Atom}title")
                title = title_el.text if title_el is not None else ""

                pub_el = item.find("pubDate") or item.find("{http://www.w3.org/2005/Atom}published")
                pub_str = pub_el.text if pub_el is not None else ""

                try:
                    from email.utils import parsedate_to_datetime
                    pub_time = parsedate_to_datetime(pub_str)
                except Exception:
                    pub_time = now_utc()

                results.append({
                    "title": title,
                    "source": feed_config["source"],
                    "published_at": pub_time,
                    "url": "",
                    "currencies": [],
                })

            logger.info("RSS %s: 获取 %d 条", feed_config["source"], min(10, len(items)))

        except Exception as e:
            logger.warning("RSS %s 获取失败: %s", feed_config["source"], e)

    return results


def _compute_content_hash(source: str, title: str, event_time) -> str:
    """基于 source + title + event_time 生成 SHA256 去重 hash"""
    import hashlib
    raw = f"{source}|{title}|{event_time}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def save_news(news_list: list[dict]) -> int:
    """保存新闻到数据库（ai_score 等待后续 AI 评估填充）"""
    if not news_list:
        return 0

    sql = """
        INSERT INTO news_sentiment (event_text, source, event_time, affected_assets, content_hash)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE source = VALUES(source)
    """
    import json
    params = [
        (
            item["title"],
            item["source"],
            item["published_at"],
            json.dumps(item.get("currencies", []), ensure_ascii=False),
            _compute_content_hash(item["source"], item["title"], item["published_at"]),
        )
        for item in news_list
    ]
    count = execute_many(sql, params)
    logger.info("写入新闻: %d 条", count)
    return count


def get_unscored_news(limit: int = 20) -> list[dict]:
    """获取尚未 AI 评估的新闻"""
    return fetch_all(
        """
        SELECT id, event_text, source, event_time, affected_assets
        FROM news_sentiment
        WHERE ai_score = 0 AND confidence = 0
        ORDER BY event_time DESC
        LIMIT %s
        """,
        (limit,),
    )


def fetch_and_save() -> int:
    """采集并保存新闻数据"""
    all_news = []

    # CryptoPanic
    cp_news = fetch_cryptopanic_news()
    all_news.extend(cp_news)

    # RSS
    rss_news = fetch_rss_news()
    all_news.extend(rss_news)

    return save_news(all_news)
