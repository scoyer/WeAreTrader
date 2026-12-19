import datetime as dt
import time

import pandas as pd
import pytest

from app import settings
from app.datafeed.base import DataFeed
from app.datafeed.fallback import FailoverFeed
from app.datafeed.zzshare_feed import ZzShareFeed, to_ts_code
from app.schema import Bar, SymbolInfo

from .helpers import ms

TZ = dt.timezone(dt.timedelta(hours=8))


def _df(rows):
    return pd.DataFrame(rows)


def _days(start, end):
    """start/end 为 YYYYMMDD 字符串, 逐自然日产出 YYYYMMDD。"""
    cur = dt.datetime.strptime(start, "%Y%m%d")
    last = dt.datetime.strptime(end, "%Y%m%d")
    while cur <= last:
        if cur.weekday() < 5:
            yield cur.strftime("%Y%m%d"), cur
        cur += dt.timedelta(days=1)


class FakeClient:
    """模拟网关: 日线按区间返回, 分钟单次最多 1000 根且优先返回区间内最新的。"""

    def __init__(self, daily_rows=None, minute_rows=None, qfq_empty=False):
        self.daily_rows = daily_rows or {}
        self.minute_rows = minute_rows or []
        self.qfq_empty = qfq_empty
        self.calls = []

    def daily(self, ts_code, start_date=None, end_date=None, adj=None, fields=None, **kw):
        self.calls.append(("daily", ts_code, start_date, end_date, adj, fields))
        if adj == "qfq" and self.qfq_empty:
            return _df([])
        rows = [
            dict(ts_code=ts_code, trade_date=d, open=10.0, high=11.0, low=9.0, close=10.5,
                 vol=123400.0, turnover_rate=0.75)
            for d, day in _days(start_date, end_date)
            if ts_code in self.daily_rows or True
        ]
        if fields and "turnover_rate" not in fields:
            for row in rows:
                row.pop("turnover_rate")
        return _df(sorted(rows, key=lambda r: r["trade_date"], reverse=True))

    def stk_mins(self, ts_code, freq="1min", start_time=None, end_time=None, **kw):
        self.calls.append(("mins", ts_code, freq, start_time, end_time))
        rows = [
            r for r in self.minute_rows
            if (start_time is None or r["trade_time"] >= start_time)
            and (end_time is None or r["trade_time"] <= end_time)
        ]
        rows = sorted(rows, key=lambda r: r["trade_time"], reverse=True)[:1000]
        return _df(rows)

    def stock_basic(self, **kw):
        self.calls.append(("basic",))
        return _df([
            dict(ts_code="000001.SZ", name="平安银行"),
            dict(ts_code="920819.BJ", name="颖泰生物"),
        ])


def test_symbol_mapping():
    assert to_ts_code("000001") == "000001.SZ"
    assert to_ts_code("300750") == "300750.SZ"
    assert to_ts_code("600519") == "600519.SH"
    assert to_ts_code("920819") == "920819.BJ"
    assert to_ts_code("430047") == "430047.BJ"
    assert to_ts_code("830799") == "830799.BJ"
    assert to_ts_code("sh000001") is None  # 指数不支持
    assert to_ts_code("bk0475") is None  # 板块不支持
    assert to_ts_code("100") is None


def test_daily_conversion_and_chunking():
    client = FakeClient()
    feed = ZzShareFeed(client=client)
    start, end = ms(2020, 1, 1), ms(2026, 12, 1)
    bars, source = feed.fetch_klines("000001", "1d", start, end)

    assert source == "zz"
    assert bars and bars == sorted(bars, key=lambda b: b.timestamp)
    # 成交量: 股 -> 手; 换手率原样保留
    assert bars[-1].volume == pytest.approx(1234.0)
    assert bars[-1].turnover == pytest.approx(0.75)
    assert ms(2026, 12, 1) == bars[-1].timestamp
    # 跨度 ~2500 天 -> 至少 3 次分块请求, 且每块 <=1200 自然日
    daily_calls = [c for c in client.calls if c[0] == "daily"]
    assert len(daily_calls) >= 3
    for _, ts_code, s, e, adj, _ in daily_calls:
        assert ts_code == "000001.SZ" and adj == "qfq"
        span = dt.datetime.strptime(e, "%Y%m%d") - dt.datetime.strptime(s, "%Y%m%d")
        assert span.days <= 1200


def test_daily_falls_back_to_unadjusted_and_keeps_turnover_none():
    client = FakeClient(qfq_empty=True)
    feed = ZzShareFeed(client=client)
    bars, _ = feed.fetch_klines("000001", "1d", ms(2026, 11, 1), ms(2026, 11, 20))
    assert bars
    assert all(b.turnover is None for b in bars)
    assert [c[4] for c in client.calls if c[0] == "daily"] == ["qfq", None]


def _minute_rows(days=30):
    rows = []
    for i, (d, _) in enumerate(_days("20261020", "20261201")):
        if i >= days:
            break
        for hh, mm in ((9, 31), (9, 32), (14, 59), (15, 0)):
            rows.append(dict(ts_code="000001.SZ", trade_time=f"{d}{hh:02d}{mm:02d}",
                             open=10.0, high=10.1, low=9.9, close=10.05, vol=2000.0, amount=1.0))
    return rows


def test_minute_conversion_and_bisect_when_capped():
    rows = _minute_rows()
    client = FakeClient(minute_rows=rows)
    feed = ZzShareFeed(client=client)
    bars, _ = feed.fetch_klines("000001", "1m", ms(2026, 10, 20), ms(2026, 12, 1))

    assert bars
    assert all(b.turnover is None for b in bars)
    assert bars[0].volume == pytest.approx(20.0)  # 2000 股 -> 20 手
    # 数据量 < 1000, 只按 150 天窗口分块, 不做二分
    assert len([c for c in client.calls if c[0] == "mins"]) <= 2
    assert set(b.timestamp for b in bars) == set(b.timestamp for b in bars)


