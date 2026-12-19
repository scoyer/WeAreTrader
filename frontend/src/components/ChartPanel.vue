<template>
  <div class="chart-wrap">
    <div ref="el" class="chart" tabindex="-1" @contextmenu.prevent></div>

    <button v-if="props.bars.length && !replaySelecting" class="chart-follow" :class="{ following: followLatest }" :aria-pressed="followLatest" aria-label="切换图表自动跟随" :title="followLatest ? '自动跟随中，拖动或缩放可退出跟随' : '点击跟随最新 K 线，保留缩放比例'" @click="toggleFollowLatest"><AppIcon :name="followLatest ? 'step' : 'reset'" />{{ followLatest ? (replayActive ? '跟随回放' : '跟随最新') : '手动浏览 · 点击跟随' }}</button>
    <div v-if="replaySelecting" class="replay-picker" @pointermove="moveReplayPicker" @pointerleave="replayMarker = null" @click.stop="pickReplayBar"><div v-if="replayMarker" class="replay-marker" :style="{ left: replayMarker.x + 'px' }"><span>{{ replayMarker.label }}</span></div><div class="replay-pick-hint">选择回放起点 · 点击一根 K 线</div></div>
    <div v-if="toolMenu !== null" class="tool-dismiss" @click="toolMenu = null"></div>
    <nav class="draw-bar" aria-label="绘图工具">
      <div v-for="(group, gi) in TOOL_GROUPS" :key="gi" class="tool-group">
        <button :title="group[0].title.split('\n')[0] + (group.length > 1 ? ' · 展开工具' : '')" :aria-label="group[0].title.split('\n')[0]" :aria-expanded="toolMenu === gi" :class="{ active: group.some(t => t.name && activeTool === t.name) }" @click="group.length > 1 ? toolMenu = (toolMenu === gi ? null : gi) : chooseTool(group[0])">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" v-html="ICONS[(group.find(t => t.name === activeTool) || group[0]).icon]"></svg><span v-if="group.length > 1" class="tool-caret">›</span>
        </button>
        <div v-if="toolMenu === gi" class="tool-flyout"><button v-for="tool in group" :key="tool.key" :class="{ chosen: activeTool === tool.name || tool.key === 'magnet' && magnet }" @click="chooseTool(tool)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" v-html="ICONS[tool.icon]"></svg><span>{{ tool.title.split('\n')[0] }}</span></button></div>
      </div>
      <span class="group-sep"></span>
      <button title="磁铁吸附" aria-label="磁铁吸附" :class="{ active: magnet }" @click="onAction('magnet')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" v-html="ICONS.magnet"></svg></button>
      <button :title="drawingsLocked ? '解锁所有画线' : '锁定所有画线'" aria-label="锁定所有画线" :aria-pressed="drawingsLocked" :class="{ active: drawingsLocked }" @click="toggleDrawingLock"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V6a4 4 0 0 1 8 0v4"/></svg></button>
      <button :title="drawingsHidden ? '显示所有画线' : '隐藏所有画线'" aria-label="隐藏所有画线" :aria-pressed="drawingsHidden" :class="{ active: drawingsHidden }" @click="toggleDrawingVisibility"><AppIcon :name="drawingsHidden ? 'eyeOff' : 'eye'" /></button>
    </nav>

    <button v-if="drawingsHidden && !activeTool" class="hidden-drawings-hint" @click="toggleDrawingVisibility">画线已隐藏 · 点击恢复显示</button>
    <div v-if="drawingError" class="drawing-error" role="alert">{{ drawingError }}</div>
    <div v-if="activeTool" class="draw-hint">
      <span v-if="drawingsHidden">新画线完成后将隐藏 · </span>绘制中：在图上点击落点，完成后自动退出 · Esc 取消 · 右键删除单线 · Delete 删除选中线
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import type { ChartPreferences } from './chartPreferences'
import { dispose, init, LineType, OverlayMode, DomPosition, ActionType } from 'klinecharts'
import type { Chart, DeepPartial, Styles } from 'klinecharts'

import '../chart/shapeOverlays'
import '../chart/chipsIndicator'
import { findDefinition, paletteColor, plotCount, type IndicatorAppearances } from './indicatorSettings'
import type { Bar, ChipsData, SubIndicator } from '../types'

const props = defineProps<{
  chartSettings: ChartPreferences
  replaySelectionVersion: number
  replayActive: boolean
  replaySelecting: boolean
  bars: Bar[]
  hasMore: boolean
  ma: boolean
  boll: boolean
  vol: boolean
  subIndicators: SubIndicator[]
  /** 指标参数(如 MA:[5,10,30,60]), 变更时热更新 calcParams */
  indParams: Record<string, number[]>
  indAppearance: IndicatorAppearances
  /** 筹码分布开关与数据(后端按日线计算, 与图表周期无关) */
  chipsOn: boolean
  chips: ChipsData | null
  /** 画线持久化的维度: 标的+周期(点的时间戳必须存在于当前周期数据里) */
  overlayKey: string
}>()

