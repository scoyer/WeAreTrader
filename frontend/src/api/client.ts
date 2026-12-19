import axios from 'axios'

import type { ChipsData, KlineResp, Period, Quote, SymbolInfo, StockBoards, BoardDetail } from '../types'

const http = axios.create({ baseURL: '/api', timeout: 30000 })

export async function fetchKlines(params: {
  symbol: string
  period: Period
  limit: number
  end_ts?: number
}): Promise<KlineResp> {
  const { data } = await http.get<KlineResp>('/klines', { params })
  return data
}

export async function searchSymbols(q: string): Promise<SymbolInfo[]> {
  const { data } = await http.get<SymbolInfo[]>('/symbols', { params: { q } })
  return data
}

export async function fetchQuotes(symbols: string[]): Promise<Quote[]> {
  const { data } = await http.get<{ quotes: Quote[] }>('/quotes', {
    params: { symbols: symbols.join(',') },
  })
  return data.quotes ?? []
}

export async function fetchChips(symbol: string): Promise<ChipsData | null> {
  try {
    return await http.get<ChipsData>('/chips', { params: { symbol, days: 250, bins: 120 } }).then((r) => r.data)
  } catch {
    return null
  }
}

export async function fetchStockBoards(symbol: string): Promise<StockBoards> {
  const { data } = await http.get<StockBoards>('/stock-boards', { params: { symbol } })
  return data
}

export async function fetchBoardDetail(code: string): Promise<BoardDetail> {
  return http.get<BoardDetail>(`/boards/${encodeURIComponent(code)}`).then(response => response.data)
}
