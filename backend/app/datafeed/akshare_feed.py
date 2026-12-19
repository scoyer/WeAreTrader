from __future__ import annotations

import logging
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from ..schema import Bar, Quote, SymbolInfo
from .base import DataFeed

log = logging.getLogger(__name__)

TZ = ZoneInfo("Asia/Shanghai")

# 按类别的东财失败标记: 失败后 _EM_FAIL_TTL 内该类别直接走备胎,
# 避免封禁期间每个新标的都陪跑一次东财超时; 恢复成功后自动清除
_EM_FAIL_TTL = 600.0

# akshare 东财接口的分钟 period 取值
_AK_MINUTE = {"1m": "1", "5m": "5", "15m": "15", "30m": "30", "60m": "60"}

# 常用大盘指数(静态维护; 指数符号带交易所前缀, 与 6 位个股代码隔离)
_MAJOR_INDEXES: list[tuple[str, str]] = [
    ("sh000001", "上证指数"),
    ("sz399001", "深证成指"),
    ("sz399006", "创业板指"),
    ("sh000688", "科创50"),
    ("sh000300", "沪深300"),
    ("sh000905", "中证500"),
    ("sh000852", "中证1000"),
    ("sh000016", "上证50"),
    ("sz399303", "国证2000"),
    ("sz399005", "中小100"),
]


def _classify(symbol: str) -> str:
    """符号路由: bkXXXX=板块, sh/sz+6位=指数, 其余=个股。"""
    if symbol.startswith("bk") and symbol[2:].isdigit():
        return "board"
    if len(symbol) == 8 and symbol[:2] in ("sh", "sz", "bj") and symbol[2:].isdigit():
        return "index"
    return "stock"

# 列名别名: 东财是中文, 腾讯/新浪是英文, 统一映射
_COL_ALIASES = {
    "时间": "时间", "日期": "日期", "date": "日期", "day": "日期",
    "开盘": "开盘", "open": "开盘",
    "最高": "最高", "high": "最高",
    "最低": "最低", "low": "最低",
    "收盘": "收盘", "close": "收盘",
    "成交量": "成交量", "volume": "成交量",
    "换手率": "换手率",
}


def _to_ms(dt: datetime) -> int:
    return int(dt.replace(tzinfo=TZ).timestamp() * 1000)


def _parse_time(val) -> int | None:
    s = str(val).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return _to_ms(datetime.strptime(s, fmt))
        except ValueError:
            continue
    return None


def _prefixed(symbol: str) -> str | None:
    """腾讯/新浪需要带交易所前缀; 仅支持沪深, 北交所返回 None。"""
    if symbol.startswith(("0", "3")):
        return "sz" + symbol
    if symbol.startswith("6"):
        return "sh" + symbol
    return None