const emit = defineEmits<{
  (e: 'load-more', endTs: number): void
  (e: 'replay-select', index: number): void
  (e: 'drawings-change', drawings: { id: string; name: string; text?: string }[]): void
}>()

// ---------- 图标(线稿风格, 对齐 TradingView) ----------
const ICONS: Record<string, string> = {
  cursor: '<path d="M12 3v18M3 12h18"/><circle cx="12" cy="12" r="0.5" fill="currentColor"/>',
  magnet:
    '<path d="M6 3v8a6 6 0 0 0 12 0V3"/><path d="M6 3h4v5H6zM14 3h4v5h-4z"/>',
  trend: '<circle cx="5" cy="19" r="1.8"/><circle cx="19" cy="5" r="1.8"/><path d="M6.3 17.7 17.7 6.3"/>',
  ray: '<circle cx="5" cy="19" r="1.8"/><path d="M6.3 17.7 21 3M15 3h6v6"/>',
  straight: '<path d="M3 21 21 3"/>',
  horizontal: '<path d="M3 12h18"/>',
  horizontalRay: '<circle cx="5" cy="12" r="1.8"/><path d="M7 12h14M17 8l4 4-4 4"/>',
  horizontalSegment: '<circle cx="4" cy="12" r="1.8"/><circle cx="20" cy="12" r="1.8"/><path d="M6 12h12"/>',
  vertical: '<path d="M12 3v18"/>',
  parallelChannel: '<path d="M3 17 17 3M7 21 21 7"/>',
  priceChannel: '<path d="M3 8h18M3 16h18"/>',
  fibonacci: '<path d="M3 5h13M3 10h16M3 15h13M3 20h8"/>',
  rect: '<rect x="4" y="6" width="16" height="12" rx="1"/>',
  circle: '<circle cx="12" cy="12" r="8"/>',
  arc: '<path d="M3 18a14 14 0 0 1 18-14"/>',
  priceLine: '<path d="M3 12h13"/><rect x="15" y="9" width="7" height="6" rx="1"/>',
  priceTag: '<rect x="3" y="8" width="13" height="8" rx="1"/><path d="M16 12h5"/>',
  annotation: '<path d="M12 21V9M8 13l4-4 4 4"/><path d="M15 4h6M18 4v0"/>',
  trash:
    '<path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2M6 7l1 13a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-13"/><path d="M10 11v6M14 11v6"/>',
}

// ---------- 工具分组(对照 TradingView 左侧工具栏) ----------
interface ToolDef {
  key: string
  name?: string // klinecharts overlay 名; action 类无
  icon: string
  title: string
  type?: 'action'
}

const TOOL_GROUPS: ToolDef[][] = [
  [
    { key: 'cursor', icon: 'cursor', type: 'action', title: '光标\n普通模式, 取消当前绘制 (Esc)' },
  ],
  [
    { key: 'd1', name: 'segment', icon: 'trend', title: '趋势线\n两点连线段, 标注趋势方向' },
    { key: 'd2', name: 'rayLine', icon: 'ray', title: '射线\n从起点延伸的射线' },
    { key: 'd3', name: 'straightLine', icon: 'straight', title: '无限趋势线\n向两端无限延伸的直线' },
    { key: 'd4', name: 'horizontalStraightLine', icon: 'horizontal', title: '水平线\n贯穿全图, 标注支撑/压力位' },
    { key: 'd5', name: 'horizontalRayLine', icon: 'horizontalRay', title: '水平射线\n从起点向右延伸' },
    { key: 'd6', name: 'horizontalSegment', icon: 'horizontalSegment', title: '水平线段\n有限区间的水平线' },
    { key: 'd7', name: 'verticalStraightLine', icon: 'vertical', title: '垂直线\n标注时间位置' },
  ],
  [
    { key: 'd8', name: 'parallelStraightLine', icon: 'parallelChannel', title: '平行通道\n两条平行线组成的通道' },
    { key: 'd9', name: 'priceChannelLine', icon: 'priceChannel', title: '价格通道\n水平价格区间通道' },
  ],
  [{ key: 'd10', name: 'fibonacciLine', icon: 'fibonacci', title: '斐波那契回调线\n自动画出 0.236/0.382/0.5/0.618/0.786' }],
  [
    { key: 'd11', name: 'rect', icon: 'rect', title: '矩形\n标注密集成交区' },
    { key: 'd12', name: 'circle', icon: 'circle', title: '圆/椭圆\n圆弧形态标注' },
    { key: 'd13', name: 'arc', icon: 'arc', title: '圆弧\n两点确定直径的半圆弧' },
  ],
  [
    { key: 'd14', name: 'priceLine', icon: 'priceLine', title: '价格线\n带价格标签的水平线' },
    { key: 'd15', name: 'simpleTag', icon: 'priceTag', title: '价格标签\n在指定价位显示自定义标签' },
    { key: 'd16', name: 'simpleAnnotation', icon: 'annotation', title: '箭头标注\n带文字的注释标记' },
  ],
  [{ key: 'clear', icon: 'trash', type: 'action', title: '清空\n删除当前标的全部画线' }],
]

