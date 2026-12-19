import logging
from contextlib import asynccontextmanager
from . import settings
from .boards import board_service

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import chips, config, klines, quotes, stock_boards, symbols

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

@asynccontextmanager
async def lifespan(app):
    yield
    board_service.close()

app = FastAPI(title="WeAreTrader API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(klines.router)
app.include_router(symbols.router)
app.include_router(quotes.router)
app.include_router(chips.router)
app.include_router(stock_boards.router)
app.include_router(config.router)


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "wearetrader", "data_dir": str(settings.DATA_DIR)}
