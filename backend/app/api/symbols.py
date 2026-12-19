from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from ..schema import SymbolInfo
from ..service import service

router = APIRouter(prefix="/api", tags=["symbols"])


@router.get("/symbols", response_model=list[SymbolInfo])
async def search_symbols(
    q: str = Query("", max_length=24),
    market: str = Query("cn"),
):
    try:
        return await run_in_threadpool(service.search_symbols, market, q)
    except KeyError:
        raise HTTPException(404, f"未知市场: {market}")
    except Exception as e:
        raise HTTPException(502, f"标的列表获取失败: {e}")