// ---------- 画线状态与持久化 ----------
interface SavedDrawing {
  name: string
  points: { timestamp: number; value: number }[]
  text?: string // simpleAnnotation/simpleTag 的文字
}

const el = ref<HTMLDivElement>()
const toolMenu = ref<number | null>(null)
const drawingsLocked = ref(localStorage.getItem('wat.drawingsLocked') === '1')
const drawingsHidden = ref(localStorage.getItem('wat.drawingsHidden') === '1')
const drawingError = ref('')
const activeTool = ref<string | null>(null)
const magnet = ref(localStorage.getItem('wat.magnet') === '1')
let chart: Chart | null = null
/** 副图指标名 -> paneId, 用于关闭时定位 */
const subPanes = new Map<string, string>()
/** VOL 副图的 paneId */
let volPaneId: string | null = null

/** id -> 画线内容(自有注册表, 该版本无 getOverlays) */
const registry = new Map<string, SavedDrawing>()
let pendingId: string | null = null
let selectedId: string | null = null
let lastKey = ''
let drawSeq = 0
let suppressPersist = false

function chooseTool(tool: ToolDef) {
  toolMenu.value = null
  if (tool.type === 'action') onAction(tool.key)
  else if (tool.name) toggleTool(tool.name)
}
function toggleDrawingLock() {
  cancelDraw()
  drawingsLocked.value = !drawingsLocked.value
  chart?.overrideOverlay({ lock: drawingsLocked.value })
  localStorage.setItem('wat.drawingsLocked', drawingsLocked.value ? '1' : '0')
}
function toggleDrawingVisibility() {
  drawingsHidden.value = !drawingsHidden.value
  chart?.overrideOverlay({ visible: !drawingsHidden.value })
  selectedId = null
  localStorage.setItem('wat.drawingsHidden', drawingsHidden.value ? '1' : '0')
}
function publishDrawings() {
  emit('drawings-change', [...registry.entries()].filter(([id]) => id !== pendingId).map(([id, item]) => ({ id, name: TOOL_GROUPS.flat().find(t => t.name === item.name)?.title.split('\n')[0] || item.name, text: item.text })))
}
function exportImage() {
  if (!chart) return
  const link = document.createElement('a'); link.download = `WeAreTrader-${props.overlayKey.replace('|', '-')}.png`
  link.href = chart.getConvertPictureUrl(true, 'png', props.chartSettings.background); link.click()
}
const followLatest = ref(true)
let changingViewport = false
function changeViewport(action: () => void) {
  changingViewport = true
  try { action() } finally { changingViewport = false }
}
function onManualViewport() {
  if (changingViewport) return
  followLatest.value = false
  pendingViewport = undefined
}
function followCurrent() {
  followLatest.value = true
  pendingViewport = undefined
  changeViewport(() => chart?.scrollToRealTime(0))
}
function toggleFollowLatest() {
  if (followLatest.value) followLatest.value = false
  else followCurrent()
}
function resetView() { changeViewport(() => chart?.setBarSpace(8)); followCurrent() }
function showBars(count: number) {
  if (!chart || !el.value || !props.bars.length) return
  changeViewport(() => chart?.setBarSpace(Math.max(1, Math.min(40, (el.value!.clientWidth - 70) / Math.min(count, props.bars.length)))))
  followCurrent()
}
defineExpose({ removeDrawing, exportImage, resetView, showBars, whenSettled })

function storageKey(key: string) {
  return `wat.drawings.${key}`
}

function loadDrawings(key: string): SavedDrawing[] {
  try {
    const raw = localStorage.getItem(storageKey(key))
    if (raw) return JSON.parse(raw) as SavedDrawing[]
  } catch {
    /* 忽略损坏的本地数据 */
  }
  return []
}

function persist() {
  if (suppressPersist) return
  if (props.replayActive) { publishDrawings(); return }
  localStorage.setItem(storageKey(props.overlayKey), JSON.stringify([...registry.entries()].filter(([id, drawing]) => id !== pendingId && drawing.points.length > 0).map(([, drawing]) => drawing)))
  publishDrawings()
}

function genId() {
  return `d${++drawSeq}-${Date.now().toString(36)}`
}

