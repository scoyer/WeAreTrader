"""筹码分布(持仓成本分布)计算。

经典换手率衰减模型: 每个交易日, 存量筹码按换手率 t 衰减 (1-t),
当日成交按 t 的权重均匀分布到 [low, high] 价格区间。
输出归一化的价格档位权重与常用统计量(平均成本/获利盘/集中区间)。
"""

from __future__ import annotations

import statistics

from .schema import Bar

MIN_BARS = 60


def _weighted_band(prices: list[float], weights: list[float], ratio: float) -> tuple[float, float]:
    """包含 ratio 总权重的居中价格区间。"""
    target_lo = (1 - ratio) / 2
    target_hi = 1 - target_lo
    i_lo, i_hi = 0, len(prices) - 1
    acc = 0.0
    for i, w in enumerate(weights):
        acc += w
        if acc >= target_lo:
            i_lo = i
            break
    acc = 0.0
    for i, w in enumerate(weights):
        acc += w
        if acc >= target_hi:
            i_hi = i
            break
    return prices[i_lo], prices[i_hi]


def compute_chips(bars: list[Bar], bins: int = 120) -> dict | None:
    """由日线序列计算筹码分布, 数据不足返回 None。bars 需按时间升序。"""
    if len(bars) < MIN_BARS or bins < 8:
        return None
    lo = min(b.low for b in bars)
    hi = max(b.high for b in bars)
    if hi <= lo:
        # 全序列单一价格的退化情形, 给一个极小区间避免除零
        hi = lo + max(lo * 0.001, 0.01)
        lo -= max(lo * 0.001, 0.01)
    width = (hi - lo) / bins

    # 流通盘估计: 优先用「成交量/换手率」的中位数; 无换手率数据时用最大量的1/20兜底
    ratios = [
        b.volume / (b.turnover / 100)
        for b in bars
        if b.turnover and b.turnover > 0 and b.volume > 0
    ]
    if ratios:
        float_est = statistics.median(ratios)
    else:
        float_est = max(b.volume for b in bars) * 20

    weights = [0.0] * bins
    for b in bars:
        if b.turnover and b.turnover > 0:
            t = b.turnover / 100
        elif float_est > 0:
            t = b.volume / float_est
        else:
            t = 0.15
        t = max(0.0, min(t, 1.0))

        # 存量衰减
        keep = 1.0 - t
        for i in range(bins):
            weights[i] *= keep
        # 当日筹码均匀铺到 [low, high]
        i0 = min(bins - 1, max(0, int((b.low - lo) / width)))
        i1 = min(bins - 1, max(0, int((b.high - lo) / width)))
        add = t / (i1 - i0 + 1)
        for i in range(i0, i1 + 1):
            weights[i] += add

    total = sum(weights)
    if total <= 0:
        return None
    weights = [w / total for w in weights]
    prices = [lo + (i + 0.5) * width for i in range(bins)]

    avg_cost = sum(p * w for p, w in zip(prices, weights))
    close = bars[-1].close
    # bin 区间覆盖现价即视为不亏(bin 下沿 <= 现价)
    profit_ratio = sum(w for p, w in zip(prices, weights) if p - width / 2 <= close)
    return {
        "prices": prices,
        "weights": weights,
        "avg_cost": round(avg_cost, 4),
        "profit_ratio": round(profit_ratio, 4),
        "range70": [round(v, 4) for v in _weighted_band(prices, weights, 0.70)],
        "range90": [round(v, 4) for v in _weighted_band(prices, weights, 0.90)],
        "current_price": close,
        "bars_used": len(bars),
    }
