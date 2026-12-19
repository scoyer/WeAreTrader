import type { Bar } from '../types'

export type ReplayGranularity = 'bar' | '1m' | '5m' | '15m'
export function intradaySession(day: Bar, source: Bar[], minutes: number): Bar[] {
  const dayStart = Math.floor((day.timestamp + 8 * 3600000) / 86400000) * 86400000 - 8 * 3600000
  const end = dayStart + 86400000
  const bars = source.filter(bar => bar.timestamp >= dayStart && bar.timestamp < end).sort((a, b) => a.timestamp - b.timestamp)
  // Require a full regular A-share session. Missing/suspended sessions are never invented.
  const morning = dayStart + (9 * 60 + 30) * 60000
  const expected = [...Array.from({ length: 120 / minutes }, (_, i) => morning + (i + 1) * minutes * 60000), ...Array.from({ length: 120 / minutes }, (_, i) => dayStart + 13 * 3600000 + (i + 1) * minutes * 60000)]
  if (bars.length !== expected.length || bars.some((bar, i) => bar.timestamp !== expected[i])) throw new Error('该日期缺少完整历史分钟数据，请选择近期日期、其他粒度或逐根模式。')
  const last = bars[bars.length - 1]
  const tolerance = Math.max(0.011, Math.abs(day.close) * 0.001)
  if (Math.abs(last.close - day.close) > tolerance || Math.abs(bars[0].open - day.open) > tolerance) throw new Error('分钟数据与日线价格口径不一致，无法可靠回放，请切换逐根模式。')
  return bars
}
export function aggregateIntraday(timestamp: number, bars: Bar[]): Bar {
  return { timestamp, open: bars[0].open, high: Math.max(...bars.map(bar => bar.high)), low: Math.min(...bars.map(bar => bar.low)), close: bars[bars.length - 1].close, volume: bars.reduce((sum, bar) => sum + bar.volume, 0) }
}