type OverlayEventLike = { overlay?: { points?: { timestamp?: number; value?: number }[] } }

function wire(id: string, d: SavedDrawing, drawing = false) {
  return {
    id,
    name: d.name,
    points: d.points.map((p) => ({ timestamp: p.timestamp, value: p.value })),
    extendData: d.text,
    lock: drawing ? false : drawingsLocked.value,
    visible: drawing || !drawingsHidden.value,
    // 磁铁模式: 绘制时端点吸附 K 线高低点
    mode: magnet.value ? OverlayMode.WeakMagnet : OverlayMode.Normal,
    onDrawEnd: (ev: OverlayEventLike) => {
      const pts = ev.overlay?.points ?? []
      const entry = registry.get(id)
      if (entry) {
        entry.points = pts
          .filter((p) => p.timestamp != null && p.value != null)
          .map((p) => ({ timestamp: p.timestamp!, value: p.value! }))
        // 文本类工具画完询问文字(对齐 TV 的文字输入体验)
        if (d.name === 'simpleAnnotation' || d.name === 'simpleTag') {
          const text = window.prompt('输入标注文字', entry.text || '关键位') ?? ''
          entry.text = text || '标注'
          chart?.overrideOverlay?.({ id, extendData: entry.text } as never)
        }
      }
      chart?.overrideOverlay({ id, visible: !drawingsHidden.value, lock: drawingsLocked.value })
      pendingId = null
      activeTool.value = null
      persist()
      return false
    },
    onRightClick: () => {
      if (drawingsLocked.value) return true
      removeDrawing(id)
      return true
    },
    onRemoved: () => {
      if (suppressPersist) return false
      registry.delete(id)
      if (selectedId === id) selectedId = null
      if (pendingId === id) { pendingId = null; activeTool.value = null }
      persist()
      return false
    },
    onSelected: () => {
      selectedId = id
      return false
    },
    onDeselected: () => {
      if (selectedId === id) selectedId = null
      return false
    },
    // 选中后拖动端点/整体, 结束时回写坐标
    onPressedMoveEnd: (ev: OverlayEventLike) => {
      const pts = ev.overlay?.points ?? []
      const entry = registry.get(id)
      if (entry) {
        entry.points = pts
          .filter((p) => p.timestamp != null && p.value != null)
          .map((p) => ({ timestamp: p.timestamp!, value: p.value! }))
      }
      persist()
      return false
    },
  }
}

function addDrawing(d: SavedDrawing) {
  const id = genId()
  registry.set(id, { name: d.name, points: d.points, text: d.text })
  if (!chart?.createOverlay(wire(id, d))) registry.delete(id)
}

function removeDrawing(id: string) {
  registry.delete(id)
  chart?.removeOverlay({ id })
  if (pendingId === id) {
    pendingId = null
    activeTool.value = null
  }
  if (selectedId === id) selectedId = null
  persist()
}

function reloadDrawings() {
  if (!chart) return
  suppressPersist = true
  try {
    chart.removeOverlay()
    registry.clear()
    pendingId = null
    selectedId = null
    activeTool.value = null
    if (!props.replayActive) for (const d of loadDrawings(props.overlayKey)) addDrawing(d)
  } finally {
    suppressPersist = false
    publishDrawings()
  }
}

function toggleTool(name: string) {
  if (activeTool.value === name) {
    cancelDraw()
    return
  }
  if (activeTool.value) cancelDraw()
  if (!chart) return
  drawingError.value = ''
  activeTool.value = name
  const id = genId()
  registry.set(id, { name, points: [] })
  pendingId = id
  // 不带有效 points 的 createOverlay 即进入交互绘制
  if (!chart.createOverlay(wire(id, { name, points: [] }, true))) {
    registry.delete(id); pendingId = null; activeTool.value = null
    drawingError.value = '当前画线工具不可用，请重新选择。'
  }
}

function cancelDraw() {
  if (pendingId) removeDrawing(pendingId)
  activeTool.value = null
}

function clearAll() {
  registry.clear()
  chart?.removeOverlay()
  pendingId = null
  selectedId = null
  activeTool.value = null
  persist()
}

function onAction(key: string) {
  if (key === 'cursor') {
    cancelDraw()
  } else if (key === 'magnet') {
    magnet.value = !magnet.value
    localStorage.setItem('wat.magnet', magnet.value ? '1' : '0')
    chart?.overrideOverlay({ mode: magnet.value ? OverlayMode.WeakMagnet : OverlayMode.Normal })
  } else if (key === 'clear') {
    clearAll()
  }
}

