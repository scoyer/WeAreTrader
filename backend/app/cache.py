from __future__ import annotations

import sqlite3
import threading

from . import settings
from .schema import Bar


class KlineCache:
    """SQLite K线缓存, 线程安全(FastAPI threadpool 中调用)。

    主键 (market, symbol, period, ts), upsert 幂等, 便于增量补拉合并。
    """

    def __init__(self, path=None):
        if path is None:
            path = settings.DB_PATH
        if path == settings.DB_PATH:
            settings.ensure_data_dir()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS klines (
                    market TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    period TEXT NOT NULL,
                    ts INTEGER NOT NULL,
                    open REAL, high REAL, low REAL, close REAL, volume REAL, turnover REAL,
                    PRIMARY KEY (market, symbol, period, ts)
                )
                """
            )
            # 老库迁移: 补充换手率列
            cols = {r[1] for r in self._conn.execute("PRAGMA table_info(klines)").fetchall()}
            if "turnover" not in cols:
                self._conn.execute("ALTER TABLE klines ADD COLUMN turnover REAL")
            self._conn.commit()

    def upsert(self, market: str, symbol: str, period: str, bars: list[Bar]) -> int:
        if not bars:
            return 0
        rows = [
            (market, symbol, period, b.timestamp, b.open, b.high, b.low, b.close, b.volume, b.turnover)
            for b in bars
        ]
        with self._lock:
            self._conn.executemany(
                "INSERT OR REPLACE INTO klines VALUES (?,?,?,?,?,?,?,?,?,?)", rows
            )
            self._conn.commit()
        return len(rows)

    def read(
        self,
        market: str,
        symbol: str,
        period: str,
        limit: int,
        end_ts: int | None = None,
    ) -> list[Bar]:
        """返回 ts <= end_ts 的最后 limit 根, 时间升序。"""
        sql = "SELECT ts, open, high, low, close, volume, turnover FROM klines WHERE market=? AND symbol=? AND period=?"
        args: list = [market, symbol, period]
        if end_ts is not None:
            sql += " AND ts<=?"
            args.append(end_ts)
        sql += " ORDER BY ts DESC LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, args).fetchall()
        rows.reverse()
        return [
            Bar(timestamp=r[0], open=r[1], high=r[2], low=r[3], close=r[4], volume=r[5], turnover=r[6])
            for r in rows
        ]

    def range(self, market: str, symbol: str, period: str) -> tuple[int | None, int | None]:
        with self._lock:
            row = self._conn.execute(
                "SELECT MIN(ts), MAX(ts) FROM klines WHERE market=? AND symbol=? AND period=?",
                (market, symbol, period),
            ).fetchone()
        return row[0], row[1]

    def count_older(self, market: str, symbol: str, period: str, ts: int) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(1) FROM klines WHERE market=? AND symbol=? AND period=? AND ts<?",
                (market, symbol, period, ts),
            ).fetchone()
        return int(row[0])

    def count(self, market: str, symbol: str, period: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(1) FROM klines WHERE market=? AND symbol=? AND period=?",
                (market, symbol, period),
            ).fetchone()
        return int(row[0])

    def replace_all(self, market: str, symbol: str, period: str, bars: list[Bar]) -> int:
        """整体替换某个 key 的缓存(用于周/月等衍生K线的全量重建)。"""
        with self._lock:
            self._conn.execute(
                "DELETE FROM klines WHERE market=? AND symbol=? AND period=?",
                (market, symbol, period),
            )
            if bars:
                self._conn.executemany(
                    "INSERT INTO klines VALUES (?,?,?,?,?,?,?,?,?,?)",
                    [
                        (market, symbol, period, b.timestamp, b.open, b.high, b.low, b.close, b.volume, b.turnover)
                        for b in bars
                    ],
                )
            self._conn.commit()
        return len(bars)

    def close(self):
        with self._lock:
            self._conn.close()
