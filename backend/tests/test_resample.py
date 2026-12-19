from app.resample import resample_bars

from .helpers import bar, ms


def test_weekly_resample():
    # 两周: 11-02(一)~11-06(五), 11-09(一)~11-13(五)
    days = [
        bar(ms(2026, 11, 2), 10.0, volume=100),
        bar(ms(2026, 11, 3), 11.0, high=11.5, volume=200),
        bar(ms(2026, 11, 4), 10.5, low=9.5, volume=150),
        bar(ms(2026, 11, 5), 10.8, volume=120),
        bar(ms(2026, 11, 6), 11.2, volume=180),
        bar(ms(2026, 11, 9), 11.5, volume=90),
        bar(ms(2026, 11, 10), 11.0, high=12.0, volume=110),
        bar(ms(2026, 11, 11), 10.9, low=10.1, volume=130),
        bar(ms(2026, 11, 12), 11.1, volume=140),
        bar(ms(2026, 11, 13), 11.4, volume=160),
    ]
    out = resample_bars(days, "W")
    assert len(out) == 2
    w1, w2 = out
    # 时间戳取该周最后一个交易日
    assert w1.timestamp == ms(2026, 11, 6)
    assert w2.timestamp == ms(2026, 11, 13)
    assert w1.open == 10.0 and w1.close == 11.2
    assert w1.high == 11.5 and w1.low == 9.5
    assert w1.volume == 100 + 200 + 150 + 120 + 180
    assert w2.open == 11.5 and w2.close == 11.4


def test_monthly_resample():
    days = [
        bar(ms(2026, 10, 30), 9.0, volume=10),
        bar(ms(2026, 11, 2), 10.0, volume=20),
        bar(ms(2026, 11, 28), 11.0, volume=30),
    ]
    out = resample_bars(days, "M")
    assert len(out) == 2
    assert out[0].timestamp == ms(2026, 10, 30)
    assert out[1].timestamp == ms(2026, 11, 28)
    assert out[1].volume == 50


def test_resample_empty():
    assert resample_bars([], "W") == []


def test_month_boundary_uses_shanghai_date():
    # 11-01 00:00 上海时间 == 10-31 16:00 UTC, 必须归入 11 月而非 10 月
    days = [
        bar(ms(2026, 10, 30), 9.0, volume=10),
        bar(ms(2026, 11, 1), 9.5, volume=15),
        bar(ms(2026, 11, 2), 10.0, volume=20),
    ]
    out = resample_bars(days, "M")
    assert len(out) == 2
    assert out[0].timestamp == ms(2026, 10, 30)
    assert out[1].timestamp == ms(2026, 11, 2)
    assert out[1].volume == 35

