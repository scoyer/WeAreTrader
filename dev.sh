#!/usr/bin/env bash
# 一键启动 WeAreTrader 开发环境: 后端 API(8000) + 前端(5173)
set -e
cd "$(dirname "$0")"

if [ ! -d backend/.venv ]; then
  echo ">>> 首次运行: 创建虚拟环境并安装依赖"
  uv venv backend/.venv --python 3.11
  uv pip install -r backend/requirements.txt --python backend/.venv/bin/python
fi

if [ ! -d frontend/node_modules ]; then
  echo ">>> 首次运行: 安装前端依赖"
  npm install --prefix frontend
fi

trap 'kill 0' EXIT
echo ">>> 本地记录目录: ${WAT_DATA_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/wearetrader}"
if [ "${WAT_ZZSHARE:-}" = "1" ]; then
  echo ">>> zzshare 备胎: 已启用(个股日线/分钟 + 北交所)"
fi
(cd backend && ./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload) &
(cd frontend && npm run dev) &
wait