function onKeydown(e: KeyboardEvent) {
  const t = e.target as HTMLElement | null
  if (t?.closest('input, textarea, select, [role=dialog]')) return
  if (e.key === 'Escape') {
    toolMenu.value = null
    cancelDraw()
    return
  }
  if (e.key !== 'Delete' && e.key !== 'Backspace') return
  if (drawingsLocked.value || drawingsHidden.value) return
  if (selectedId) {
    e.preventDefault()
    removeDrawing(selectedId)
  }
}

// ---------- 图表 ----------

// A股习惯: 红涨绿跌
const DARK_STYLES: DeepPartial<Styles> = {
  grid: {
    horizontal: { color: '#1b2129' },
    vertical: { color: '#1b2129' },
  },
  candle: {
    tooltip: { text: { family: 'Arial, sans-serif', size: 11 } },
    bar: {
      upColor: '#f6465d',
      downColor: '#2ebd85',
      noChangeColor: '#4a5560',
      upBorderColor: '#f6465d',
      downBorderColor: '#2ebd85',
      noChangeBorderColor: '#4a5560',
      upWickColor: '#f6465d',
      downWickColor: '#2ebd85',
      noChangeWickColor: '#4a5560',
    },
  },
  indicator: {
    tooltip: { text: { family: 'Arial, sans-serif', size: 11 } },
    ohlc: { upColor: '#f6465d', downColor: '#2ebd85', noChangeColor: '#4a5560' },
  },
  xAxis: {
    tickText: { color: '#787b86', family: 'Arial, sans-serif', size: 11 },
    tickLine: { color: '#30363d' },
  },
  yAxis: {
    tickText: { color: '#787b86', family: 'Arial, sans-serif', size: 11 },
    tickLine: { color: '#30363d' },
  },
  separator: { color: '#21262d' },
}

let resizeObserver: ResizeObserver | undefined

function calcOf(name: string): number[] | undefined {
  const p = props.indParams?.[name]
  return Array.isArray(p) && p.length ? p : undefined
}

/** 当前指标需要配色的线图数量(可变周期指标随参数条数变化) */
function plotCountOf(name: string) {
  const def = findDefinition(name)
  if (!def) return props.indAppearance?.[name]?.colors.length ?? 1
  return plotCount(def, props.indParams?.[name] ?? [])
}

function paneIdOf(name: string): string | null {
  if (name === 'MA' || name === 'BOLL' || name === 'CHIPSDIST') return 'candle_pane'
  if (name === 'VOL') return volPaneId
  return subPanes.get(name) ?? null
}

