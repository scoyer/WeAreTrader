"""Free, delayed board data: durable snapshots and one throttled background worker."""
from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests

from . import settings

log = logging.getLogger(__name__)
BOARD_RE = re.compile(r"bk\d{4,8}$", re.I)


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


class BoardCache:
    def __init__(self, path=None):
        path = path or settings.BOARDS_DB_PATH
        if path == settings.BOARDS_DB_PATH:
            settings.ensure_data_dir()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.conn:
            self.conn.execute('CREATE TABLE IF NOT EXISTS snapshots (key TEXT PRIMARY KEY, payload TEXT, updated REAL NOT NULL DEFAULT 0, retry REAL NOT NULL DEFAULT 0, error TEXT)')
            self.conn.execute('CREATE TABLE IF NOT EXISTS boards (id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL)')

    def read(self, key):
        with self.lock:
            row = self.conn.execute('SELECT payload, updated, retry, error FROM snapshots WHERE key=?', (key,)).fetchone()
        return (json.loads(row[0]) if row and row[0] else None, row[1], row[2], row[3]) if row else (None, 0, 0, None)

    def save(self, key, payload):
        # Only complete, successful snapshots reach this transaction.
        with self.lock, self.conn:
            if isinstance(payload, dict) and payload.get('quote') is None:
                previous = self.conn.execute('SELECT payload FROM snapshots WHERE key=?', (key,)).fetchone()
                if previous and previous[0]:
                    old = json.loads(previous[0])
                    payload = {**payload, 'quote': old.get('quote'), 'quote_updated_at': old.get('quote_updated_at')}
            self.conn.execute('INSERT INTO snapshots VALUES (?, ?, ?, 0, NULL) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload, updated=excluded.updated, retry=0, error=NULL', (key, json.dumps(payload, ensure_ascii=False, allow_nan=False), time.time()))
            boards = payload if isinstance(payload, list) else [payload['board']]
            for board in boards:
                self.conn.execute('INSERT INTO boards VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, kind=excluded.kind, source=excluded.source', (board['id'], board['name'], board['kind'], board['source']))

    def fail(self, key, delay=600):
        with self.lock, self.conn:
            self.conn.execute("INSERT INTO snapshots(key,retry,error) VALUES (?,?,'数据源暂不可用') ON CONFLICT(key) DO UPDATE SET retry=excluded.retry,error=excluded.error", (key, time.time() + delay))

    def board(self, code):
        with self.lock:
            row = self.conn.execute('SELECT id,name,kind,source FROM boards WHERE id=?', (code.lower(),)).fetchone()
        return dict(zip(('id', 'name', 'kind', 'source'), row)) if row else None

    def directory(self):
        with self.lock:
            rows = self.conn.execute('SELECT id,name,kind,source FROM boards').fetchall()
        return [dict(zip(('id', 'name', 'kind', 'source'), row)) for row in rows]

    def search(self, query):
        with self.lock:
            rows = self.conn.execute('SELECT id,name FROM boards ORDER BY name').fetchall()
        return [{'symbol': code, 'name': name, 'market': 'cn'} for code, name in rows if query.lower() in code or query in name][:30]


