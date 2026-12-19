from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from ..schema import KlineResponse, Period
from ..service import service

router = APIRouter(prefix="/api", tags=["klines"])


@router.get("/klines", response_model=KlineResponse)
async def get_klines(
    symbol: str = Query(..., min_length=1, max_length=16, description="代码, 如 000001"),
    period: Period = Query(Period.D1),
    limit: int = Query(500, ge=50, le=2000),
    end_ts: int | None = Query(None, description="毫秒时间戳; 传入则返回该时刻之前的历史分页"),
    market: str = Query("cn"),
):
    try:
        bars, has_more, stale = await run_in_threadpool(
            service.get_klines, market, symbol, period, limit, end_ts
        )
    except KeyError:
        raise HTTPException(404, f"未知市场: {market}")
    except Exception as e:  # akshare 等远端异常
        raise HTTPException(502, f"行情获取失败: {e}")
    return KlineResponse(
        symbol=symbol,
        period=period,
        has_more=has_more,
        stale=stale,
        source=service.last_source,
        bars=bars,
    )
