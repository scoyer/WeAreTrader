import { PERIODS } from '../types'

/** 固定参数: 数量不可变, 但上下限/步长由定义驱动 */
export interface ParamSpec {
  label: string
  default: number
  min: number
  max: number
  step?: number
  integer?: boolean
}

/** 可变参数组: 周期列表可增删 */
export interface VariableSpec {
  /** 至少保留几条 */
  min: number
  /** 最多几条 */
  max: number
  /** 默认周期列表(新建/恢复默认时用) */
  defaults: number[]
  minValue: number
  maxValue: number
  addLabel: string
  label: (index: number) => string
  plot: (index: number) => string
}

export interface IndicatorDefinition {
  id: string
  name: string
  pane: '主图' | '副图'
  /** 固定参数, 位于参数数组前部 */
  params: ParamSpec[]
  /** 可增删的周期参数, 位于固定参数之后 */
  variable?: VariableSpec
  /** 固定参数的线图名称; 可变参数的线图由 variable.plot 生成 */
  plots: string[]
}

const integer = (label: string, value: number, min = 1, max = 1000): ParamSpec => ({ label, default: value, min, max, integer: true })
const maVariable: VariableSpec = {
  min: 1, max: 8, defaults: [5, 10, 30, 60], minValue: 1, maxValue: 1000,
  addLabel: '新增均线周期', label: i => `周期 ${i + 1}`, plot: i => `MA ${i + 1}`,
}
const rsiVariable: VariableSpec = {
  min: 1, max: 6, defaults: [6, 12, 24], minValue: 1, maxValue: 1000,
  addLabel: '新增 RSI 周期', label: i => `周期 ${i + 1}`, plot: i => `RSI ${i + 1}`,
}
const volVariable: VariableSpec = {
  min: 1, max: 6, defaults: [5, 10], minValue: 1, maxValue: 1000,
  addLabel: '新增均量线', label: i => `均量周期 ${i + 1}`, plot: i => `均量线 ${i + 1}`,
}

export const indicatorDefinitions: IndicatorDefinition[] = [
  { id: 'MA', name: '移动平均线', pane: '主图', params: [], plots: [], variable: maVariable },
  { id: 'BOLL', name: '布林带', pane: '主图', params: [integer('长度', 20), { label: '标准差倍数', default: 2, min: 0.1, max: 100, step: 0.1, integer: false }], plots: ['中轨', '上轨', '下轨'] },
  { id: 'CHIPSDIST', name: '筹码分布', pane: '主图', params: [], plots: [] },
  { id: 'VOL', name: '成交量', pane: '副图', params: [], plots: [], variable: volVariable },
  { id: 'MACD', name: '指数平滑异同移动平均线', pane: '副图', params: [integer('快线长度', 12), integer('慢线长度', 26), integer('信号平滑', 9)], plots: ['DIF', 'DEA'] },
  { id: 'KDJ', name: '随机指标', pane: '副图', params: [integer('长度', 9), integer('K 平滑', 3), integer('D 平滑', 3)], plots: ['K', 'D', 'J'] },
  { id: 'RSI', name: '相对强弱指标', pane: '副图', params: [], plots: [], variable: rsiVariable },
]

export function findDefinition(id: string): IndicatorDefinition | undefined {
  return indicatorDefinitions.find(item => item.id === id)
}

/** 固定参数条数 */
export function fixedParamCount(def: IndicatorDefinition) {
  return def.params.length
}

/** 可变参数条数(参数数组长度 - 固定参数长度) */
export function variableParamCount(def: IndicatorDefinition, values: number[]) {
  return def.variable ? Math.max(0, (values?.length ?? 0) - def.params.length) : 0
}

export function maxPlotCount(def: IndicatorDefinition) {
  return def.plots.length + (def.variable?.max ?? 0)
}

/** 线图(可配色)数量: 可变指标按当前周期条数, 固定指标按定义 */
export function plotCount(def: IndicatorDefinition, values: number[] = []) {
  return def.variable ? Math.max(0, variableParamCount(def, values)) : def.plots.length
}

export function plotNames(def: IndicatorDefinition, values: number[] = []): string[] {
  if (!def.variable) return [...def.plots]
  return Array.from({ length: variableParamCount(def, values) }, (_, i) => def.variable!.plot(i))
}

export interface ParamRow {
  label: string
  min: number
  max: number
  step: number
  integer: boolean
  /** 在参数数组中的下标 */
  index: number
  /** 是否可变周期(可增删) */
  variable: boolean
}