interface ViewportAnchor { timestamp: number; x: number; barSpace: number }
let pendingViewport: ViewportAnchor | undefined
let pendingDataUpdates = 0
const renderWaiters = new Set<() => void>()
async function whenSettled() {
  await nextTick()
  if (pendingDataUpdates > 0) await new Promise<void>(resolve => {
    const finish = () => { clearTimeout(timeout); renderWaiters.delete(finish); resolve() }
    const timeout = window.setTimeout(finish, 2000)
    renderWaiters.add(finish)
  })
  await new Promise<void>(resolve => requestAnimationFrame(() => resolve()))
}
let appliedContext = ''
function captureViewport(): ViewportAnchor | undefined {
  if (!chart) return
  const data = chart.getDataList(), range = chart.getVisibleRange()
  if (!data.length) return
  const index = Math.max(0, Math.min(data.length - 1, Math.round((range.from + range.to) / 2)))
  const pixel = chart.convertToPixel({ dataIndex: index }, { paneId: 'candle_pane' }) as { x?: number }
  return pixel.x == null ? undefined : { timestamp: data[index].timestamp, x: pixel.x, barSpace: chart.getBarSpace() }
}
function restoreViewport(anchor?: ViewportAnchor) {
  if (!chart || !anchor) return
  const data = chart.getDataList()
  let index = data.findIndex(bar => bar.timestamp >= anchor.timestamp)
  if (index < 0) index = data.length - 1
  if (index < 0) return
  changeViewport(() => {
    if (chart!.getBarSpace() !== anchor.barSpace) chart!.setBarSpace(anchor.barSpace)
    const pixel = chart!.convertToPixel({ dataIndex: index }, { paneId: 'candle_pane' }) as { x?: number }
    if (pixel.x != null && Math.abs(anchor.x - pixel.x) > 0.25) chart!.scrollByDistance(anchor.x - pixel.x, 0)
  })
}
function onChartDataReady() {
  pendingDataUpdates = Math.max(0, pendingDataUpdates - 1)
  if (pendingViewport) {
    const anchor = pendingViewport
    pendingViewport = undefined
    if (!followLatest.value) restoreViewport(anchor)
  }
  if (!pendingDataUpdates) for (const finish of [...renderWaiters]) finish()
}
function updateChartBar(bar: Bar) {
  if (!chart) return
  const appended = bar.timestamp > (chart.getDataList().at(-1)?.timestamp ?? 0)
  const anchor = appended && !followLatest.value ? captureViewport() : undefined
  pendingDataUpdates += 1
  chart.updateData({ ...bar, turnover: bar.turnover ?? undefined })
  if (anchor) restoreViewport(anchor)
  else if (appended && followLatest.value) changeViewport(() => chart?.scrollToRealTime(0))
}
function sameBar(a: Bar, b: Bar) {
  return a === b || (a.timestamp === b.timestamp && a.open === b.open && a.high === b.high && a.low === b.low && a.close === b.close && a.volume === b.volume && a.turnover === b.turnover)
}
let appliedBars: Bar[] = []
function applyData() {
  if (!chart) return
  const next = props.bars
  const context = `${props.overlayKey}|${props.replayActive}|${props.replaySelectionVersion}`
  const reset = context !== appliedContext
  if (reset) { followLatest.value = true; pendingViewport = undefined }
  const prefixUnchanged = !reset && appliedBars.length > 0 && next.length >= appliedBars.length &&
    appliedBars.slice(0, -1).every((bar, index) => sameBar(bar, next[index])) &&
    next[appliedBars.length - 1]?.timestamp === appliedBars.at(-1)?.timestamp
  if (prefixUnchanged) {
    const lastIndex = appliedBars.length - 1
    // Live refreshes and replay frames update the tail without clearing the viewport.
    for (let index = lastIndex; index < next.length; index++) {
      const target = next[index]
      if (index === lastIndex && sameBar(target, appliedBars[lastIndex])) continue
      updateChartBar(target)
    }
  } else {
    const anchor = !reset && !followLatest.value ? captureViewport() : undefined
    pendingDataUpdates += 1
    chart.applyNewData(next.map(bar => ({ ...bar, turnover: bar.turnover ?? undefined })), props.hasMore)
    if (anchor) { pendingViewport = anchor; restoreViewport(anchor) }
  }
  appliedBars = next
  appliedContext = context
  if (props.replayActive && !props.replaySelecting) {
    for (const [id, drawing] of registry) {
      if (drawing.points.some(point => point.timestamp > (next.at(-1)?.timestamp ?? 0))) removeDrawing(id)
    }
  }
}
const replayMarker = ref<{ index: number; x: number; label: string } | null>(null)
function moveReplayPicker(event: PointerEvent | MouseEvent) {
  if (!chart || !el.value) return
  const bounds = el.value.getBoundingClientRect(), x = event.clientX - bounds.left
  const width = chart.getSize('candle_pane', DomPosition.Main)?.width ?? bounds.width - 60
  if (x < 0 || x > width) { replayMarker.value = null; return }
  const result = chart.convertFromPixel([{ x, y: event.clientY - bounds.top }], { paneId: 'candle_pane' })
  const point = Array.isArray(result) ? result[0] : result
  const index = Math.round(point.dataIndex ?? -1)
  const bar = props.bars[index]
  if (!bar) { replayMarker.value = null; return }
  const pixel = chart.convertToPixel({ dataIndex: index, value: bar.close }, { paneId: 'candle_pane' }) as { x?: number }
  replayMarker.value = { index, x: pixel.x ?? x, label: new Date(bar.timestamp).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) }
}
function pickReplayBar(event: MouseEvent) {
  moveReplayPicker(event)
  if (replayMarker.value) { emit('replay-select', replayMarker.value.index); el.value?.focus({ preventScroll: true }) }
}
watch(() => props.replayActive, () => {
  suppressPersist = true
  try { cancelDraw() } finally { suppressPersist = false }
  replayMarker.value = null
  reloadDrawings()
})
watch(() => props.replaySelecting, selecting => { replayMarker.value = null; if (selecting) cancelDraw() })

