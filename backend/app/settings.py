import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# 本地持久化目录: 默认 ~/.cache/wearetrader (遵循 XDG_CACHE_HOME), 可用 WAT_DATA_DIR 覆盖。
# 与代码目录解耦, 换分支/重装依赖/清空仓库都不会丢记录。
LEGACY_DATA_DIR = BASE_DIR / "data"


def _default_data_dir() -> Path:
    env = os.environ.get("WAT_DATA_DIR")
    if env:
        return Path(env).expanduser()
    xdg = os.environ.get("XDG_CACHE_HOME")
    root = Path(xdg).expanduser() if xdg else Path.home() / ".cache"
    return root / "wearetrader"


DATA_DIR = _default_data_dir()
DB_PATH = DATA_DIR / "klines.db"
BOARDS_DB_PATH = DATA_DIR / "boards.db"
CONFIG_DB_PATH = DATA_DIR / "config.db"

_DB_NAMES = ("klines.db", "boards.db", "config.db")


def _migrate_db(src: Path, dst: Path) -> None:
    """用 SQLite backup 接口做一致性迁移(源库可能正被其他进程写入, 不能直接拷文件)。"""
    try:
        with sqlite3.connect(f"file:{src}?mode=ro", uri=True) as s, sqlite3.connect(dst) as d:
            s.backup(d)
    except (sqlite3.Error, OSError):
        # 迁移失败就当缓存丢失, 下次启动重新拉取; 不留半成品文件
        dst.unlink(missing_ok=True)


def ensure_data_dir() -> Path:
    """建目录, 并把旧版 backend/data/*.db 一次性迁到新目录(仅在目标不存在时拷贝)。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for name in _DB_NAMES:
        src = LEGACY_DATA_DIR / name
        dst = DATA_DIR / name
        if src.exists() and not dst.exists():
            _migrate_db(src, dst)
    return DATA_DIR


API_HOST = "127.0.0.1"
API_PORT = 8000

# ---------- zzshare 网关(可选, 默认关闭) ----------
# 第三方托管接口 api.zizizaizai.com, 匿名 30 次/分钟; 实测单次 3~11s,
# 且不返回指数/板块, 因此仅作个股日线/分钟的最后备胎, 并负责北交所。
# 打开方式: WAT_ZZSHARE=1; 提高额度可设 ZZSHARE_TOKEN(官网领取)。
ZZSHARE_ENABLED = os.environ.get("WAT_ZZSHARE", "").strip().lower() in {"1", "true", "yes", "on"}
ZZSHARE_TIMEOUT = float(os.environ.get("WAT_ZZSHARE_TIMEOUT", "12"))
ZZSHARE_RATE_PER_MIN = int(os.environ.get("WAT_ZZSHARE_RATE", "30"))
ZZSHARE_FAIL_COOLDOWN = float(os.environ.get("WAT_ZZSHARE_COOLDOWN", "600"))

# 各周期单次向远端拉取的窗口(自然日)。
# 日线首次只拉近3年(约750根, 覆盖默认limit=500), 更早历史由翻页按需补拉——
# 一次全量拉几十年的大请求容易触发东财限流。
# 周线/月线由日线重采样, 仍走全量。
FETCH_WINDOW_DAYS = {
    "1m": 15,
    "5m": 30,
    "15m": 90,
    "30m": 120,
    "60m": 180,
    "1d": 1095,
    "1w": 36500,
    "1M": 36500,
}