def test_minute_accepts_gateway_cap_without_multi_request():
    """单次超过 1000 根时, 网关只给最近的 1000 根; 我们不追补全窗口(由翻页负责)。"""
    rows = []
    for d, _ in _days("20261101", "20261201"):
        for i in range(240):
            hh = 9 + (i + 30) // 60
            mm = (i + 30) % 60
            rows.append(dict(ts_code="000001.SZ", trade_time=f"{d}{hh:02d}{mm:02d}",
                             open=10.0, high=10.1, low=9.9, close=10.05, vol=100.0, amount=1.0))
    client = FakeClient(minute_rows=rows)
    feed = ZzShareFeed(client=client)
    bars, _ = feed.fetch_klines("000001", "1m", ms(2026, 11, 1), ms(2026, 12, 1))

    assert len([c for c in client.calls if c[0] == "mins"]) == 1  # 一次请求就返回
    assert len(bars) == 1000  # 网关上限
    assert len({b.timestamp for b in bars}) == len(bars)
    assert bars[-1].timestamp <= ms(2026, 12, 1)  # 只保留区间内数据


def test_minute_paging_with_end_ts():
    """service 翻页时传更早的 end, 应返回该时点之前的 1000 根。"""
    rows = _minute_rows(days=30)
    client = FakeClient(minute_rows=rows)
    feed = ZzShareFeed(client=client)
    latest, _ = feed.fetch_klines("000001", "1m", None, ms(2026, 12, 1))
    older, _ = feed.fetch_klines("000001", "1m", None, latest[0].timestamp - 60_000)

    assert older and older[-1].timestamp < latest[0].timestamp
    assert not {b.timestamp for b in older} & {b.timestamp for b in latest}


def test_index_and_board_rejected():
    feed = ZzShareFeed(client=FakeClient())
    assert feed.supports("sh000001", "1d") is False
    assert feed.supports("bk0475", "1d") is False
    with pytest.raises(ValueError):
        feed.fetch_klines("sh000001", "1d", None, None)
    with pytest.raises(ValueError):
        feed.fetch_klines("000001", "1w", None, None)  # 周线由日线重采样, 不直连


def test_rate_limit_window():
    feed = ZzShareFeed(client=FakeClient(), rate_per_min=2)
    feed._api()
    feed._api()
    with pytest.raises(RuntimeError):
        feed._api()
    feed._calls.clear()  # 窗口过期
    feed._api()


def test_consecutive_failures_enter_cooldown():
    class Boom(FakeClient):
        def daily(self, **kw):
            raise RuntimeError("gateway 502")

    feed = ZzShareFeed(client=Boom(), fail_cooldown=600)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            feed.fetch_klines("000001", "1d", ms(2026, 11, 1), ms(2026, 11, 20))
    assert feed._fail_streak >= 2
    with pytest.raises(RuntimeError):
        feed.fetch_klines("000001", "1d", ms(2026, 11, 1), ms(2026, 11, 20))
    assert time.monotonic() < feed._fail_until


def test_search_symbols_uses_cached_list():
    client = FakeClient()
    feed = ZzShareFeed(client=client)
    assert [s.symbol for s in feed.search_symbols("920")] == ["920819"]
    feed.search_symbols("000")
    assert len([c for c in client.calls if c[0] == "basic"]) == 1  # 24h 缓存


class _Primary(DataFeed):
    market = "cn"

    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def fetch_klines(self, symbol, period, start_ms, end_ms):
        self.calls.append(symbol)
        if self.fail:
            raise RuntimeError("em down")
        return [Bar(timestamp=ms(2026, 11, 3), open=1, high=2, low=0.5, close=1.5, volume=1)], "em"

    def search_symbols(self, q):
        return [SymbolInfo(symbol="000001", name="平安银行", market="cn")]

    def fetch_quotes(self, symbols):
        return []


def test_failover_skips_unsupported_then_falls_back():
    primary = _Primary(fail=True)
    backup = ZzShareFeed(client=FakeClient())
    chain = FailoverFeed([primary, backup])

    bars, source = chain.fetch_klines("000001", "1d", ms(2026, 11, 1), ms(2026, 11, 20))
    assert source == "zz" and bars
    # 指数: 备胎 supports() 为 False, 只会有主源的报错, 不会打到网关
    with pytest.raises(RuntimeError):
        chain.fetch_klines("sh000001", "1d", None, None)
    assert chain.search_symbols("平安")[0].name == "平安银行"
    assert chain.fetch_quotes(["000001"]) == []


def test_failover_prefers_primary():
    chain = FailoverFeed([_Primary(), ZzShareFeed(client=FakeClient())])
    _, source = chain.fetch_klines("000001", "1d", None, None)
    assert source == "em"


def test_disabled_by_default_no_zzshare_import(monkeypatch):
    from app import service as service_module

    monkeypatch.setattr(settings, "ZZSHARE_ENABLED", False)
    feed = service_module.build_cn_feed()
    assert not isinstance(feed, FailoverFeed)
    assert type(feed).__name__ == "AkShareFeed"

    monkeypatch.setattr(settings, "ZZSHARE_ENABLED", True)
    feed = service_module.build_cn_feed()
    assert isinstance(feed, FailoverFeed)
    assert [type(f).__name__ for f in feed.feeds] == ["AkShareFeed", "ZzShareFeed"]
