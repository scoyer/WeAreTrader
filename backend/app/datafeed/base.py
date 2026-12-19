from abc import ABC, abstractmethod

from ..schema import Bar, Quote, SymbolInfo


class DataFeed(ABC):
    """行情数据源抽象。

    上层(缓存/服务/API)只依赖本接口; A股用 akshare 实现,
    crypto 用 CCXT 实现(M2), 新市场只需增加一个子类。
    """

    market: str

    @abstractmethod
    def fetch_klines(
        self,
        symbol: str,
        period: str,
        start_ms: int | None,
        end_ms: int | None,
    ) -> tuple[list[Bar], str]:
        """拉取 [start_ms, end_ms] 闭区间的K线, 返回 (bars, 数据源名)。"""

    @abstractmethod
    def search_symbols(self, q: str) -> list[SymbolInfo]:
        """按代码前缀或名称模糊搜索标的。"""

    def fetch_quotes(self, symbols: list[str]) -> list[Quote]:
        """批量最新报价(现价/涨跌), 可选实现。"""
        raise NotImplementedError