onMounted(() => {
  if (!el.value) return
  chart = init(el.value, { styles: DARK_STYLES, locale: 'zh-CN', timezone: 'Asia/Shanghai' })
  if (!chart) return
  chart.subscribeAction(ActionType.OnScroll, onManualViewport)
  chart.subscribeAction(ActionType.OnZoom, onManualViewport)
  chart.subscribeAction(ActionType.OnDataReady, onChartDataReady)
  chart.setPriceVolumePrecision(2, 0)
  applyChartSettings()
  if (props.ma) chart.createIndicator({ name: 'MA', calcParams: calcOf('MA') }, true, { id: 'candle_pane' })
  if (props.vol) volPaneId = chart.createIndicator({ name: 'VOL', calcParams: calcOf('VOL') })
  if (props.boll) chart.createIndicator({ name: 'BOLL', calcParams: calcOf('BOLL') }, true, { id: 'candle_pane' })
  if (props.chipsOn) chart.createIndicator({ name: 'CHIPSDIST', extendData: props.chips ?? undefined }, true, { id: 'candle_pane' })
  for (const name of props.subIndicators) {
    const id = chart.createIndicator({ name, calcParams: calcOf(name) })
    if (id) subPanes.set(name, id)
  }
  applyIndicatorAppearance()
  // 滚到最左侧时回调参数是当前最早一根 bar 的时间戳
  chart.loadMore((oldestTs) => {
    if (oldestTs != null && props.hasMore && props.bars.length) {
      emit('load-more', oldestTs - 1)
    }
  })
  applyData()
  lastKey = props.overlayKey
  reloadDrawings()

  resizeObserver = new ResizeObserver(() => chart?.resize())
  resizeObserver.observe(el.value)
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  for (const finish of [...renderWaiters]) finish()
  chart?.unsubscribeAction(ActionType.OnScroll, onManualViewport)
  chart?.unsubscribeAction(ActionType.OnZoom, onManualViewport)
  chart?.unsubscribeAction(ActionType.OnDataReady, onChartDataReady)
  window.removeEventListener('keydown', onKeydown)
  resizeObserver?.disconnect()
  persist()
  if (el.value) dispose(el.value)
  chart = null
})

watch(() => [props.bars, props.hasMore, props.replaySelectionVersion, props.overlayKey, props.replayActive], applyData)

watch(
  () => props.overlayKey,
  (k) => {
    if (k !== lastKey) {
      lastKey = k
      reloadDrawings()
    }
  },
)

watch(
  () => props.ma,
  (on) => {
    if (!chart) return
    if (on) chart.createIndicator({ name: 'MA', calcParams: calcOf('MA') }, true, { id: 'candle_pane' })
    else chart.removeIndicator('candle_pane', 'MA')
  },
)

watch(
  () => props.boll,
  (on) => {
    if (!chart) return
    if (on) chart.createIndicator({ name: 'BOLL', calcParams: calcOf('BOLL') }, true, { id: 'candle_pane' })
    else chart.removeIndicator('candle_pane', 'BOLL')
  },
)

watch(
  () => props.vol,
  (on) => {
    if (!chart) return
    if (on) {
      volPaneId = chart.createIndicator({ name: 'VOL', calcParams: calcOf('VOL') })
    } else if (volPaneId) {
      chart.removeIndicator(volPaneId, 'VOL')
      volPaneId = null
    }
  },
)

watch(
  () => props.chipsOn,
  (on) => {
    if (!chart) return
    if (on) {
      chart.createIndicator(
        { name: 'CHIPSDIST', extendData: props.chips ?? undefined },
        true,
        { id: 'candle_pane' },
      )
    } else {
      chart.removeIndicator('candle_pane', 'CHIPSDIST')
    }
  },
)

watch(
  () => props.chips,
  (data) => {
    if (!chart || !props.chipsOn || !data) return
    chart.overrideIndicator({ name: 'CHIPSDIST', extendData: data }, 'candle_pane')
  },
)

watch(
  () => props.subIndicators,
  (list) => {
    if (!chart) return
    for (const [name, paneId] of [...subPanes]) {
      if (!list.includes(name as SubIndicator)) {
        chart.removeIndicator(paneId, name)
        subPanes.delete(name)
      }
    }
    for (const name of list) {
      if (!subPanes.has(name)) {
        const paneId = chart.createIndicator({ name, calcParams: calcOf(name) })
        if (paneId) subPanes.set(name, paneId)
      }
    }
  },
  { deep: true },
)

function applyChartSettings() {
  if (!chart) return
  const settings = props.chartSettings
  const up = settings.redUp ? '#f23645' : '#089981', down = settings.redUp ? '#089981' : '#f23645'
  chart.setStyles({
    grid: { horizontal: { show: settings.grid, color: '#1f2430' }, vertical: { show: settings.grid, color: '#1f2430' } },
    crosshair: { show: settings.crosshair },
    candle: { type: settings.candleType as never, bar: { upColor: up, upBorderColor: up, upWickColor: up, downColor: down, downBorderColor: down, downWickColor: down }, priceMark: { last: { show: settings.lastPrice, upColor: up, downColor: down } } },
    indicator: { ohlc: { upColor: up, downColor: down }, bars: [{ upColor: up, downColor: down, noChangeColor: '#787b86', style: 'fill' as never, borderSize: 1, borderStyle: LineType.Solid, borderDashedValue: [2, 2] }] },
  })
  if (el.value) el.value.style.background = settings.background
}
watch(() => props.chartSettings, applyChartSettings, { deep: true })

