export interface ChartPreferences {
  grid: boolean; crosshair: boolean; lastPrice: boolean; redUp: boolean; candleType: 'candle_solid' | 'candle_stroke' | 'ohlc' | 'area'; background: string
}
export const chartDefaults: ChartPreferences = { grid: true, crosshair: true, lastPrice: true, redUp: true, candleType: 'candle_solid', background: '#131722' }
export function loadChartPreferences(): ChartPreferences {
  try {
    const saved = JSON.parse(localStorage.getItem('wat.chartSettings') || '{}')
    return { ...chartDefaults, ...Object.fromEntries(Object.entries(saved).filter(([key, value]) => key in chartDefaults && (typeof chartDefaults[key as keyof ChartPreferences] === 'boolean' ? typeof value === 'boolean' : key === 'background' ? /^#[0-9a-f]{6}$/i.test(String(value)) : ['candle_solid', 'candle_stroke', 'ohlc', 'area'].includes(String(value))))) }
  } catch { return { ...chartDefaults } }
}
