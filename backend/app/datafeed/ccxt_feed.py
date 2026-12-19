from ..schema import Bar, SymbolInfo
from .base import DataFeed


class CcxtFeed(DataFeed):
    """crypto 数据源占位, M2 接入 CCXT 后实现。

    届时在 service 注册 self.feeds["crypto"] = CcxtFeed() 即可,
    上层(缓存/API/前端)无需任何改动。
    """

    market = "crypto"

    def fetch_klines(self, symbol, period, start_ms, end_ms) -> tuple[list[Bar], str]:
        raise NotImplementedError("CCXT 数据源将在 M2 接入")

    def search_symbols(self, q: str) -> list[SymbolInfo]:
        raise NotImplementedError("CCXT 数据源将在 M2 接入")
