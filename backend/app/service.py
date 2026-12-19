from __future__ import annotations

import logging
import time
from datetime import datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

from . import settings
from .cache import KlineCache
from .datafeed.akshare_feed import AkShareFeed
from .datafeed.base import DataFeed
from .datafeed.fallback import FailoverFeed
from .resample import resample_bars
from .schema import Bar, MINUTE_PERIODS, Period, SymbolInfo

log = logging.getLogger(__name__)
TZ = ZoneInfo("Asia/Shanghai")

RESAMPLE_RULE = {"1w": "W", "1M": "M"}

# 同一 key 最新窗口两次远端拉取的最小间隔, 防手抖连点/页面反复加载打爆数据源。
# 盘中默认 15s 轮询, 节流需低于轮询间隔才能真正拿到新数据
REMOTE_FETCH_MIN_INTERVAL = 10.0
# 远端失败后的熔断时长。东财限流提示: 首次约5分钟恢复, 期间继续请求会延长限流,
# 所以失败后必须停止打远端, 全部降级走缓存
REMOTE_COOLDOWN_SECONDS = 300.0


def _recent_trading_day_start(now: datetime) -> int:
    """最近交易日 00:00 (ms)。周末回退到周五; 法定节假日不做日历, 由熔断兜底。"""
    d = now.date()
    if d.weekday() == 5:
        d -= timedelta(days=1)
    elif d.weekday() == 6:
        d -= timedelta(days=2)
    return int(datetime(d.year, d.month, d.day, tzinfo=TZ).timestamp() * 1000)


def _in_trading_session(now: datetime) -> bool:
    t = now.time()
    return now.weekday() < 5 and dtime(9, 30) <= t <= dtime(15, 0)


def build_cn_feed() -> DataFeed:
    """A股数据源链: 东财/腾讯/新浪为主; zzshare 仅在 WAT_ZZSHARE=1 时作为最后备胎。

    未启用时完全不导入 zzshare 模块, 也不引入任何网关依赖。
    """
    feeds: list[DataFeed] = [AkShareFeed()]
    if settings.ZZSHARE_ENABLED:
        from .datafeed.zzshare_feed import ZzShareFeed

        feeds.append(ZzShareFeed())
        log.info("zzshare 备胎已启用(个股日线/分钟 + 北交所)")
    if len(feeds) == 1:
        return feeds[0]
    return FailoverFeed(feeds)


