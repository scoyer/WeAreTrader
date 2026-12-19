from app.chips import compute_chips
from app.schema import Bar

BASE_TS = 1_700_000_000_000
DAY = 86_400_000


def flat_bar(i, price, turnover=None, volume=1000.0):
    return Bar(
        timestamp=BASE_TS + i * DAY, open=price, high=price, low=price, close=price,
        volume=volume, turnover=turnover,
    )


def test_chips_basic_distribution():
    # 100 天在 10 元(换手2%), 4 天涨到 20 元, 最后一天崩到 12 元(换手10%)
    bars = [flat_bar(i, 10.0, turnover=2.0) for i in range(100)]
    bars += [flat_bar(100 + i, 20.0, turnover=2.0) for i in range(4)]
    bars.append(
        Bar(timestamp=BASE_TS + 104 * DAY, open=20, high=20, low=12, close=12,
            volume=1000.0, turnover=10.0)
    )
    r = compute_chips(bars, bins=60)
    assert r is not None
    assert abs(sum(r["weights"]) - 1.0) < 1e-6
    # 大部分筹码成本在 10 元仍获利, 20 元附近套牢
    assert 0.7 < r["profit_ratio"] < 0.98
    assert 10.5 < r["avg_cost"] < 13.0
    assert r["current_price"] == 12.0
    # 集中区间嵌套: 70% 区间在 90% 区间之内
    assert r["range90"][0] <= r["range70"][0] <= r["range70"][1] <= r["range90"][1]
    # 大头在低价位: 峰值价格应靠近 10 而不是 20
    peak = r["prices"][r["weights"].index(max(r["weights"]))]
    assert peak < 15


def test_chips_insufficient_bars():
    bars = [flat_bar(i, 10.0) for i in range(30)]
    assert compute_chips(bars) is None


def test_chips_without_turnover_falls_back():
    # 备选源没有换手率列, 用成交量/流通盘估计兜底, 不应崩溃
    bars = [flat_bar(i, 10.0 + i * 0.05, volume=1000.0) for i in range(80)]
    r = compute_chips(bars, bins=40)
    assert r is not None
    assert abs(sum(r["weights"]) - 1.0) < 1e-6


def test_chips_single_price_series():
    bars = [flat_bar(i, 10.0, turnover=1.0) for i in range(80)]
    r = compute_chips(bars, bins=20)
    assert r is not None
    assert abs(r["avg_cost"] - 10.0) < 0.5
    assert r["profit_ratio"] > 0.99  # 现价==成本
