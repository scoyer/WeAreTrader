from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..config_store import config_store

router = APIRouter(prefix="/api", tags=["config"])


class ConfigPayload(BaseModel):
    """键沿用前端 `wat.*`; value 为 null 表示删除该键。"""

    items: dict[str, str | None] = Field(default_factory=dict)


@router.get("/config")
async def get_config():
    """返回全部本地记录: {key: value}, value 为前端原样 JSON 字符串。"""
    items = await run_in_threadpool(config_store.all)
    return {"items": items, "count": len(items)}


@router.put("/config")
async def put_config(payload: ConfigPayload):
    try:
        changed = await run_in_threadpool(config_store.put, payload.items)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"updated": changed}