class MarketService:
    """行情服务: 缓存优先, 远端补拉, 失败降级返回缓存(stale)。

    防限流三道闸: 缓存够新直接用 / 同 key 拉取节流 / 远端失败全局熔断。
    """

    def __init__(self, cache: KlineCache | None = None, feeds: dict[str, DataFeed] | None = None):
        self.cache = cache or KlineCache()
        self.feeds = feeds or {"cn": build_cn_feed()}  # "crypto" 待 M2 接入 CcxtFeed
        self._last_fetch_at: dict[tuple[str, str, str], float] = {}
        self._cooldown_until = 0.0
        self._board_cooldown_until = 0.0
        # 最近一次请求的数据来源(em/tx/sina/cache), 供前端状态栏展示。
        # 个人终端单用户, 并发下可能串台, 仅作展示用途。
        self.last_source = "cache"

    # ---------- 对外 ----------

    def search_symbols(self, market: str, q: str) -> list[SymbolInfo]:
        return self.feeds[market].search_symbols(q)

    def get_quotes(self, market: str, symbols: list[str]) -> list:
        feed = self.feeds[market]
        try:
            return feed.fetch_quotes(symbols)
        except NotImplementedError:
            return []

    def get_stock_boards(self, market: str, symbol: str) -> list[str]:
        feed = self.feeds[market]
        fn = getattr(feed, "get_stock_boards", None)
        if fn is None:
            return []
        try:
            return fn(symbol)
        except Exception as e:
            log.warning("个股板块获取失败 %s: %s", symbol, e)
            return []

    def get_chips(self, market: str, symbol: str, days: int, bins: int) -> dict | None:
        """筹码分布: 基于缓存日线计算, 不足时先补拉一次(受熔断/节流保护)。"""
        from .chips import compute_chips

        dkey = (market, symbol, "1d")
        bars = self.cache.read(*dkey, limit=2000)
        stale = False
        if len(bars) < 60 and not self._in_cooldown():
            feed = self.feeds[market]
            try:
                d_bars, source = feed.fetch_klines(symbol, "1d", None, None)
                self.last_source = source
                self.cache.upsert(*dkey, d_bars)
                bars = self.cache.read(*dkey, limit=2000)
            except Exception as e:
                log.warning("筹码分布补拉日线失败 %s: %s", symbol, e)
                stale = True
        result = compute_chips(bars[-days:], bins=bins)
        if result:
            result["symbol"] = symbol
            result["stale"] = stale
        return result

    def get_klines(
        self,
        market: str,
        symbol: str,
        period: Period,
        limit: int,
        end_ts: int | None = None,
    ) -> tuple[list[Bar], bool, bool]:
        """返回 (bars, has_more, stale)。bars 按时间升序, 最多 limit 根。"""
        self.last_source = "cache"  # 远端拉取成功时会被覆盖为具体源名
        if period.value in RESAMPLE_RULE:
            return self._get_derived(market, symbol, period, limit, end_ts)
        return self._get_direct(market, symbol, period, limit, end_ts)

    # ---------- 防限流 ----------

    def _throttled(self, key) -> bool:
        last = self._last_fetch_at.get(key)
        interval = 900 if key[1].lower().startswith('bk') else REMOTE_FETCH_MIN_INTERVAL
        return last is not None and (time.monotonic() - last) < interval

    def _mark_fetched(self, key) -> None:
        self._last_fetch_at[key] = time.monotonic()

    def _in_cooldown(self, key=None) -> bool:
        until = self._board_cooldown_until if key and key[1].lower().startswith('bk') else self._cooldown_until
        return time.monotonic() < until

    def _enter_cooldown(self, key=None) -> None:
        if key and key[1].lower().startswith('bk'):
            self._board_cooldown_until = time.monotonic() + 600
            return
        self._cooldown_until = time.monotonic() + REMOTE_COOLDOWN_SECONDS
        log.warning("远端数据源失败, 进入 %.0f 秒熔断, 期间全部走本地缓存", REMOTE_COOLDOWN_SECONDS)

    def _cache_is_fresh(self, key, period: Period) -> bool:
        """缓存最新一根 bar 是否已覆盖该周期的"预期最新时间"。

        盘中数据在变, 不做短路(由拉取保证); 收盘后/周末, 缓存到最近交易日即可,
        这样页面反复刷新、切标的都不再打远端。
        """
        max_ts = self.cache.range(*key)[1]
        if max_ts is None:
            return False
        now = datetime.now(TZ)
        if _in_trading_session(now):
            return False
        expected = _recent_trading_day_start(now)
        if period.value in MINUTE_PERIODS:
            expected += 571 * 60_000  # 最近交易日 09:31, 收盘后当天有分钟数据即新鲜
        return max_ts >= expected

    # ---------- 直连周期(分钟/日线) ----------

    def _get_direct(self, market, symbol, period: Period, limit, end_ts):
        key = (market, symbol, period.value)
        feed = self.feeds[market]
        window_days = settings.FETCH_WINDOW_DAYS[period.value]
        if period.value == "1d":
            # 窗口按请求的根数放大, 保证大 limit 时也能取满
            window_days = max(window_days, limit * 2 + 60)
        stale = False
        fetched_now = False

        if end_ts is None:
            fresh = self._cache_is_fresh(key, period)
            if not fresh and not self._throttled(key) and not self._in_cooldown(key):
                # 深缓存时只增量拉近30天, 避免盘中轮询每次都拉全窗口
                wd = window_days if self.cache.count(*key) < limit else 30
                ok = self._fetch(feed, key, wd)
                stale = not ok
                if ok:
                    self._mark_fetched(key)
                    fetched_now = True
                else:
                    self._enter_cooldown(key)
                    if self.cache.range(*key)[0] is None:
                        return [], False, True  # 远端失败且本地无缓存
            elif not fresh and self._in_cooldown(key):
                stale = True
            bars = self.cache.read(*key, limit=limit)
        else:
            bars = self.cache.read(*key, limit=limit, end_ts=end_ts)
            floor = self.cache.range(*key)[0]
            if len(bars) == limit and floor is not None and bars[0].timestamp > floor:
                pass  # 缓存完整覆盖该页, 且下方还有更早缓存
            elif self._in_cooldown(key):
                stale = True
            else:
                ok = self._fetch(feed, key, window_days, end_ts=end_ts)
                stale = not ok
                if ok:
                    bars = self.cache.read(*key, limit=limit, end_ts=end_ts)
                    floor = self.cache.range(*key)[0]
                    if bars and floor is not None and bars[0].timestamp <= floor:
                        # 页面顶在缓存下沿(取满或不满都一样): 向更早探一段,
                        # 既预取下一页, 也借此精确判断是否还有历史
                        ok2 = self._fetch(feed, key, window_days, before_ts=floor)
                        stale = stale or not ok2
                        if ok2:
                            bars = self.cache.read(*key, limit=limit, end_ts=end_ts)
                else:
                    self._enter_cooldown(key)

        # 窗口化首拉后, 缓存下沿之外远端几乎必然还有更早历史, 乐观放行翻页;
        # 误报代价只是多一次空翻页(返回空后图表自动停止加载)
        has_more = bool(bars) and len(bars) == limit and (
            self.cache.count_older(*key, bars[0].timestamp) > 0 or fetched_now
        )
        return bars, has_more, stale

    def _fetch(self, feed, key, window_days, end_ts=None, before_ts=None) -> bool:
        """按窗口拉取远端并合入缓存, 返回是否成功。"""
        market, symbol, period = key
        if before_ts is not None:
            end_dt = datetime.fromtimestamp(before_ts / 1000, TZ)
            start_dt = end_dt - timedelta(days=window_days * 2)
        elif end_ts is not None:
            end_dt = datetime.fromtimestamp(end_ts / 1000, TZ)
            start_dt = end_dt - timedelta(days=window_days)
        else:
            end_dt = datetime.now(TZ)
            start_dt = end_dt - timedelta(days=window_days)
        start_ms = int(start_dt.timestamp() * 1000)
        end_ms = int(end_dt.timestamp() * 1000)
        try:
            bars, source = feed.fetch_klines(symbol, period, start_ms, end_ms)
        except Exception as e:
            log.warning("远端拉取失败 %s: %s", key, e)
            return False
        if not bars and end_ts is None and before_ts is None:
            # 最新窗口拉取本应有数据: 空表说明源侧出错(如网关 502 返回空表而非抛错)。
            # 而向前翻页(end_ts/before_ts)返空是正常现象——已经没有更早的历史了。
            log.warning("远端返回空数据 %s (source=%s)", key, source)
            return False
        self.last_source = source
        self.cache.upsert(market, symbol, period, bars)
        return True

    # ---------- 衍生周期(周/月, 由日线重采样) ----------

    def _get_derived(self, market, symbol, period: Period, limit, end_ts):
        rule = RESAMPLE_RULE[period.value]
        dkey = (market, symbol, "1d")
        key = (market, symbol, period.value)
        feed = self.feeds[market]
        stale = False

        def rebuild() -> bool:
            try:
                d_bars, source = feed.fetch_klines(symbol, "1d", None, None)
                self.last_source = source
                self.cache.upsert(*dkey, d_bars)
                self.cache.replace_all(*key, resample_bars(d_bars, rule))
                return True
            except Exception as e:
                log.warning("日线全量重建失败 %s: %s", key, e)
                return False

        if end_ts is None:
            fresh = self._cache_is_fresh(key, period)
            if not fresh and not self._throttled(dkey) and not self._in_cooldown(dkey):
                ok = rebuild()
                stale = not ok
                if ok:
                    self._mark_fetched(dkey)
                else:
                    self._enter_cooldown(dkey)
            elif not fresh and self._in_cooldown(dkey):
                stale = True
        else:
            bars = self.cache.read(*key, limit=limit, end_ts=end_ts)
            if len(bars) < limit:
                if self._in_cooldown(dkey):
                    stale = True
                else:
                    stale = not rebuild()

        bars = self.cache.read(*key, limit=limit, end_ts=end_ts)
        has_more = bool(bars) and len(bars) == limit and self.cache.count_older(*key, bars[0].timestamp) > 0
        return bars, has_more, stale


service = MarketService()
