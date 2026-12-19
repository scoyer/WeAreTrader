from fastapi import APIRouter, HTTPException, Query
from ..boards import board_service

router = APIRouter(prefix="/api", tags=["stock-boards"])


@router.get('/stock-boards')
def get_stock_boards(symbol: str = Query(..., pattern=r'^\d{6}$'), market: str = 'cn'):
    if market != 'cn':
        raise HTTPException(404, '未知市场')
    return board_service.stock(symbol)


@router.get('/boards/{code}')
def get_board(code: str):
    import re
    if not re.fullmatch(r'bk\d{4,8}', code, re.I):
        raise HTTPException(422, '无效板块代码')
    result = board_service.detail(code.lower())
    if result is None:
        raise HTTPException(404, '本地尚未收录该板块，请先从个股所属板块进入')
    return result