export function paramRows(def: IndicatorDefinition, values: number[] = []): ParamRow[] {
  const rows: ParamRow[] = def.params.map((spec, index) => ({
    label: spec.label,
    min: spec.min,
    max: spec.max,
    step: spec.step ?? 1,
    integer: spec.integer !== false,
    index,
    variable: false,
  }))
  if (def.variable) {
    const count = variableParamCount(def, values)
    for (let i = 0; i < count; i++) {
      rows.push({
        label: def.variable.label(i),
        min: def.variable.minValue,
        max: def.variable.maxValue,
        step: 1,
        integer: true,
        index: def.params.length + i,
        variable: true,
      })
    }
  }
  return rows
}

export function defaultParams(def: IndicatorDefinition): number[] {
  const fixed = def.params.map(spec => spec.default)
  return def.variable ? [...fixed, ...def.variable.defaults] : fixed
}

function isValidNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function clampPeriod(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, Math.round(value)))
}

/** 把任意输入整理成该指标合法的参数数组(长度可变、值在范围内) */
export function normalizeParams(def: IndicatorDefinition, raw?: number[] | null): number[] {
  const source = Array.isArray(raw) ? raw : []
  const fixed = def.params.map((spec, index) => {
    const value = source[index]
    if (!isValidNumber(value)) return spec.default
    const clamped = Math.min(spec.max, Math.max(spec.min, value))
    return spec.integer === false ? Math.round(clamped * 100) / 100 : Math.round(clamped)
  })
  if (!def.variable) return fixed
  const variable = source.slice(def.params.length)
  const count = Math.min(def.variable.max, Math.max(def.variable.min, variable.length || def.variable.defaults.length))
  return [...fixed, ...Array.from({ length: count }, (_, i) => {
    if (!isValidNumber(variable[i])) return def.variable!.defaults[i] ?? def.variable!.defaults.at(-1) ?? def.variable!.minValue
    return clampPeriod(variable[i], def.variable!.minValue, def.variable!.maxValue)
  })]
}

/** 新增一条周期时的建议值(末条周期的 2 倍) */
export function suggestPeriod(def: IndicatorDefinition, values: number[]) {
  const last = variableParamCount(def, values) ? values.at(-1)! : 10
  return clampPeriod((last || 10) * 2, def.variable?.minValue ?? 1, def.variable?.maxValue ?? 1000)
}

// ---------- 配色 ----------
const palette = ['#f5c842', '#8b7cf8', '#26a69a', '#ef5350', '#4fc3f7', '#ffb74d', '#ba68c8', '#66bb6a']

function hslToHex(hue: number, saturation: number, lightness: number) {
  const s = saturation / 100, l = lightness / 100
  const k = (n: number) => (n + hue / 30) % 12
  const a = s * Math.min(l, 1 - l)
  const f = (n: number) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)))
  const channel = (n: number) => Math.round(f(n) * 255).toString(16).padStart(2, '0')
  return `#${channel(0)}${channel(8)}${channel(4)}`
}

/** 第 index 条线的颜色: 内置色板用完后退化为按角度生成的色相 */
export function paletteColor(index: number) {
  if (index < palette.length) return palette[index]
  return hslToHex((index * 47) % 360, 62, 62)
}

export interface IndicatorAppearance { colors: string[]; width: number; periods: string[] }
export type IndicatorAppearances = Record<string, IndicatorAppearance>

/** 按指标定义生成默认外观(颜色数量覆盖最大线图数) */
export function defaultAppearance(def?: IndicatorDefinition): IndicatorAppearance {
  const size = def ? Math.max(1, maxPlotCount(def)) : palette.length
  return {
    colors: Array.from({ length: size }, (_, i) => paletteColor(i)),
    width: 1,
    periods: PERIODS.map(p => p.value),
  }
}

export function loadAppearances(): IndicatorAppearances {
  let saved: IndicatorAppearances = {}
  try { saved = JSON.parse(localStorage.getItem('wat.indAppearance') || '{}') } catch { /* defaults */ }
  return Object.fromEntries(indicatorDefinitions.map(def => {
    const value = saved?.[def.id]
    return [def.id, {
      colors: Array.from({ length: Math.max(1, maxPlotCount(def)) }, (_, i) => /^#[0-9a-f]{6}$/i.test(value?.colors?.[i] || '') ? value!.colors[i] : paletteColor(i)),
      width: [1, 2, 3, 4].includes(value?.width) ? value!.width : 1,
      periods: Array.isArray(value?.periods) ? value.periods.filter(p => PERIODS.some(item => item.value === p)) : PERIODS.map(p => p.value),
    }]
  }))
}