class FreeBoardProvider:
    """Use F10 for membership; push2 is only used for the board being viewed.

    No full-market crawler, automatic retry, or IP rotation. Limits are deliberate
    local policy, not an assertion about the upstream's safe request rate.
    """
    def __init__(self):
        self.lock = threading.Lock()
        self.last_request = 0.0
        self.cooldowns = {}

    def get(self, url, params, family):
        with self.lock:
            now = time.monotonic()
            if now < self.cooldowns.get(family, 0):
                raise RuntimeError('数据源冷却中')
            delay = 2 - (now - self.last_request)
            if delay > 0:
                time.sleep(delay)
            self.last_request = time.monotonic()
            try:
                response = requests.get(url, params=params, timeout=(3, 8))
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict) or data.get('success') is False or data.get('rc', 0) != 0:
                    raise ValueError('Invalid response')
                return data
            except Exception:
                self.cooldowns[family] = time.monotonic() + 600
                raise

    def stock_boards(self, symbol):
        suffix = 'SH' if symbol.startswith('6') else 'BJ' if symbol.startswith(('4', '8', '92')) else 'SZ'
        records = []
        for page in range(1, 6):
            data = self.get('https://datacenter-web.eastmoney.com/api/data/v1/get', {
                'reportName': 'RPT_F10_CORETHEME_BOARDTYPE', 'columns': 'ALL',
                'filter': f'(SECUCODE="{symbol}.{suffix}")', 'pageSize': 100, 'pageNumber': page,
            }, 'f10')
            result = data.get('result')
            if data.get('success') is not True or not isinstance(result, dict) or not isinstance(result.get('data'), list):
                raise ValueError('板块关联响应不完整')
            records.extend(result['data'])
            if page >= int(result.get('pages') or 1):
                break
        else:
            raise ValueError('板块关联分页超出限制')
        boards = {}
        for row in records:
            code = str(row.get('NEW_BOARD_CODE') or '').lower()
            if not BOARD_RE.fullmatch(code):
                raw = str(row.get('BOARD_CODE') or '')
                code = 'bk' + raw.zfill(4) if raw.isdigit() else ''
            name = row.get('BOARD_NAME')
            if not BOARD_RE.fullmatch(code) or not isinstance(name, str) or not name.strip():
                raise ValueError('板块关联字段不完整')
            boards[code] = {'id': code, 'name': name.strip(), 'kind': 'industry' if row.get('BOARD_TYPE') == '行业' else 'concept', 'source': 'em'}
        # Empty upstream data is ambiguous; don't erase a previously known relation.
        if not boards:
            raise ValueError('未返回可验证的板块关联')
        return sorted(boards.values(), key=lambda b: (b['kind'] != 'industry', b['name']))

    def detail(self, board):
        members = []
        expected = None
        deadline = time.monotonic() + 90
        for page in range(1, 201):
            if time.monotonic() >= deadline:
                raise TimeoutError('板块成分获取超时，保留旧快照')
            data = self.get('https://push2.eastmoney.com/api/qt/clist/get', {
                'fs': f'b:{board["id"].upper()}+f:!50', 'pn': page, 'pz': 100,
                'po': 1, 'np': 1, 'fltt': 2, 'invt': 2, 'fid': 'f3',
                'fields': 'f2,f3,f4,f5,f6,f8,f12,f14',
            }, 'push2').get('data')
            if not isinstance(data, dict) or not isinstance(data.get('diff'), list):
                raise ValueError('板块成分响应不完整')
            total = int(data.get('total', 0))
            if expected is None:
                expected = total
            if total != expected or not data['diff'] or not total:
                raise ValueError('板块成分快照不完整')
            for row in data['diff']:
                code = str(row.get('f12') or '')
                name = row.get('f14')
                if not re.fullmatch(r'\d{6}', code) or not isinstance(name, str):
                    raise ValueError('成分股字段不完整')
                members.append({'symbol': code, 'name': name, 'market': 'cn',
                                'price': number(row.get('f2')), 'change_pct': number(row.get('f3')),
                                'change': number(row.get('f4')), 'amount': number(row.get('f6')),
                                'turnover': number(row.get('f8'))})
            if len(members) >= expected:
                break
        if len(members) != expected or len({m['symbol'] for m in members}) != expected:
            raise ValueError('成分股分页缺失或重复')
        quote = None
        try:
            data = self.get('https://push2.eastmoney.com/api/qt/stock/get', {
                'secid': '90.' + board['id'].upper(), 'fltt': 2,
                'fields': 'f43,f169,f170,f47,f48',
            }, 'push2').get('data')
            if isinstance(data, dict):
                quote = {'price': number(data.get('f43')), 'change': number(data.get('f169')), 'change_pct': number(data.get('f170')), 'amount': number(data.get('f48'))}
        except Exception:
            log.warning('板块指数报价暂不可用 %s', board['id'])
        # Breadth is calculated from the same delayed snapshot as the table.
        changes = [m['change_pct'] for m in members if m['change_pct'] is not None]
        return {'board': board, 'members': members, 'quote': quote, 'quote_stale': quote is None, 'quote_updated_at': datetime.now(timezone.utc).isoformat() if quote else None, 'total': len(members),
                'rising': sum(n > 0 for n in changes), 'falling': sum(n < 0 for n in changes),
                'flat': sum(n == 0 for n in changes), 'unavailable': len(members) - len(changes)}

    def klines(self, code, period, start, end):
        klt = {'1d': '101', '1m': '1', '5m': '5', '15m': '15', '30m': '30', '60m': '60'}[period]
        data = self.get('https://push2his.eastmoney.com/api/qt/stock/kline/get', {
            'secid': '90.' + code.upper(), 'klt': klt, 'fqt': '0',
            'beg': start.strftime('%Y%m%d') if start else '19900101',
            'end': end.strftime('%Y%m%d') if end else '20500101', 'lmt': 10000,
            'fields1': 'f1,f2,f3,f4,f5,f6', 'fields2': 'f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61',
        }, 'push2').get('data')
        if not isinstance(data, dict) or not isinstance(data.get('klines'), list):
            raise ValueError('板块K线暂不可用')
        return [line.split(',') for line in data['klines']]


class BoardService:
    def __init__(self, cache=None, provider=None):
        self.cache = cache or BoardCache()
        self.provider = provider or FreeBoardProvider()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='board-sync')
        self.lock = threading.Lock()
        self.pending = set()

    def _refresh(self, key, fetch):
        try:
            self.cache.save(key, fetch())
        except Exception as exc:
            log.warning('板块更新失败 %s: %s', key, exc)
            family = 'f10' if key.startswith('stock:') else 'push2'
            if isinstance(self.provider, FreeBoardProvider):
                with self.provider.lock:
                    self.provider.cooldowns[family] = time.monotonic() + 600
            self.cache.fail(key)
        finally:
            with self.lock:
                self.pending.discard(key)

    def snapshot(self, key, ttl, fetch):
        payload, updated, retry, error = self.cache.read(key)
        due = time.time() - updated >= ttl
        with self.lock:
            if due and time.time() >= retry and key not in self.pending and len(self.pending) < 16:
                self.pending.add(key)
                self.executor.submit(self._refresh, key, fetch)
            refreshing = key in self.pending
        return {'updated_at': datetime.fromtimestamp(updated, timezone.utc).isoformat() if updated else None,
                'stale': due, 'refreshing': refreshing, 'error': error,
                'source': 'em', 'delayed': True}, payload

    def stock(self, symbol):
        metadata, payload = self.snapshot('stock:' + symbol, 86400, lambda: self.provider.stock_boards(symbol))
        return {'symbol': symbol, 'boards': payload or [], **metadata}

    def detail(self, code):
        board = self.cache.board(code)
        if board is None:
            return None
        metadata, payload = self.snapshot('board:' + code.lower(), 900, lambda: self.provider.detail(board))
        return {**(payload or {'board': board, 'members': [], 'total': None, 'rising': 0, 'falling': 0, 'flat': 0, 'unavailable': 0}), **metadata}

    def close(self):
        self.executor.shutdown(wait=True)
        with self.cache.lock:
            self.cache.conn.close()


board_service = BoardService()
