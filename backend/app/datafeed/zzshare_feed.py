"""zzshare 网关数据源(可选, 默认关闭)。

第三方托管接口 `api.zizizaizai.com`(开源 SDK `zzshare`, MIT), 匿名限流 30 次/分钟。
定位与约束(基于实测, 见 README「可选数据源」):

- 只作**个股日线/分钟的最后备胎**: 实测单次 3~11s, 比东财/腾讯慢一个量级;
- **不返回指数**(000001.SH/000300.SH/399001.SZ 实测全空), 板块另有代码体系, 一律不接;
- **支持北交所**: 东财/腾讯/新浪在免费接口上都拿不到北交所, 这是它在本项目里的主要价值;
- 单次最多 1000 根、日线单次跨度 ≤1500 自然日、分钟单次跨度 ≤180 自然日, 按块/翻页绕过;
- 额外提供换手率(turnover_rate), 可补备选源 `turnover` 缺失。

单元测试通过注入 fake client 覆盖转换与分块逻辑, 不访问网络。
"""
from __future__ import annotations

import logging
import time
from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo

from .. import settings
from ..schema import Bar, SymbolInfo
from .base import DataFeed

log = logging.getLogger(__name__)

TZ = ZoneInfo("Asia/Shanghai")
SOURCE = "zz"

# zzshare 的分钟 freq 取值; 日线单独走 daily
_FREQ = {"1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min", "60m": "60min"}

# 网关单次返回上限与区间上限(实测值)
_MAX_ROWS = 1000
_DAILY_CHUNK_DAYS = 1200  # 官方上限 1500 自然日; 1200 天≈820 个交易日, 不触 1000 根上限
_MINUTE_CHUNK_DAYS = 150  # 官方上限 180 自然日
_MINUTE_MAX_REQUESTS = 4  # 单次 fetch 的请求上限, 防止备胎把接口拖死

_DAILY_FIELDS = "ts_code,trade_date,open,high,low,close,vol,turnover_rate"
_RAW_DAILY_FIELDS = "ts_code,trade_date,open,high,low,close,vol"


def _is_index(symbol: str) -> bool:
    return len(symbol) == 8 and symbol[:2] in ("sh", "sz", "bj") and symbol[2:].isdigit()


def _is_board(symbol: str) -> bool:
    return symbol.lower().startswith("bk") and symbol[2:].isdigit()


def to_ts_code(symbol: str) -> str | None:
    """6 位代码 -> tushare 风格带市场后缀; 指数/板块返回 None(网关不支持)。"""
    if _is_index(symbol) or _is_board(symbol) or not symbol.isdigit() or len(symbol) != 6:
        return None
    if symbol.startswith("6"):
        return f"{symbol}.SH"
    if symbol.startswith(("0", "3")):
        return f"{symbol}.SZ"
    if symbol.startswith(("4", "8", "92")):
        return f"{symbol}.BJ"
    return None


def _date(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, TZ).strftime("%Y%m%d")


def _datetime(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, TZ).strftime("%Y%m%d%H%M%S")


def _num(value) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if result == result else None  # 过滤 NaN


def _ts_of_day(text: str) -> int | None:
    text = str(text).strip()
    if len(text) < 8:
        return None
    try:
        return int(datetime(int(text[:4]), int(text[4:6]), int(text[6:8]), tzinfo=TZ).timestamp() * 1000)
    except ValueError:
        return None


def _ts_of_minute(text: str) -> int | None:
    text = str(text).strip()
    if len(text) < 12:
        return None
    try:
        dt = datetime(
            int(text[:4]), int(text[4:6]), int(text[6:8]),
            int(text[8:10]), int(text[10:12]), tzinfo=TZ,
        )
    except ValueError:
        return None
    return int(dt.timestamp() * 1000)


