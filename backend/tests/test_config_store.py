import sqlite3

from app.config_store import MAX_VALUE_LEN, ConfigStore
from app import settings


def test_put_get_delete_roundtrip(tmp_path):
    store = ConfigStore(tmp_path / "config.db")
    store.put({"wat.watchlist": '["000001"]', "wat.sideTab": "quotes"})
    assert store.all() == {"wat.watchlist": '["000001"]', "wat.sideTab": "quotes"}

    store.put({"wat.sideTab": None, "wat.magnet": "1"})
    assert store.all() == {"wat.watchlist": '["000001"]', "wat.magnet": "1"}


def test_upsert_is_idempotent_and_reopenable(tmp_path):
    path = tmp_path / "config.db"
    ConfigStore(path).put({"wat.indParams": '{"ma":5}'})
    ConfigStore(path).put({"wat.indParams": '{"ma":10}'})
    assert ConfigStore(path).all() == {"wat.indParams": '{"ma":10}'}
    assert ConfigStore(path).updated_at("wat.indParams") is not None


def test_rejects_oversized_value(tmp_path):
    store = ConfigStore(tmp_path / "config.db")
    try:
        store.put({"wat.big": "x" * (MAX_VALUE_LEN + 1)})
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("应拒绝超大配置值")


def _seed_db(path, value):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE klines (ts INTEGER PRIMARY KEY, close REAL)")
    conn.execute("INSERT INTO klines VALUES (1, ?)", (value,))
    conn.commit()
    conn.close()


def test_ensure_data_dir_migrates_legacy_dbs(tmp_path, monkeypatch):
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    _seed_db(legacy / "klines.db", 10.0)
    target = tmp_path / "cache"
    monkeypatch.setattr(settings, "LEGACY_DATA_DIR", legacy)
    monkeypatch.setattr(settings, "DATA_DIR", target)

    settings.ensure_data_dir()
    assert ConfigStore(target / "config.db").all() == {}  # 目标库已建好
    conn = sqlite3.connect(target / "klines.db")
    assert conn.execute("SELECT close FROM klines").fetchall() == [(10.0,)]
    conn.close()

    _seed_db(legacy / "klines2.db", 1.0)  # 无关文件不迁
    settings.ensure_data_dir()  # 目标已存在 -> 不覆盖
    conn = sqlite3.connect(target / "klines.db")
    assert conn.execute("SELECT count(*) FROM klines").fetchone() == (1,)
    conn.close()