function applyIndicatorAppearance() {
  if (!chart) return
  for (const [name, appearance] of Object.entries(props.indAppearance)) {
    const paneId = paneIdOf(name)
    if (!paneId || name === 'CHIPSDIST') continue
    // 线图数量随可变周期条数变化: 按当前条数取色, 不足时用色板自动补足
    const count = Math.max(1, plotCountOf(name))
    const colors = Array.from({ length: count }, (_, i) => appearance.colors?.[i] ?? paletteColor(i))
    chart.overrideIndicator({ name, styles: {
      lines: colors.map(color => ({ color, size: appearance.width, style: LineType.Solid, dashedValue: [2, 2], smooth: false })),
    } }, paneId)
  }
}
watch(() => [props.indAppearance, props.ma, props.boll, props.vol, props.subIndicators], applyIndicatorAppearance, { deep: true, flush: 'post' })

// 指标参数热更新: 只刷对应 pane 的 calcParams, 不重建图表
watch(
  () => props.indParams,
  (params) => {
    if (!chart) return
    for (const [name, calcParams] of Object.entries(params)) {
      if (!Array.isArray(calcParams) || !calcParams.length) continue
      const paneId = paneIdOf(name)
      if (paneId) chart.overrideIndicator({ name, calcParams }, paneId)
    }
    // 周期条数变化会重建线图, 同步重刷颜色
    applyIndicatorAppearance()
  },
  { deep: true },
)
</script>

<style scoped>
.chart-wrap {
  position: relative;
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.chart {
  outline: none;
  margin-left: 52px;
  flex: 1;
  min-height: 0;
}

/* TradingView 风格: 左侧全高窄条工具栏, 图标按钮 + 分组分隔 */
.draw-bar {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  z-index: 7;
  width: 52px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  background: #131722;
  border-right: 1px solid var(--border);
  padding: 6px 0;
  overflow: visible;
}

.draw-bar::-webkit-scrollbar {
  width: 0;
}

.group-sep {
  height: 1px;
  width: 24px;
  background: var(--border);
  margin: 4px 0;
  flex: none;
}

.draw-bar button {
  pointer-events: auto;
  flex: none;
  border: none;
  background: none;
  width: 34px;
  height: 34px;
  padding: 6px;
  border-radius: 4px;
  color: #78808a;
  cursor: pointer;
}

.draw-bar button svg {
  width: 100%;
  height: 100%;
  display: block;
}

.draw-bar button:hover {
  background: #262c36;
  color: #c9d1d9;
}

.draw-bar button.active {
  background: #2962ff22;
  color: #82a7ff;
}

.draw-hint {
  position: absolute;
  bottom: 26px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 5;
  background: #000c;
  color: var(--accent);
  border-radius: 4px;
  padding: 4px 14px;
  font-size: 12px;
  pointer-events: none;
}
.tool-group { position: relative; }.tool-caret { position: absolute; right: -3px; bottom: 8px; font-size: 12px; color: #787b86; }.tool-dismiss { position: absolute; inset: 0; z-index: 6; }.tool-flyout { position: absolute; left: 43px; top: 0; width: 205px; background: #1e222d; padding: 6px; border: 1px solid #363a45; border-radius: 6px; box-shadow: 0 8px 32px #0008; }.draw-bar .tool-flyout button { display: flex; gap: 12px; align-items: center; width: 100%; padding: 8px 10px; color: #d1d4dc; text-align: left; height: 38px; }.draw-bar .tool-flyout svg { width: 20px; height: 20px; }.tool-flyout .chosen { background: #2962ff22; }
.hidden-drawings-hint, .drawing-error { position: absolute; left: 68px; top: 60px; z-index: 5; padding: 7px 12px; border: 1px solid #434651; border-radius: 4px; background: #1e222dee; color: #b2b5be; font-size: 12px; }.drawing-error { color: #f77c80; }
.replay-picker { position: absolute; top: 0; bottom: 0; left: 52px; right: 0; z-index: 6; cursor: crosshair; overflow: hidden; }.replay-marker { position: absolute; top: 0; bottom: 0; width: 1px; background: #2962ff; pointer-events: none; box-shadow: 0 0 0 1px #2962ff33; }.replay-marker span { position: absolute; bottom: 2px; transform: translateX(-50%); color: white; padding: 5px 8px; background: #2962ff; border-radius: 3px; white-space: nowrap; font-size: 11px; }.replay-pick-hint { position: absolute; top: 35px; left: 50%; transform: translateX(-50%); background: #1e222dee; border: 1px solid #2962ff88; color: #82a7ff; padding: 10px 16px; border-radius: 5px; pointer-events: none; white-space: nowrap; }
.chart-follow { position: absolute; right: 70px; top: 8px; z-index: 5; display: flex; align-items: center; gap: 5px; background: #1e222ddd; color: #9598a1; border: 1px solid #434651; border-radius: 4px; padding: 5px 8px; font-size: 11px; }.chart-follow svg { width: 13px; height: 13px; }.chart-follow.following { color: #82a7ff; border-color: #2962ff44; }
</style>
