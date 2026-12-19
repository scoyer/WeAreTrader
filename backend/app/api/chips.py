from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from ..schema import ChipsResponse
from ..service import service

router = APIRouter(prefix="/api", tags=["chips"])


@router.get("/chips", response_model=ChipsResponse)
async def get_chips(
    symbol: str = Query(..., min_length=1, max_length=16),
    days: int = Query(250, ge=60, le=1500, description="参与计算的日线根数"),
    bins: int = Query(120, ge=20, le=400, description="价格档位数量"),
    market: str = Query("cn"),
):
    try:
        result = await run_in_threadpool(service.get_chips, market, symbol, days, bins)
    except KeyError:
        raise HTTPException(404, f"未知市场: {market}")
    except Exception as e:
        raise HTTPException(502, f"筹码分布计算失败: {e}")
    if result is None:
        raise HTTPException(404, f"数据不足, 无法计算 {symbol} 的筹码分布")
    return result
