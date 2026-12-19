"""按顺序尝试多个数据源。

主源(东财/腾讯/新浪)能处理绝大多数标的; 备胎(zzshare)只在前者抛错时接手
(如北交所——免费接口都拿不到)。搜索/报价等可选接口统一交给第一个能实现的源,
避免备胎(网关延迟高)抢走本来很快的路径。
"""
from __future__ import annotations

import logging

from ..schema import Bar, Quote, SymbolInfo
from .base import DataFeed

log = logging.getLogger(__name__)


class FailoverFeed(DataFeed):
    market = "cn"

    def __init__(self, feeds: list[DataFeed], market: str = "cn"):
        if not feeds:
            raise ValueError("FailoverFeed 至少需要一个数据源")
        self.feeds = feeds
        self.market = market

    def fetch_klines(
        self, symbol: str, period: str, start_ms: int | None, end_ms: int | None
    ) -> tuple[list[Bar], str]:
        errors: list[str] = []
        for feed in self.feeds:
            supports = getattr(feed, "supports", None)
            if supports is not None and not supports(symbol, period):
                continue  # 明确不支持的标的(如指数/板块/未知周期)直接跳过, 不浪费一次请求
            try:
                return feed.fetch_klines(symbol, period, start_ms, end_ms)
            except Exception as e:
                errors.append(f"{type(feed).__name__}: {e}")
        if errors:
            raise RuntimeError(f"所有数据源均失败 {symbol} {period}: " + "; ".join(errors))
        raise RuntimeError(f"无数据源支持该标的: {symbol} {period}")

    def search_symbols(self, q: str) -> list[SymbolInfo]:
        last: Exception | None = None
        for feed in self.feeds:
            try:
                result = feed.search_symbols(q)
                if result:
                    return result
            except Exception as e:  # 备胎搜索失败不影响主源结果
                last = e
                log.warning("%s 搜索失败: %s", type(feed).__name__, e)
        if last is not None:
            log.warning("所有数据源搜索均失败: %s", last)
        return []

    def fetch_quotes(self, symbols: list[str]) -> list[Quote]:
        last: Exception | None = None
        for feed in self.feeds:
            try:
                return feed.fetch_quotes(symbols)
            except NotImplementedError as e:
                last = last or e
            except Exception as e:  # 批量报价失败换下一个源, 不把整页拖挂
                last = e
                log.warning("%s 批量报价失败: %s", type(feed).__name__, e)
        if last is not None:
            raise last
        raise NotImplementedError

    def get_stock_boards(self, symbol: str) -> list[str]:
        for feed in self.feeds:
            fn = getattr(feed, "get_stock_boards", None)
            if fn is None:
                continue
            try:
                return fn(symbol)
            except Exception:
                continue
        return []
