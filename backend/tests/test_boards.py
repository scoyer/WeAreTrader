import threading
import time

import pytest

from app.boards import BoardCache, BoardService, FreeBoardProvider

BOARD = {'id': 'bk0475', 'name': '银行Ⅱ', 'kind': 'industry', 'source': 'em'}


def test_snapshot_survives_restart_and_failure(tmp_path):
    path = tmp_path / 'boards.db'
    cache = BoardCache(path)
    cache.save('stock:000001', [BOARD])
    before = cache.read('stock:000001')[1]
    cache.fail('stock:000001')
    cache.conn.close()
    restored = BoardCache(path)
    payload, updated, retry, error = restored.read('stock:000001')
    assert payload == [BOARD] and updated == before
    assert retry > time.time() and error
    assert restored.board('BK0475') == BOARD
    restored.conn.close()


def test_background_refresh_is_nonblocking_and_coalesced(tmp_path):
    entered, release = threading.Event(), threading.Event()
    class Provider:
        calls = 0
        def stock_boards(self, symbol):
            self.calls += 1
            entered.set()
            release.wait(3)
            return [BOARD]
    provider = Provider()
    service = BoardService(BoardCache(tmp_path / 'boards.db'), provider)
    try:
        assert service.stock('000001')['refreshing']
        assert entered.wait(1)
        for _ in range(20):
            assert service.stock('000001')['boards'] == []
        assert provider.calls == 1
        release.set()
        service.executor.shutdown(wait=True)
        result = service.stock('000001')
        assert result['boards'] == [BOARD] and not result['stale'] and not result['refreshing']
    finally:
        release.set()
        service.close()


def test_failed_refresh_keeps_old_snapshot_and_cools_down(tmp_path):
    class Provider:
        calls = 0
        def stock_boards(self, symbol):
            self.calls += 1
            raise ValueError('upstream unavailable')
    cache = BoardCache(tmp_path / 'boards.db')
    cache.save('stock:000001', [BOARD])
    with cache.conn:
        cache.conn.execute('UPDATE snapshots SET updated=1')
    service = BoardService(cache, Provider())
    try:
        assert service.stock('000001')['boards'] == [BOARD]
        service.executor.shutdown(wait=True)
        for _ in range(10):
            result = service.stock('000001')
            assert result['boards'] == [BOARD] and result['error'] and result['stale']
            assert not result['refreshing']
        assert service.provider.calls == 1
    finally:
        service.close()


def test_stock_relation_normalizes_codes_and_classifies():
    provider = FreeBoardProvider()
    provider.get = lambda *args: {'success': True, 'result': {'pages': 1, 'data': [
        {'NEW_BOARD_CODE': 'BK0475', 'BOARD_NAME': '银行Ⅱ', 'BOARD_TYPE': '行业'},
        {'BOARD_CODE': '830', 'BOARD_NAME': '区块链'},
    ]}}
    result = provider.stock_boards('000001')
    assert result[0] == BOARD
    assert result[1]['id'] == 'bk0830' and result[1]['kind'] == 'concept'


@pytest.mark.parametrize('data', [None, {'success': False}, {'success': True, 'result': {'data': []}}, {'success': True, 'result': {'data': [{'BOARD_NAME': 'unknown'}]}}])
def test_invalid_stock_relation_cannot_replace_cache(data):
    provider = FreeBoardProvider()
    provider.get = lambda *args: data or {}
    with pytest.raises(ValueError):
        provider.stock_boards('000001')


def test_constituent_pagination_rejects_partial_result():
    provider = FreeBoardProvider()
    pages = iter([{'data': {'total': 2, 'diff': [{'f12': '000001', 'f14': '平安银行', 'f3': 1}]}}, {'data': {'total': 2, 'diff': []}}])
    provider.get = lambda *args: next(pages)
    with pytest.raises(ValueError, match='不完整'):
        provider.detail(BOARD)


def test_constituent_snapshot_tracks_missing_quotes():
    provider = FreeBoardProvider()
    responses = iter([{'data': {'total': 2, 'diff': [
        {'f12': '000001', 'f14': '平安银行', 'f3': 1, 'f2': 12},
        {'f12': '600000', 'f14': '浦发银行', 'f3': '-', 'f2': '-'},
    ]}}, {'data': {'f43': 4000, 'f170': 1.5}}])
    provider.get = lambda *args: next(responses)
    result = provider.detail(BOARD)
    assert result['total'] == 2 and result['rising'] == 1 and result['unavailable'] == 1
    assert result['quote']['price'] == 4000
    assert result['members'][1]['price'] is None


def test_http_failure_opens_provider_circuit(monkeypatch):
    provider = FreeBoardProvider()
    calls = []
    def fail(*args, **kwargs):
        calls.append(1)
        raise OSError('offline')
    monkeypatch.setattr('app.boards.requests.get', fail)
    with pytest.raises(OSError):
        provider.get('https://example.invalid', {}, 'push2')
    with pytest.raises(RuntimeError, match='冷却'):
        provider.get('https://example.invalid', {}, 'push2')
    assert len(calls) == 1


def test_quote_failure_keeps_previous_quote(tmp_path):
    cache = BoardCache(tmp_path / 'boards.db')
    cache.save('board:bk0475', {'board': BOARD, 'quote': {'price': 4000}, 'quote_updated_at': 'earlier', 'members': []})
    cache.save('board:bk0475', {'board': BOARD, 'quote': None, 'quote_stale': True, 'members': [{'symbol': '000001'}]})
    payload = cache.read('board:bk0475')[0]
    assert payload['quote']['price'] == 4000 and payload['quote_updated_at'] == 'earlier'
    assert payload['quote_stale'] and len(payload['members']) == 1
    cache.conn.close()


def test_board_kline_parser_uses_code_without_catalogue(monkeypatch):
    import datetime
    from types import SimpleNamespace
    from app.datafeed.akshare_feed import AkShareFeed
    provider = FreeBoardProvider()
    calls = []
    def get(url, params, family):
        calls.append(params)
        return {'data': {'klines': ['2026-11-27,4000,4010,4020,3990,100,200,1,0.25,10,0.5']}}
    provider.get = get
    monkeypatch.setattr('app.boards.board_service', SimpleNamespace(provider=provider))
    bars, source = AkShareFeed()._fetch_board(None, 'bk0475', '1d', datetime.datetime(2026, 1, 1), None, None, None)
    assert source == 'em' and bars[0].close == 4010 and bars[0].volume == 100
    assert calls[0]['secid'] == '90.BK0475'


def test_board_failure_does_not_block_individual_stock(tmp_path):
    from app.cache import KlineCache
    from app.service import MarketService
    service = MarketService(cache=KlineCache(tmp_path / 'klines.db'))
    service._enter_cooldown(('cn', 'bk0475', '1d'))
    assert service._in_cooldown(('cn', 'bk0475', '1d'))
    assert not service._in_cooldown(('cn', '000001', '1d'))
    assert not service._in_cooldown()
    service._last_fetch_at[('cn', 'bk0475', '1d')] = time.monotonic() - 60
    assert service._throttled(('cn', 'bk0475', '1d'))
    service.cache.close()
