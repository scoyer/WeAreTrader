export type Period = '1m' | '5m' | '15m' | '30m' | '60m' | '1d' | '1w' | '1M'

export interface Bar {
  timestamp: number
  open: number
  high: number
  low: number
  close: number
  volume: number
  turnover?: number | null
}

export interface KlineResp {
  symbol: string
  period: Period
  has_more: boolean
  stale: boolean
  source: string
  bars: Bar[]
}

export interface Quote {
  symbol: string
  name: string
  price: number
  change: number
  change_pct: number
}

/** 数据源标识 -> 展示名 */
export const SOURCE_LABELS: Record<string, string> = {
  em: '东财',
  tx: '腾讯',
  sina: '新浪',
  cache: '本地缓存',
  zz: 'zzshare',
}

/** 筹码分布(后端 /api/chips 返回) */
export interface ChipsData {
  symbol: string
  prices: number[]
  weights: number[]
  avg_cost: number
  profit_ratio: number
  range70: number[]
  range90: number[]
  current_price: number
  bars_used: number
  stale?: boolean
}

export interface SymbolInfo {
  symbol: string
  name: string
  market: string
}

export const PERIODS: { value: Period; label: string }[] = [
  { value: '1m', label: '1分' },
  { value: '5m', label: '5分' },
  { value: '15m', label: '15分' },
  { value: '30m', label: '30分' },
  { value: '60m', label: '60分' },
  { value: '1d', label: '日线' },
  { value: '1w', label: '周线' },
  { value: '1M', label: '月线' },
]

/** 可开关的副图指标; 主图 MA 与副图 VOL 常开 */
export const SUB_INDICATORS = ['MACD', 'KDJ', 'RSI'] as const
export type SubIndicator = (typeof SUB_INDICATORS)[number]

export interface BoardInfo { id: string; name: string; kind: 'industry' | 'concept'; source: string }
export interface BoardSnapshot { updated_at: string | null; stale: boolean; refreshing: boolean; error: string | null; source: string; delayed: boolean }
export interface StockBoards extends BoardSnapshot { symbol: string; boards: BoardInfo[] }
export interface BoardMember extends SymbolInfo { price: number | null; change: number | null; change_pct: number | null; amount: number | null; turnover: number | null }
export interface BoardDetail extends BoardSnapshot {
  board: BoardInfo; members: BoardMember[]; total: number | null; rising: number; falling: number; flat: number; unavailable: number
  quote_stale?: boolean
  quote_updated_at?: string | null
  quote?: { price: number | null; change: number | null; change_pct: number | null; amount: number | null } | null
}
