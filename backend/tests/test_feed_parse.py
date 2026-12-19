import pandas as pd

from app.datafeed.akshare_feed import AkShareFeed, _parse_time


def test_parse_time_formats():
    assert _parse_time("2026-11-28") is not None
    assert _parse_time("2026-11-29 10:31:00") is not None
    assert _parse_time("垃圾数据") is None


def test_df_to_bars_daily_columns():
    df = pd.DataFrame(
        [
            {"日期": "2026-11-27", "开盘": "10.0", "最高": "12.0", "最低": "9.5", "收盘": "11.0", "成交量": "123000"},
            {"日期": "2026-11-28", "开盘": "11.0", "最高": "11.5", "最低": "10.0", "收盘": "10.5", "成交量": "80000"},
        ]
    )
    bars = AkShareFeed._df_to_bars(df)
    assert len(bars) == 2
    assert bars[0].open == 10.0 and bars[0].close == 11.0
    assert bars[0].high == 12.0 and bars[0].low == 9.5
    assert bars[1].volume == 80000
    assert bars[1].timestamp > bars[0].timestamp


def test_df_to_bars_minute_columns_and_missing_volume():
    df = pd.DataFrame(
        [
            {"时间": "2026-11-28 09:31:00", "开盘": "10.0", "最高": "10.2", "最低": "9.9", "收盘": "10.1", "成交量": None},
        ]
    )
    bars = AkShareFeed._df_to_bars(df)
    assert len(bars) == 1
    assert bars[0].volume == 0.0


def test_df_to_bars_skips_rows_with_nan_price():
    df = pd.DataFrame(
        [
            {"日期": "2026-11-26", "开盘": None, "最高": None, "最低": None, "收盘": None, "成交量": "0"},
            {"日期": "2026-11-27", "开盘": "10.0", "最高": "12.0", "最低": "9.5", "收盘": "11.0", "成交量": "123"},
        ]
    )
    bars = AkShareFeed._df_to_bars(df)
    assert len(bars) == 1


def test_df_to_bars_empty_or_unknown():
    assert AkShareFeed._df_to_bars(pd.DataFrame()) == []
    assert AkShareFeed._df_to_bars(pd.DataFrame({"foo": [1]})) == []


def test_df_to_bars_english_columns_with_volume_unit():
    # 腾讯/新浪返回英文列, 成交量单位为股, 需 ÷100 转成与东财一致的手
    df = pd.DataFrame(
        [
            {"date": "2026-11-27", "open": 10.0, "high": 12.0, "low": 9.5, "close": 11.0, "volume": 12300000.0, "amount": 1.0},
        ]
    )
    bars = AkShareFeed._df_to_bars(df, volume_div=100.0)
    assert len(bars) == 1
    assert bars[0].close == 11.0
    assert bars[0].volume == 123000.0


def test_symbol_prefix():
    from app.datafeed.akshare_feed import _prefixed

    assert _prefixed("000001") == "sz000001"
    assert _prefixed("300750") == "sz300750"
    assert _prefixed("600519") == "sh600519"
    assert _prefixed("830799") is None  # 北交所不支持备选源
