from enum import Enum

from pydantic import BaseModel


class Period(str, Enum):
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "60m"
    D1 = "1d"
    W1 = "1w"
    MO = "1M"


MINUTE_PERIODS = {"1m", "5m", "15m", "30m", "60m"}


class Bar(BaseModel):
    """统一K线, 与 KLineCharts 的 KLineData 字段一一对齐。timestamp 为毫秒。"""

    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    turnover: float | None = None  # 换手率%, 筹码分布用; 备选源无此列


class SymbolInfo(BaseModel):
    symbol: str
    name: str
    market: str


class Quote(BaseModel):
    """最新报价, change/change_pct 相对昨收。"""

    symbol: str
    name: str
    price: float
    change: float
    change_pct: float


class KlineResponse(BaseModel):
    symbol: str
    period: Period
    has_more: bool
    stale: bool = False  # True 表示远端失败, 返回的是缓存数据
    source: str = "cache"  # 本次数据最近一次的来源: em/tx/sina/cache
    bars: list[Bar]


class QuotesResponse(BaseModel):
    quotes: list[Quote]
    stale: bool = False


class ChipsResponse(BaseModel):
    """筹码分布(基于日线换手率衰减模型)"""

    symbol: str
    prices: list[float]  # 各价格档位(由低到高)
    weights: list[float]  # 归一化筹码权重(与 prices 一一对应, 总和为1)
    avg_cost: float  # 平均成本
    profit_ratio: float  # 获利盘比例(成本低于现价的筹码占比, 0~1)
    range70: list[float]  # 70% 筹码集中区间 [低, 高]
    range90: list[float]  # 90% 筹码集中区间 [低, 高]
    current_price: float
    bars_used: int
    stale: bool = False