class AkShareFeed(DataFeed):
    """A股行情, 多源回退: 东财 -> 腾讯 -> 新浪(仅日线/分钟为东财独占)。

    所有 akshare 的字段名/接口变动都集中在本文件, 便于跟进升级。
    三家的前复权数据可能存在小幅差异, 降级混用时可接受:
    主源恢复后增量 upsert 会自动覆盖修正。
    """

    market = "cn"

    def __init__(self):
        self._symbol_table: pd.DataFrame | None = None
        self._symbol_table_at: datetime | None = None
        # 板块注册表: bk代码 -> {name, kind, price, change, change_pct}
        self._board_by_code: dict[str, dict] = {}
        self._boards_at = 0.0
        # 各数据类别的东财失败标记: category -> 单调钟失败时刻
        self._em_fail: dict[str, float] = {}

    def _em_blocked(self, category: str) -> bool:
        t = self._em_fail.get(category)
        return t is not None and (time.monotonic() - t) < _EM_FAIL_TTL

    def _mark_em_fail(self, category: str) -> None:
        self._em_fail[category] = time.monotonic()

    def _mark_em_ok(self, category: str) -> None:
        self._em_fail.pop(category, None)

    def fetch_klines(self, symbol, period, start_ms, end_ms) -> tuple[list[Bar], str]:
        import akshare as ak  # 延迟导入, 不拖慢应用启动

        if start_ms is not None:
            start_dt = datetime.fromtimestamp(start_ms / 1000, TZ)
        else:
            start_dt = None
        if end_ms is not None:
            end_dt = datetime.fromtimestamp(end_ms / 1000, TZ)
        else:
            end_dt = None

        kind = _classify(symbol)
        if kind == "index":
            return self._fetch_index(ak, symbol, period, start_dt, end_dt, start_ms, end_ms)
        if kind == "board":
            return self._fetch_board(ak, symbol, period, start_dt, end_dt, start_ms, end_ms)

        if period in _AK_MINUTE:
            df, source = self._fetch_minute(ak, symbol, _AK_MINUTE[period], start_dt, end_dt)
            bars = self._df_to_bars(df, volume_div=100.0 if source != "em" else 1.0)
            if source == "sina":
                # 新浪分钟接口无日期参数(固定返回近期全量), 按窗口裁剪
                bars = [
                    b
                    for b in bars
                    if (start_ms is None or b.timestamp >= start_ms)
                    and (end_ms is None or b.timestamp <= end_ms)
                ]
            return bars, source
        if period == "1d":
            df, source = self._fetch_daily(ak, symbol, start_dt, end_dt)
            # 腾讯/新浪成交量单位是股, 东财是手, 统一成手
            return self._df_to_bars(df, volume_div=100.0 if source != "em" else 1.0), source
        raise ValueError(f"akshare 数据源不支持周期: {period}")

    # ---------- 指数(日线: 东财->腾讯->新浪; 分钟: 东财) ----------

    def _fetch_index(self, ak, symbol, period, start_dt, end_dt, start_ms, end_ms):
        code = symbol[2:]
        if period == "1d":
            s = start_dt.strftime("%Y%m%d") if start_dt else "19900101"
            e = end_dt.strftime("%Y%m%d") if end_dt else "21000101"
            errors: list[str] = []
            if not self._em_blocked("index_daily"):
                try:
                    result = AkShareFeed._df_to_bars(
                        ak.index_zh_hist_em(symbol=code, period="daily", start_date=s, end_date=e)
                    ), "em"
                    self._mark_em_ok("index_daily")
                    return result
                except Exception as err:
                    self._mark_em_fail("index_daily")
                    errors.append(f"em: {err}")
            # 腾讯/新浪日线无日期裁剪(全量), 解析后按窗口裁
            for fn_name, tag in (("index_zh_daily_tx", "tx"), ("index_zh_daily_sina", "sina")):
                fn = getattr(ak, fn_name, None)
                if fn is None:
                    continue
                try:
                    bars = AkShareFeed._df_to_bars(fn(symbol=symbol))
                    bars = [
                        b
                        for b in bars
                        if (start_ms is None or b.timestamp >= start_ms)
                        and (end_ms is None or b.timestamp <= end_ms)
                    ]
                    return bars, tag
                except Exception as err:
                    errors.append(f"{tag}: {err}")
            raise RuntimeError("所有指数日线数据源均失败: " + "; ".join(errors))
        if period in _AK_MINUTE:
            s = start_dt.strftime("%Y-%m-%d %H:%M:%S") if start_dt else "1990-01-01 09:00:00"
            e = end_dt.strftime("%Y-%m-%d %H:%M:%S") if end_dt else "2100-01-01 15:00:00"
            df = ak.index_zh_hist_min_em(symbol=code, period=_AK_MINUTE[period], start_date=s, end_date=e)
            return AkShareFeed._df_to_bars(df), "em"
        raise ValueError(f"指数不支持周期: {period}")

    # ---------- 板块(东财, 按名称取数, 注册表做代码映射) ----------

    def _ensure_boards(self, ttl: float) -> dict[str, dict]:
        # Directory/quotes are read locally; search never crawls all boards.
        from ..boards import board_service
        for board in board_service.cache.directory():
            code = board['id']
            previous = self._board_by_code.get(code, {})
            self._board_by_code[code] = {**previous, **board, 'price': previous.get('price', 0), 'change': previous.get('change', 0), 'change_pct': previous.get('change_pct', 0)}
            snapshot = board_service.cache.read('board:' + code)[0]
            if snapshot and snapshot.get('quote'):
                self._board_by_code[code].update({k: v for k, v in snapshot['quote'].items() if v is not None})
        return self._board_by_code

    def _fetch_board(self, ak, symbol, period, start_dt, end_dt, start_ms, end_ms):
        from ..boards import board_service
        rows = board_service.provider.klines(symbol, period, start_dt, end_dt)
        if not rows:
            return [], 'em'
        frame = pd.DataFrame(rows, columns=['日期', '开盘', '收盘', '最高', '最低', '成交量', '成交额', '振幅', '涨跌幅', '涨跌额', '换手率'])
        bars = self._df_to_bars(frame)
        return [bar for bar in bars if (start_ms is None or bar.timestamp >= start_ms) and (end_ms is None or bar.timestamp <= end_ms)], 'em'

    def _fetch_daily(self, ak, symbol, start_dt, end_dt):
        s = start_dt.strftime("%Y%m%d") if start_dt else "19900101"
        e = end_dt.strftime("%Y%m%d") if end_dt else "21000101"
        errors: list[str] = []

        if not self._em_blocked("stock_daily"):
            fn = getattr(ak, "stock_zh_a_hist_em", None) or ak.stock_zh_a_hist
            try:
                result = fn(symbol=symbol, period="daily", start_date=s, end_date=e, adjust="qfq"), "em"
                self._mark_em_ok("stock_daily")
                return result
            except Exception as err:
                self._mark_em_fail("stock_daily")
                errors.append(f"em: {err}")

        p = _prefixed(symbol)
        if p:
            try:
                return ak.stock_zh_a_hist_tx(symbol=p, start_date=s, end_date=e, adjust="qfq"), "tx"
            except Exception as err:
                errors.append(f"tx: {err}")
            try:
                return ak.stock_zh_a_hist_sina(symbol=p, period="daily", start_date=s, end_date=e, adjust="qfq"), "sina"
            except Exception as err:
                errors.append(f"sina: {err}")
        else:
            errors.append("tx/sina: 北交所代码不支持备选源")

        raise RuntimeError("所有日线数据源均失败: " + "; ".join(errors))

    # ---------- 分钟线: 东财 -> 新浪 ----------

    def _fetch_minute(self, ak, symbol, period, start_dt, end_dt):
        s = start_dt.strftime("%Y-%m-%d %H:%M:%S") if start_dt else "1990-01-01 09:00:00"
        e = end_dt.strftime("%Y-%m-%d %H:%M:%S") if end_dt else "2100-01-01 15:00:00"
        errors: list[str] = []
        if not self._em_blocked("stock_minute"):
            try:
                try:
                    result = (
                        ak.stock_zh_a_hist_min_em(
                            symbol=symbol, period=period, start_date=s, end_date=e, adjust="qfq"
                        ),
                        "em",
                    )
                    self._mark_em_ok("stock_minute")
                    return result
                except TypeError:  # 旧版 akshare 无 adjust 参数
                    result = ak.stock_zh_a_hist_min_em(symbol=symbol, period=period, start_date=s, end_date=e), "em"
                    self._mark_em_ok("stock_minute")
                    return result
            except Exception as err:
                self._mark_em_fail("stock_minute")
                errors.append(f"em: {err}")
        p = _prefixed(symbol)
        if p:
            try:
                # 新浪分钟: 无日期参数, 返回近期全量, 由调用方裁剪窗口
                return ak.stock_zh_a_hist_min_sina(symbol=p, period=period, adjust="qfq"), "sina"
            except Exception as err:
                errors.append(f"sina: {err}")
        raise RuntimeError("所有分钟数据源均失败: " + "; ".join(errors))

    # ---------- 统一解析 ----------

    @staticmethod
    def _df_to_bars(df: pd.DataFrame, volume_div: float = 1.0) -> list[Bar]:
        if df is None or df.empty:
            return []
        df = df.rename(columns={c: _COL_ALIASES[c] for c in df.columns if c in _COL_ALIASES})
        time_col = next((c for c in ("时间", "日期") if c in df.columns), None)
        if time_col is None:
            log.warning("akshare 返回了未知列: %s", list(df.columns))
            return []
        keep = [time_col] + [
            c for c in ("开盘", "最高", "最低", "收盘", "成交量", "换手率") if c in df.columns
        ]
        df = df[keep].rename(
            columns={
                time_col: "ts",
                "开盘": "open",
                "最高": "high",
                "最低": "low",
                "收盘": "close",
                "成交量": "volume",
                "换手率": "turnover",
            }
        )
        df = df.dropna(subset=["open", "high", "low", "close"])
        df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0.0) / volume_div
        if "turnover" in df.columns:
            df["turnover"] = pd.to_numeric(df["turnover"], errors="coerce")
        df["ts"] = df["ts"].map(_parse_time)
        df = df.dropna(subset=["ts"]).sort_values("ts")
        has_turnover = "turnover" in df.columns
        return [
            Bar(
                timestamp=int(r.ts),
                open=float(r.open),
                high=float(r.high),
                low=float(r.low),
                close=float(r.close),
                volume=float(r.volume),
                turnover=float(r.turnover) if has_turnover and pd.notna(r.turnover) else None,
            )
            for r in df.itertuples(index=False)
        ]

    # ---------- 批量最新报价(个股/指数走腾讯, 板块走注册表 spot) ----------

    @staticmethod
    def _parse_tencent_quotes(text: str, symmap: dict[str, str]) -> list[Quote]:
        """解析腾讯 qt.gtimg.cn 批量报价, symmap: 带前缀符号 -> 原始符号。"""
        out: list[Quote] = []
        for seg in text.strip().split(";"):
            seg = seg.strip()
            if '="' not in seg:
                continue
            var, payload = seg.split('="', 1)
            fields = payload.rstrip('"').split("~")
            # 腾讯字段: [1]名称 [3]现价 [4]昨收; 涨跌用现价-昨收自算(指数/个股字段位不同, 自算最稳)
            if len(fields) < 5:
                continue
            prefixed = var.split("v_", 1)[-1]
            symbol = symmap.get(prefixed)
            if not symbol:
                continue
            try:
                price = float(fields[3])
                prev = float(fields[4])
            except ValueError:
                continue  # 停牌等无有效报价
            change = price - prev
            pct = (change / prev * 100) if prev else 0.0
            out.append(
                Quote(symbol=symbol, name=fields[1], price=price, change=change, change_pct=pct)
            )
        return out

    def fetch_quotes(self, symbols: list[str]) -> list[Quote]:
        import requests

        symmap: dict[str, str] = {}
        board_codes: list[str] = []
        for s in symbols:
            kind = _classify(s)
            if kind == "board":
                board_codes.append(s)
            elif kind == "index":
                symmap[s] = s  # 指数本身就是带前缀符号
            else:
                p = _prefixed(s)
                if p:
                    symmap[p] = s

        out: list[Quote] = []
        if symmap:
            try:
                r = requests.get("https://qt.gtimg.cn/q=" + ",".join(symmap), timeout=5)
                r.encoding = "gbk"
                out.extend(self._parse_tencent_quotes(r.text, symmap))
            except Exception as err:
                log.warning("腾讯报价失败: %s", err)
        if board_codes:
            from ..boards import board_service
            for code in board_codes:
                board_service.detail(code)
            boards = self._ensure_boards(30)  # 板块 spot 30 秒缓存
            for code in board_codes:
                info = boards.get(code)
                if info and info["price"] > 0:
                    out.append(
                        Quote(
                            symbol=code,
                            name=info["name"],
                            price=info["price"],
                            change=info["change"],
                            change_pct=info["change_pct"],
                        )
                    )
        return out

    # ---------- 个股所属板块(东财 sstock, 行业+概念名) ----------

    @staticmethod
    def _parse_sstock_boards(data: dict) -> list[str]:
        """f127=行业, f140~f149=概念; '-' 与空值跳过。"""
        names: list[str] = []
        industry = data.get("f127")
        if industry and str(industry).strip() not in ("", "-"):
            names.append(str(industry).strip())
        for i in range(140, 150):
            v = data.get(f"f{i}")
            if v and str(v).strip() not in ("", "-"):
                names.append(str(v).strip())
        return names

    def get_stock_boards(self, symbol: str) -> list[str]:
        from ..boards import board_service
        return [board['name'] for board in board_service.stock(symbol)['boards']]

    # ---------- 标的搜索 ----------

    def search_symbols(self, q: str) -> list[SymbolInfo]:
        q = q.strip()
        if not q:
            # 空搜索返回常用指数, 方便快速切换大盘
            return [SymbolInfo(symbol=s, name=n, market=self.market) for s, n in _MAJOR_INDEXES]

        results: list[SymbolInfo] = []
        # 指数(静态表)
        for s, n in _MAJOR_INDEXES:
            if s.startswith(q) or q in n:
                results.append(SymbolInfo(symbol=s, name=n, market=self.market))
        # 板块(注册表)
        try:
            for code, info in self._ensure_boards(86400).items():
                if code.startswith(q) or q in info["name"]:
                    results.append(SymbolInfo(symbol=code, name=info["name"], market=self.market))
        except Exception as err:
            log.warning("板块搜索失败: %s", err)
        # 个股
        self._ensure_symbol_table()
        df = self._symbol_table
        if df is not None and not df.empty:
            mask = df["code"].str.startswith(q) | df["name"].str.contains(q, case=False, na=False, regex=False)
            for r in df[mask].head(30).itertuples(index=False):
                results.append(SymbolInfo(symbol=r.code, name=r.name, market=self.market))
        return results[:30]

    def _ensure_symbol_table(self):
        now = datetime.now(TZ)
        if (
            self._symbol_table is not None
            and self._symbol_table_at is not None
            and (now - self._symbol_table_at).total_seconds() < 86400
        ):
            return
        import akshare as ak

        df = ak.stock_info_a_code_name()
        if df is not None and not df.empty:
            self._symbol_table = df[["code", "name"]].dropna()
            self._symbol_table_at = now
