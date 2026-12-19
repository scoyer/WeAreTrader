import pytest
from types import SimpleNamespace
from app.boards import BoardCache


@pytest.fixture(autouse=True)
def isolated_board_directory(monkeypatch, tmp_path):
    cache = BoardCache(tmp_path / 'boards.db')
    monkeypatch.setattr('app.boards.board_service', SimpleNamespace(cache=cache, detail=lambda code: None))
    yield
    cache.conn.close()


import pandas as pd

from app.datafeed.akshare_feed import AkShareFeed, _classify


def test_classify_symbol():
    assert _classify("000001") == "stock"
    assert _classify("300750") == "stock"
    assert _classify("600519") == "stock"
    assert _classify("sh000001") == "index"
    assert _classify("sz399006") == "index"
    assert _classify("bk0475") == "board"
    assert _classify("bk1100") == "board"


def test_parse_tencent_quotes():
    text = (
        'v_sz000001="51~平安银行~000001~12.23~12.45~12.30~~~~";\n'
        'v_sh000001="1~上证指数~000001~3968.5~3905.2~3920.0~";'
    )
    quotes = AkShareFeed._parse_tencent_quotes(
        text, {"sz000001": "000001", "sh000001": "sh000001"}
    )
    assert len(quotes) == 2
    q = quotes[0]
    assert q.symbol == "000001" and q.name == "平安银行"
    assert q.price == 12.23
    assert abs(q.change - (12.23 - 12.45)) < 1e-9
    idx = quotes[1]
    assert idx.symbol == "sh000001" and idx.price == 3968.5
    assert abs(idx.change_pct - ((3968.5 - 3905.2) / 3905.2 * 100)) < 1e-6


def test_parse_tencent_quotes_skips_invalid():
    text = 'v_sz000001="51~平安银行~000001~~~12.30~";'
    assert AkShareFeed._parse_tencent_quotes(text, {"sz000001": "000001"}) == []


def test_search_merges_index_board_stock(monkeypatch):
    feed = AkShareFeed()
    monkeypatch.setattr(feed, '_ensure_symbol_table', lambda: None)
    # 注入离线数据, 不触网
    feed._symbol_table = pd.DataFrame({"code": ["000001", "600519"], "name": ["平安银行", "贵州茅台"]})
    feed._symbol_table_at = None
    feed._board_by_code = {
        "bk0475": {"name": "银行", "kind": "industry", "price": 1.0, "change": 0.0, "change_pct": 0.0},
    }
    feed._boards_at = 1e18  # 永不过期

    empty = feed.search_symbols("")
    assert any(s.symbol == "sh000001" and s.name == "上证指数" for s in empty)

    hits = feed.search_symbols("银行")
    names = [(s.symbol, s.name) for s in hits]
    assert ("bk0475", "银行") in names
    assert ("000001", "平安银行") in names

    idx_hits = feed.search_symbols("上证")
    assert any(s.symbol == "sh000001" for s in idx_hits)

    code_hits = feed.search_symbols("sh000")
    assert "sh000001" in [s.symbol for s in code_hits]
    assert all(s.symbol.startswith("sh") for s in code_hits)


def test_fetch_quotes_routes_boards_via_registry():
    feed = AkShareFeed()
    feed._board_by_code = {
        "bk0475": {"name": "银行", "kind": "industry", "price": 2812.5, "change": 15.3, "change_pct": 0.55},
    }
    feed._boards_at = 1e18
    # 只查板块时不触网(个股/指数符号列表为空直接跳过腾讯请求)
    quotes = feed.fetch_quotes(["bk0475"])
    assert len(quotes) == 1
    assert quotes[0].symbol == "bk0475"
    assert quotes[0].price == 2812.5
    assert quotes[0].change_pct == 0.55


def test_parse_sstock_boards():
    data = {
        "f127": "半导体",
        "f128": "广东",
        "f140": "国家大基金",
        "f141": "-",
        "f142": "",
        "f143": "融资融券",
    }
    assert AkShareFeed._parse_sstock_boards(data) == ["半导体", "国家大基金", "融资融券"]
    assert AkShareFeed._parse_sstock_boards({}) == []
