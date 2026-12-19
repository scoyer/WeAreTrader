import pandas as pd

from app.datafeed.akshare_feed import AkShareFeed


class FakeAkBanned:
    """东财被封: _em 接口抛错, 腾讯正常。"""

    def stock_zh_a_hist_em(self, **kw):
        raise RuntimeError("push2 ban")

    def stock_zh_a_hist_tx(self, **kw):
        return pd.DataFrame(
            [{"date": "2026-11-27", "open": 10.0, "high": 11.0, "low": 9.0, "close": 10.5, "volume": 100.0}]
        )


class FakeAkOk(FakeAkBanned):
    def stock_zh_a_hist_em(self, **kw):
        return pd.DataFrame(
            [{"日期": "2026-11-27", "开盘": 10.0, "最高": 11.0, "最低": 9.0, "收盘": 10.5, "成交量": 100.0}]
        )


def test_em_failure_demotes_and_sticks_to_fallback():
    feed = AkShareFeed()

    # 东财失败 → 自动落到腾讯, 并给该类别打上失败标记
    df, source = feed._fetch_daily(FakeAkBanned(), "000001", None, None)
    assert source == "tx" and len(df) == 1
    assert feed._em_blocked("stock_daily") is True

    # 标记期内即使东财恢复也直接走备胎(不陪跑超时)
    df2, source2 = feed._fetch_daily(FakeAkOk(), "000001", None, None)
    assert source2 == "tx"

    # 标记过期后东财自动回到首选
    feed._em_fail["stock_daily"] = 0.0
    df3, source3 = feed._fetch_daily(FakeAkOk(), "000001", None, None)
    assert source3 == "em"


def test_em_marker_scoped_by_category():
    feed = AkShareFeed()
    feed._mark_em_fail("stock_daily")
    assert feed._em_blocked("stock_daily")
    assert not feed._em_blocked("stock_minute")  # 类别之间互不影响
    feed._mark_em_ok("stock_daily")
    assert not feed._em_blocked("stock_daily")


def test_minute_falls_to_sina_when_em_banned():
    class FakeAkMin(FakeAkBanned):
        def stock_zh_a_hist_min_sina(self, **kw):
            return pd.DataFrame(
                [{"day": "2026-11-27 15:00:00", "open": 10.0, "high": 11.0, "low": 9.0, "close": 10.5, "volume": 100.0}]
            )

    feed = AkShareFeed()
    bars, source = feed._fetch_minute(FakeAkMin(), "000001", "15", None, None)
    assert source == "sina" and len(bars) == 1
    assert feed._em_blocked("stock_minute") is True
