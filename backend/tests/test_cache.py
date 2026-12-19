from app.cache import KlineCache
from app.schema import Bar

from .helpers import bar, ms


def make_cache(tmp_path):
    return KlineCache(tmp_path / "t.db")


def test_upsert_read_pagination(tmp_path):
    c = make_cache(tmp_path)
    bars = [bar(ms(2026, 11, d), float(d)) for d in range(1, 11)]  # 10 根
    assert c.upsert("cn", "000001", "1d", bars) == 10

    out = c.read("cn", "000001", "1d", limit=5)
    assert [b.close for b in out] == [6, 7, 8, 9, 10]  # 最后5根, 升序

    out = c.read("cn", "000001", "1d", limit=5, end_ts=ms(2026, 11, 5))
    assert [b.close for b in out] == [1, 2, 3, 4, 5]

    # 不存在的 key
    assert c.read("cn", "999999", "1d", limit=5) == []


def test_upsert_replaces_same_ts(tmp_path):
    c = make_cache(tmp_path)
    ts = ms(2026, 11, 2)
    c.upsert("cn", "000001", "1d", [bar(ts, 10.0)])
    c.upsert("cn", "000001", "1d", [bar(ts, 12.0)])  # 同一根覆盖
    out = c.read("cn", "000001", "1d", limit=10)
    assert len(out) == 1 and out[0].close == 12.0


def test_range_and_count_older(tmp_path):
    c = make_cache(tmp_path)
    bars = [bar(ms(2026, 11, d), float(d)) for d in range(1, 6)]
    c.upsert("cn", "000001", "1d", bars)
    lo, hi = c.range("cn", "000001", "1d")
    assert lo == ms(2026, 11, 1) and hi == ms(2026, 11, 5)
    assert c.count_older("cn", "000001", "1d", ms(2026, 11, 3)) == 2
    assert c.count_older("cn", "000001", "1d", ms(2026, 11, 1)) == 0


def test_replace_all(tmp_path):
    c = make_cache(tmp_path)
    c.upsert("cn", "000001", "1w", [bar(ms(2026, 10, 30), 9.0)])
    c.replace_all("cn", "000001", "1w", [bar(ms(2026, 11, 6), 11.0), bar(ms(2026, 11, 13), 12.0)])
    out = c.read("cn", "000001", "1w", limit=10)
    assert [b.close for b in out] == [11.0, 12.0]


def test_period_isolation(tmp_path):
    c = make_cache(tmp_path)
    ts = ms(2026, 11, 2)
    c.upsert("cn", "000001", "1d", [bar(ts, 10.0, volume=1)])
    c.upsert("cn", "000001", "1m", [bar(ts, 10.0, volume=2)])
    assert c.read("cn", "000001", "1d", limit=10)[0].volume == 1
    assert c.read("cn", "000001", "1m", limit=10)[0].volume == 2


def test_turnover_roundtrip(tmp_path):
    c = make_cache(tmp_path)
    c.upsert(
        "cn", "000001", "1d",
        [Bar(timestamp=ms(2026, 11, 2), open=1, high=1, low=1, close=1, volume=1, turnover=2.5)],
    )
    out = c.read("cn", "000001", "1d", limit=10)
    assert out[0].turnover == 2.5


def test_migrate_old_schema_without_turnover(tmp_path):
    import sqlite3

    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.execute(
        """CREATE TABLE klines (
            market TEXT NOT NULL, symbol TEXT NOT NULL, period TEXT NOT NULL, ts INTEGER NOT NULL,
            open REAL, high REAL, low REAL, close REAL, volume REAL,
            PRIMARY KEY (market, symbol, period, ts))"""
    )
    conn.execute("INSERT INTO klines VALUES ('cn','000001','1d',1,1,1,1,1,1)")
    conn.commit()
    conn.close()

    c = KlineCache(db)  # 打开时自动补列
    out = c.read("cn", "000001", "1d", limit=10)
    assert len(out) == 1 and out[0].turnover is None
    # 迁移后新数据可写换手率
    c.upsert(
        "cn", "000001", "1d",
        [Bar(timestamp=2, open=1, high=1, low=1, close=1, volume=1, turnover=3.0)],
    )
    out = c.read("cn", "000001", "1d", limit=10)
    assert out[-1].turnover == 3.0
