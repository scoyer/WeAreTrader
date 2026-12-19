from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from ..schema import QuotesResponse
from ..service import service

router = APIRouter(prefix="/api", tags=["quotes"])


@router.get("/quotes", response_model=QuotesResponse)
async def get_quotes(
    symbols: str = Query(..., min_length=1, max_length=2000, description="逗号分隔的代码列表"),
    market: str = Query("cn"),
):
    symbol_list = [s.strip() for s in symbols.split(",") if s.strip()][:60]
    if not symbol_list:
        raise HTTPException(400, "symbols 不能为空")
    try:
        quotes = await run_in_threadpool(service.get_quotes, market, symbol_list)
    except KeyError:
        raise HTTPException(404, f"未知市场: {market}")
    except Exception as e:
        return QuotesResponse(quotes=[], stale=True)
    return QuotesResponse(quotes=quotes)
