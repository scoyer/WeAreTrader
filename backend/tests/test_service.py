from app.cache import KlineCache
from app.datafeed.base import DataFeed
from app.schema import Bar, Period, SymbolInfo

from .helpers import bar, ms


class FakeFeed(DataFeed):
    market = "cn"

    def __init__(self, bars):
        self.bars = sorted(bars, key=lambda b: b.timestamp)
        self.calls = []

    def fetch_klines(self, symbol, period, start_ms, end_ms):
        self.calls.append((symbol, period, start_ms, end_ms))
        lo = start_ms if start_ms is not None else 0
        hi = end_ms if end_ms is not None else 2**62
        return [b for b in self.bars if lo <= b.timestamp <= hi], "em"

    def search_symbols(self, q):
        return [SymbolInfo(symbol="000001", name="平安银行", market="cn")]


class RaisingFeed(FakeFeed):
    def fetch_klines(self, symbol, period, start_ms, end_ms):
        self.calls.append((symbol, period, start_ms, end_ms))
        raise RuntimeError("network down")


def daily_bars(n=30):
    """n 个连续交易日(跳过周末), 从 2026-10-09 开始"""
    out, d = [], ms(2026, 10, 9) // 86400000
    while len(out) < n:
        import datetime as dt

        day = dt.datetime.fromtimestamp(d * 86400, dt.timezone.utc)
        if day.weekday() < 5:
            ts = ms(day.year, day.month, day.day)
            out.append(bar(ts, float(len(out) + 1), volume=100.0))
        d += 1
    return out


def make_service(tmp_path, feed):
    from app.service import MarketService

    return MarketService(cache=KlineCache(tmp_path / "t.db"), feeds={"cn": feed})


def test_latest_fetch_populates_cache_and_paginates(tmp_path):
    feed = FakeFeed(daily_bars(30))
    svc = make_service(tmp_path, feed)

    bars, has_more, stale = svc.get_klines("cn", "000001", Period.D1, limit=10)
    assert stale is False and has_more is True
    assert [b.close for b in bars] == [21.0, 22.0, 23.0, 24.0, 25.0, 26.0, 27.0, 28.0, 29.0, 30.0]
    assert len(feed.calls) == 1

    # 历史翻页: 应命中缓存, 不再打远端
    end_ts = bars[0].timestamp - 1
    bars2, has_more2, stale2 = svc.get_klines("cn", "000001", Period.D1, limit=10, end_ts=end_ts)
    assert stale2 is False
    assert [b.close for b in bars2] == [11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0, 19.0, 20.0]
    assert len(feed.calls) == 1  # 未新增远端调用

    # 翻到更早, 缓存不够 → 触发远端补拉
    end_ts3 = bars2[0].timestamp - 1
    bars3, has_more3, _ = svc.get_klines("cn", "000001", Period.D1, limit=10, end_ts=end_ts3)
    assert [b.close for b in bars3] == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
    assert has_more3 is False  # 已到最早
    assert len(feed.calls) >= 2


def test_remote_failure_falls_back_to_cache(tmp_path):
    feed = RaisingFeed(daily_bars(30))
    svc = make_service(tmp_path, feed)
    # 先用正常 feed 灌缓存
    ok_feed = FakeFeed(daily_bars(30))
    svc_ok = make_service(tmp_path, ok_feed)
    svc_ok.get_klines("cn", "000001", Period.D1, limit=10)

    # 同一 db 文件: 换成会失败的 feed
    svc_fail = make_service(tmp_path, feed)
    bars, has_more, stale = svc_fail.get_klines("cn", "000001", Period.D1, limit=10)
    assert stale is True
    assert len(bars) == 10
    assert bars[-1].close == 30.0


def test_weekly_derived(tmp_path):
    feed = FakeFeed(daily_bars(20))  # 约4周
    svc = make_service(tmp_path, feed)
    bars, has_more, stale = svc.get_klines("cn", "000001", Period.W1, limit=10)
    assert stale is False and len(bars) >= 3  # 20个交易日 ≈ 4周
    # 周线时间戳必须是该周最后一个交易日(工作日)
    for b in bars:
        import datetime as dt
        from zoneinfo import ZoneInfo

        t = dt.datetime.fromtimestamp(b.timestamp / 1000, ZoneInfo("Asia/Shanghai"))
        assert t.weekday() <= 4


def test_unknown_market_raises(tmp_path):
    svc = make_service(tmp_path, FakeFeed(daily_bars(5)))
    try:
        svc.get_klines("us", "AAPL", Period.D1, limit=100)
        assert False, "应当抛出 KeyError"
    except KeyError:
        pass


def test_latest_fetch_throttled_within_interval(tmp_path):
    feed = FakeFeed(daily_bars(30))
    svc = make_service(tmp_path, feed)

    bars1, _, stale1 = svc.get_klines("cn", "000001", Period.D1, limit=10)
    assert len(bars1) == 10 and stale1 is False
    calls_after_first = len(feed.calls)

    # 30 秒节流窗口内再次请求最新数据: 不再打远端, 仍从缓存返回
    bars2, _, stale2 = svc.get_klines("cn", "000001", Period.D1, limit=10)
    assert len(bars2) == 10 and stale2 is False
    assert len(feed.calls) == calls_after_first


def test_cooldown_blocks_all_remote_after_failure(tmp_path):
    feed = RaisingFeed(daily_bars(30))
    svc = make_service(tmp_path, feed)

    # 缓存为空 + 远端失败 → 空数据 + stale, 并触发全局熔断
    bars, has_more, stale = svc.get_klines("cn", "000001", Period.D1, limit=10)
    assert bars == [] and stale is True and has_more is False
    calls_after_failure = len(feed.calls)

    # 熔断期间换标的也不打远端
    bars2, _, stale2 = svc.get_klines("cn", "600519", Period.D1, limit=10)
    assert bars2 == [] and stale2 is True
    assert len(feed.calls) == calls_after_failure


def test_optimistic_has_more_after_windowed_fetch(tmp_path):
    # 日线改为3年窗口拉取: 正好取满 limit 根时, 即使缓存里没有更早数据,
    # 也要乐观地告诉前端还有历史(误报代价只是一次空翻页)
    feed = FakeFeed(daily_bars(10))
    svc = make_service(tmp_path, feed)
    bars, has_more, _ = svc.get_klines("cn", "000001", Period.D1, limit=10)
    assert len(bars) == 10 and has_more is True

    # 翻页发现确实没有更早数据: 返回空并终止加载
    bars2, has_more2, stale2 = svc.get_klines("cn", "000001", Period.D1, limit=10, end_ts=bars[0].timestamp - 1)
    assert bars2 == [] and has_more2 is False and stale2 is False