class ZzShareFeed(DataFeed):
    market = "cn"

    def __init__(self, client=None, rate_per_min: int | None = None, timeout: float | None = None,
                 fail_cooldown: float | None = None):
        self._client = client  # 注入点: 测试用 fake; 正式用 zzshare.DataApi(延迟导入)
        self._rate = max(1, rate_per_min or settings.ZZSHARE_RATE_PER_MIN)
        self._timeout = timeout or settings.ZZSHARE_TIMEOUT
        self._fail_cooldown = settings.ZZSHARE_FAIL_COOLDOWN if fail_cooldown is None else fail_cooldown
        self._calls: deque[float] = deque()
        self._fail_until = 0.0
        self._fail_streak = 0
        self._symbols: list[SymbolInfo] = []
        self._symbols_at = 0.0

    # ---------- 客户端与限流 ----------

    def _api(self):
        if self._client is None:
            try:
                from zzshare.client import DataApi  # 延迟导入: 未启用时完全不引入
            except ImportError as e:  # pragma: no cover - 依赖缺失时给出可执行提示
                raise RuntimeError("未安装 zzshare: pip install zzshare (或关闭 WAT_ZZSHARE)") from e
            self._client = DataApi(timeout=self._timeout)
        if time.monotonic() < self._fail_until:
            raise RuntimeError("zzshare 连续失败冷却中")
        now = time.monotonic()
        while self._calls and now - self._calls[0] >= 60:
            self._calls.popleft()
        if len(self._calls) >= self._rate:
            # 备胎不该排队阻塞行情: 超限直接放弃, 由主源/缓存兜底
            raise RuntimeError(f"zzshare 限流({self._rate} 次/分钟)")
        self._calls.append(now)
        return self._client

    def _ok(self) -> None:
        self._fail_streak = 0

    def _fail(self, err: Exception) -> None:
        self._fail_streak += 1
        if self._fail_streak >= 2:
            self._fail_until = time.monotonic() + self._fail_cooldown
            log.warning("zzshare 连续失败 %d 次, 冷却 %.0f 秒: %s", self._fail_streak, self._fail_cooldown, err)

    # ---------- 对外接口 ----------

    def supports(self, symbol: str, period: str) -> bool:
        return to_ts_code(symbol) is not None and (period == "1d" or period in _FREQ)

    def fetch_klines(self, symbol, period, start_ms, end_ms) -> tuple[list[Bar], str]:
        ts_code = to_ts_code(symbol)
        if ts_code is None:
            raise ValueError(f"zzshare 不支持该标的(指数/板块/未知代码): {symbol}")
        if period == "1d":
            bars = self._daily(ts_code, symbol, start_ms, end_ms)
        elif period in _FREQ:
            bars = self._minute(ts_code, symbol, period, start_ms, end_ms)
        else:
            raise ValueError(f"zzshare 不支持周期: {period}")
        return bars, SOURCE

    def search_symbols(self, q: str) -> list[SymbolInfo]:
        """股票列表首次要 25s, 仅作最后兜底: 24h 内存缓存 + 本地过滤。"""
        q = q.strip()
        if not q:
            return []
        now = time.monotonic()
        if not self._symbols or now - self._symbols_at > 86400:
            try:
                df = self._api().stock_basic(exchange="", fields="ts_code,name")
                self._symbols = [
                    SymbolInfo(symbol=str(r.ts_code).split(".")[0], name=str(r.name), market="cn")
                    for r in df.itertuples(index=False)
                ]
                self._symbols_at = now
                self._ok()
            except Exception as e:
                self._fail(e)
                log.warning("zzshare 股票列表失败: %s", e)
                return []
        ql = q.lower()
        return [s for s in self._symbols if s.symbol.startswith(q) or ql in s.name.lower()][:50]

    # ---------- 日线 ----------

    def _daily(self, ts_code, symbol, start_ms, end_ms) -> list[Bar]:
        if end_ms is None:
            end_ms = int(datetime.now(TZ).timestamp() * 1000)
        if start_ms is None:
            start_ms = end_ms - settings.FETCH_WINDOW_DAYS["1d"] * 86400_000
        bars: dict[int, Bar] = {}
        cursor = start_ms
        while cursor <= end_ms:
            chunk_end = min(cursor + _DAILY_CHUNK_DAYS * 86400_000, end_ms)
            bars.update(self._daily_window(ts_code, symbol, cursor, chunk_end))
            cursor = chunk_end + 86400_000
        return [bars[k] for k in sorted(bars)]

    def _daily_window(self, ts_code, symbol, start_ms, end_ms) -> dict[int, Bar]:
        api = self._api()
        try:
            frame = api.daily(
                ts_code=ts_code,
                start_date=_date(start_ms),
                end_date=_date(end_ms),
                adj="qfq",
                fields=_DAILY_FIELDS,
            )
        except Exception as e:
            self._fail(e)
            raise
        rows = list(frame.itertuples(index=False)) if frame is not None and len(frame) else []
        if not rows:
            # 个别标的网关无前复权数据, 退回不复权(仅影响除权日之前的价格)并保留提示
            try:
                frame = api.daily(
                    ts_code=ts_code,
                    start_date=_date(start_ms),
                    end_date=_date(end_ms),
                    fields=_RAW_DAILY_FIELDS,
                )
            except Exception as e:
                self._fail(e)
                raise
            rows = list(frame.itertuples(index=False)) if frame is not None and len(frame) else []
            if rows:
                log.info("zzshare %s 无前复权数据, 使用不复权日线", symbol)
        if not rows:
            # 网关出错(如 502)时是空表而非异常, 按软失败计数, 连续空表则进入冷却
            self._fail(RuntimeError("zzshare 返回空数据"))
        else:
            self._ok()
        out: dict[int, Bar] = {}
        for row in rows:
            ts = _ts_of_day(getattr(row, "trade_date", ""))
            if ts is None:
                continue
            ohlc = (_num(getattr(row, "open", None)), _num(getattr(row, "high", None)),
                    _num(getattr(row, "low", None)), _num(getattr(row, "close", None)))
            if any(v is None for v in ohlc):
                continue
            if not (start_ms <= ts <= end_ms):
                continue
            out[ts] = Bar(
                timestamp=ts,
                open=ohlc[0], high=ohlc[1], low=ohlc[2], close=ohlc[3],
                volume=(_num(getattr(row, "vol", None)) or 0.0) / 100.0,  # 股 -> 手
                turnover=_num(getattr(row, "turnover_rate", None)),  # 已是百分比
            )
        return out

    # ---------- 分钟 ----------

    def _minute(self, ts_code, symbol, period, start_ms, end_ms) -> list[Bar]:
        """分钟线只"取最近 N 根", 不做全窗口填充。

        网关单次上限 1000 根, 而本项目默认请求 500 根, 永远落在上限内;
        更早历史由 service 用 end_ts 翻页逐段补。这样首屏 1~2 次请求即可,
        而不是为填满 15 天窗口打十几次。
        """
        if end_ms is None:
            end_ms = int(datetime.now(TZ).timestamp() * 1000)
        if start_ms is None:
            start_ms = end_ms - settings.FETCH_WINDOW_DAYS[period] * 86400_000
        freq = _FREQ[period]
        budget = {"left": _MINUTE_MAX_REQUESTS}
        bars: dict[int, Bar] = {}
        # 只在请求跨度超过网关限制时切块(通常 1 块)
        cursor = max(start_ms, end_ms - _MINUTE_CHUNK_DAYS * 86400_000)
        while cursor <= end_ms and budget["left"] > 0:
            chunk_end = min(cursor + _MINUTE_CHUNK_DAYS * 86400_000, end_ms)
            self._minute_block(ts_code, freq, cursor, chunk_end, bars, budget)
            cursor = chunk_end + 60_000
        return [bars[k] for k in sorted(bars)]

    def _minute_block(self, ts_code, freq, start_ms, end_ms, bars, budget) -> None:
        api = self._api()
        budget["left"] -= 1
        try:
            frame = api.stk_mins(
                ts_code=ts_code,
                freq=freq,
                start_time=_datetime(start_ms),
                end_time=_datetime(end_ms),
            )
        except Exception as e:
            self._fail(e)
            raise
        rows = list(frame.itertuples(index=False)) if frame is not None and len(frame) else []
        if not rows:
            self._fail(RuntimeError("zzshare 返回空数据"))
        else:
            self._ok()
        for row in rows:
            ts = _ts_of_minute(getattr(row, "trade_time", ""))
            if ts is None or not (start_ms <= ts <= end_ms):
                continue
            ohlc = (_num(getattr(row, "open", None)), _num(getattr(row, "high", None)),
                    _num(getattr(row, "low", None)), _num(getattr(row, "close", None)))
            if any(v is None for v in ohlc):
                continue
            bars[ts] = Bar(
                timestamp=ts,
                open=ohlc[0], high=ohlc[1], low=ohlc[2], close=ohlc[3],
                volume=(_num(getattr(row, "vol", None)) or 0.0) / 100.0,
                turnover=None,  # 分钟接口无换手率
            )
        if len(rows) >= _MAX_ROWS:
            log.debug("zzshare %s %s 触达 1000 根上限, 更早历史由翻页补", ts_code, freq)
