from datetime import datetime
from zoneinfo import ZoneInfo

from app.schema import Bar

TZ = ZoneInfo("Asia/Shanghai")


def ms(y, m, d, hh=0, mm=0):
    return int(datetime(y, m, d, hh, mm, tzinfo=TZ).timestamp() * 1000)


def bar(ts, close, open_=None, high=None, low=None, volume=100.0):
    open_ = open_ if open_ is not None else close
    return Bar(
        timestamp=ts,
        open=open_,
        high=high if high is not None else max(open_, close),
        low=low if low is not None else min(open_, close),
        close=close,
        volume=volume,
    )
