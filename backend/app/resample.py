from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from .schema import Bar

TZ = ZoneInfo("Asia/Shanghai")

# 周锚点显式定为周日结束, 与 A 股"周一~周五"交易周对齐
_PERIOD_RULE = {"W": "W-SUN", "M": "M"}


def resample_bars(bars: list[Bar], rule: str) -> list[Bar]:
    """日线 -> 周('W')/月('M')K线。

    bar 时间戳取该组最后一个交易日, 保证周/月K线与实际交易日对齐。
    注意必须用上海时区的朴素本地日期分组: 直接 to_datetime(unit='ms')
    会得到 UTC 时间, 跨周日/月末的 bar 会被分进上一周期。
    """
    if not bars:
        return []
    df = pd.DataFrame([b.model_dump() for b in bars])
    df["dt"] = df["timestamp"].map(
        lambda ts: datetime.fromtimestamp(ts / 1000, TZ).replace(tzinfo=None)
    )
    rule = _PERIOD_RULE.get(rule, rule)
    grouped = df.groupby(df["dt"].dt.to_period(rule))
    out = grouped.agg(
        timestamp=("timestamp", "last"),
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
    )
    out = out.dropna(subset=["open", "high", "low", "close"])
    return [
        Bar(
            timestamp=int(r.timestamp),
            open=float(r.open),
            high=float(r.high),
            low=float(r.low),
            close=float(r.close),
            volume=float(r.volume),
        )
        for r in out.itertuples(index=False)
    ]
