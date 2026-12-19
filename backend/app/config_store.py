"""本地持久化配置(前端 localStorage 记录的服务端副本)。

单用户单设备场景: 一张 key/value 表, 键沿用前端 `wat.*` 命名,
value 原样保存前端 JSON 字符串, 不做结构解析, 避免前后端版本耦合。
"""
from __future__ import annotations

import sqlite3
import threading
import time

from . import settings

# 单键与单次写入上限, 防止异常请求把库撑爆(画线记录通常 <100KB)。
MAX_KEY_LEN = 256
MAX_VALUE_LEN = 2 * 1024 * 1024
MAX_BATCH = 2000


class ConfigStore:
    def __init__(self, path=None):
        path = path or settings.CONFIG_DB_PATH
        if path == settings.CONFIG_DB_PATH:
            settings.ensure_data_dir()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS configs (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated REAL NOT NULL
                )
                """
            )
            self._conn.commit()

    def all(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM configs ORDER BY key").fetchall()
        return {k: v for k, v in rows}

    def put(self, items: dict[str, str | None]) -> int:
        """批量 upsert; value 为 None 表示删除该键。返回生效条数。"""
        if not items:
            return 0
        if len(items) > MAX_BATCH:
            raise ValueError(f"单次最多写入 {MAX_BATCH} 条配置")
        now = time.time()
        upserts: list[tuple[str, str, float]] = []
        deletes: list[str] = []
        for key, value in items.items():
            if not isinstance(key, str) or not key or len(key) > MAX_KEY_LEN:
                raise ValueError("配置键非法")
            if value is None:
                deletes.append(key)
                continue
            if not isinstance(value, str):
                raise ValueError("配置值必须是字符串")
            if len(value) > MAX_VALUE_LEN:
                raise ValueError(f"配置值超长: {key}")
            upserts.append((key, value, now))
        with self._lock:
            if upserts:
                self._conn.executemany(
                    "INSERT INTO configs(key, value, updated) VALUES (?,?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated",
                    upserts,
                )
            if deletes:
                self._conn.executemany("DELETE FROM configs WHERE key=?", [(k,) for k in deletes])
            self._conn.commit()
        return len(upserts) + len(deletes)

    def updated_at(self, key: str) -> float | None:
        with self._lock:
            row = self._conn.execute("SELECT updated FROM configs WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def close(self) -> None:
        with self._lock:
            self._conn.close()


config_store = ConfigStore()
