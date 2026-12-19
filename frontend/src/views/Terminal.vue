<template>
  <div class="terminal" :style="{ '--up': chartSettings.redUp ? '#f23645' : '#089981', '--down': chartSettings.redUp ? '#089981' : '#f23645' }">
    <!-- 顶栏: 品种切换 / 周期 / 指标面板 (参考 OpenTrading 图表工作台) -->
    <header class="topbar">
      <div class="brand" title="WeAreTrader"><AppIcon name="chart" /><span>WAT</span></div>

      <div class="menu-wrap">
        <button class="symbol-btn" title="点击切换标的" @click="toggleSearch">
          <span class="code">{{ current.symbol }}</span>
          <span class="name">{{ current.name }}</span>
          <AppIcon name="search" />
        </button>
        <template v-if="searchOpen">
          <div class="backdrop" @click="searchOpen = false"></div>
          <div class="pop search-pop">
            <input
              ref="searchInput"
              v-model="query"
              placeholder="搜索代码 / 名称, 如 000001 或 平安"
              @input="onQueryInput"
              @keydown.enter="pickFirst"
            />
            <ul v-if="results.length" class="results">
              <li v-for="s in results" :key="s.symbol" @click="selectSymbol(s)">
                <span class="s-code">{{ s.symbol }}</span>
                <span class="s-name">{{ s.name }}</span>
                <button class="add" title="加入自选" @click.stop="addToWatch(s)">+</button>
              </li>
            </ul>
            <p v-else-if="query.trim() && !searching" class="no-hit">无匹配结果</p>
          </div>
        </template>
      </div>

      <button class="icon-btn favorite-button" :class="{ favorited: isCurrentFavorite }" :title="isCurrentFavorite ? '移出自选' : '加入自选'" :aria-label="isCurrentFavorite ? '移出自选' : '加入自选'" :aria-pressed="isCurrentFavorite" @click="toggleCurrentFavorite"><AppIcon name="star" /></button>

      <span class="toolbar-divider"></span><PeriodSelector v-model="period" /><span class="toolbar-divider"></span>
      <select v-model="chartSettings.candleType" class="chart-type-select" aria-label="图表类型"><option value="candle_solid">蜡烛图</option><option value="candle_stroke">空心蜡烛</option><option value="ohlc">美国线</option><option value="area">面积图</option></select>

      <div class="menu-wrap">
        <button class="menu-btn" :class="{ open: indOpen }" @click="selectedIndicator = 'MA'; indOpen = !indOpen"><AppIcon name="indicator" />指标</button>

      </div>

      <button class="menu-btn replay-entry" :class="{ open: replayActive }" :disabled="loading || bars.length < 2" :aria-pressed="replayActive" @click="replayActive ? exitReplay() : startReplay()"><AppIcon name="replay" />回放</button>
      <div class="spacer" />

      <span class="layout-label">图表工作台<span class="saved-dot"></span></span>
      <button class="icon-btn" title="图表设置" aria-label="图表设置" @click="settingsOpen = true"><AppIcon name="settings" /></button>
      <button class="icon-btn" title="全屏" aria-label="全屏" @click="toggleFullscreen"><AppIcon name="fullscreen" /></button>
      <button class="icon-btn" title="保存图表为图片" aria-label="保存图表为图片" @click="chartPanel?.exportImage()"><AppIcon name="camera" /></button>
      <label class="auto" :title="replayActive ? '回放期间暂停图表实时刷新' : '每 15 秒检查最新 K 线'">
        <input type="checkbox" v-model="autoRefresh" :disabled="replayActive" />{{ replayActive ? '回放中' : '自动刷新' }}
      </label>
    </header>

    <IndicatorSettings v-if="indOpen" :initial-indicator="selectedIndicator" :params="indParams" :enabled="indicatorEnabled" :appearance="indAppearance"
      @close="indOpen = false" @save="saveIndicatorSettings" />

    <ChartSettings v-if="settingsOpen" :model-value="chartSettings" @close="settingsOpen = false" @save="saveChartSettings" />
    <div v-if="notice" class="toast" role="status">{{ notice }}</div>

    <!-- 个股所属板块: 点击跳转板块行情 -->
    <div v-if="boardTags.length" class="board-bar">
      <span class="label">板块</span>
      <button v-for="t in boardTags.slice(0, 6)" :key="t.id" class="tag" :title="`查看 ${t.name} 板块`" @click="jumpToBoard(t)">
        {{ t.name }}
      </button><button class="tag" @click="sideTab = 'boards'">全部 {{ boardTags.length }} 个板块</button>
    </div>

    <div class="body">
      <main class="main">
        <div class="chart-legend"><div class="legend-symbol"><span class="market-dot"></span><strong>{{ current.name }}</strong><span>·</span><span>{{ periodLabel }}</span><span>·</span><span>{{ current.symbol }}</span></div><div v-if="latestBar" class="ohlc-legend"><span>开 <b>{{ latestBar.open.toFixed(2) }}</b></span><span>高 <b>{{ latestBar.high.toFixed(2) }}</b></span><span>低 <b>{{ latestBar.low.toFixed(2) }}</b></span><span>收 <b :style="{ color: latestBar.close >= latestBar.open ? 'var(--up)' : 'var(--down)' }">{{ latestBar.close.toFixed(2) }}</b></span></div></div>
        <div class="indicator-chips"><button v-for="name in activeIndicators" :key="name" title="打开指标设置" @click="selectedIndicator = name; indOpen = true">{{ name === 'CHIPSDIST' ? '筹码分布' : name }}<span>{{ indParams[name]?.join(' ') }}</span><AppIcon name="settings" /></button></div>
        <ChartPanel
          ref="chartPanel"
          :chart-settings="chartSettings"
          @drawings-change="drawings = $event"
          :bars="visibleBars"
          :replay-selection-version="replaySelectionVersion"
          :replay-active="replayActive"
          :replay-selecting="replaySelecting"
          @replay-select="selectReplayBar"
          :has-more="hasMore && !replayActive"
          :ma="isIndicatorVisible('MA')"
          :boll="isIndicatorVisible('BOLL')"
          :vol="isIndicatorVisible('VOL')"
          :sub-indicators="visibleSubInds"
          :chips-on="isIndicatorVisible('CHIPSDIST') && !replayActive"
          :chips="chips"
          :ind-params="indParams"
          :ind-appearance="indAppearance"
          :overlay-key="current.symbol + '|' + period"
          @load-more="loadMore"
        />
        <div v-if="!bars.length && !loading" class="empty-hint">
          <template v-if="current.symbol.startsWith('bk')">{{ stale ? '板块 K 线数据源暂不可用，后台冷却后再检查' : '暂无已缓存的板块 K 线' }}<br />右侧仍可查看已缓存的板块概况和成分股</template>
          <template v-else-if="stale">数据源暂时不可用（可能被限流），服务端约 5 分钟后自动重试<br />已缓存的标的不受影响</template>
          <template v-else>暂无数据</template>
        </div>
        <div v-if="loading" class="loading">加载中…</div>
        <ReplayControls v-if="replayActive" :selecting="replaySelecting" :playing="replayPlaying" :speed="replaySpeed" :count="replayCount" :history="replayHistory" :at-end="replayAtEnd" :show-progress="replayShowProgress" @show-progress="replayShowProgress = $event" :granularity="replayGranularity" :can-intraday="period === '1d' && /^\d{6}$/.test(current.symbol)" :detail-loading="replayDetailLoading" :detail-error="replayDetailError" :detail-notice="replayDetailNotice" :partial="replay.partial.value" :detail-count="replay.detailCount.value" :detail-total="replay.detailBars.value.length" :current-bar="latestBar" :replay-timestamp="replay.replayTimestamp.value" @granularity="setReplayGranularity" @pause="replay.pause" @choose="chooseReplayBar" @select="selectReplayBar" @play="playReplay" @step="stepReplay" @speed="replaySpeed = $event" @exit="exitReplay" />
        <div class="chart-bottom"><div><button v-for="range in chartRanges" :key="range.label" :class="{ selected: selectedRange === range.label }" @click="selectedRange = range.label; chartPanel?.showBars(range.bars)">{{ range.label }}</button><button title="恢复默认视图" aria-label="恢复默认视图" @click="selectedRange = ''; chartPanel?.resetView()"><AppIcon name="reset" /></button></div><span>UTC+8</span><button @click="settingsOpen = true">坐标设置</button></div>
      </main>

      <aside v-if="sideTab" class="side">
        <template v-if="sideTab === 'watchlist'">
          <Watchlist :items="watchlist" :active="current.symbol" :quotes="quotes" @select="onSelectSymbol" @remove="removeFromWatch" @add="openSymbolSearch" />
          <div class="symbol-summary"><div class="summary-caption">{{ current.symbol }} · {{ current.market.toUpperCase() }}</div><h2>{{ current.name }}</h2><div class="summary-price" :class="{ positive: (currentQuote?.change_pct ?? 0) >= 0 }">{{ currentQuote?.price.toFixed(2) ?? latestBar?.close.toFixed(2) ?? '—' }}<span>CNY</span></div><p :style="{ color: (currentQuote?.change_pct ?? 0) >= 0 ? 'var(--up)' : 'var(--down)' }">{{ currentQuote ? `${currentQuote.change > 0 ? '+' : ''}${currentQuote.change.toFixed(2)} (${currentQuote.change_pct.toFixed(2)}%)` : '暂无实时报价' }}</p><button class="summary-link" @click="sideTab = 'details'">品种详情 <AppIcon name="chevron" /></button></div>
        </template>
        <template v-else-if="sideTab === 'details'"><div class="side-heading">品种详情<button class="icon-btn" aria-label="关闭侧栏" @click="sideTab = ''"><AppIcon name="close" /></button></div><div class="details-content"><div class="large-symbol">{{ current.name.slice(0, 1) }}</div><h2>{{ current.name }}</h2><p class="muted">{{ current.symbol }} · {{ current.market.toUpperCase() }}</p><div class="detail-price">{{ currentQuote?.price.toFixed(2) ?? latestBar?.close.toFixed(2) ?? '—' }} <small>CNY</small></div><div class="detail-section-title">最新 K 线 · {{ periodLabel }}</div><dl v-if="latestBar"><template v-for="item in quoteDetails" :key="item.label"><dt>{{ item.label }}</dt><dd>{{ item.value }}</dd></template></dl><p v-else class="muted">暂无行情数据</p><div class="detail-section-title">所属板块 <button @click="sideTab = 'boards'">查看全部</button></div><div class="detail-tags"><button v-for="tag in boardTags" :key="tag.id" @click="jumpToBoard(tag)">{{ tag.name }}</button><span v-if="!boardTags.length" class="muted">{{ stockBoardSnapshot?.refreshing ? '正在后台补全…' : '暂无已缓存板块' }}</span></div><button class="wide-button" @click="addToWatch(current)">{{ watchlist.some(item => item.symbol === current.symbol) ? '已在自选列表' : '加入自选列表' }}</button></div></template>
        <BoardPanel v-else-if="sideTab === 'boards'" :symbol="current.symbol" :name="current.name" :stock="stockBoardSnapshot" :back-stock="boardBackStock" @open-board="jumpToBoard" @select-stock="selectBoardStock" @refresh="loadBoards" />
        <template v-else><div class="side-heading">对象树<button class="icon-btn" aria-label="关闭侧栏" @click="sideTab = ''"><AppIcon name="close" /></button></div><div class="object-section">{{ current.name }} · {{ periodLabel }}</div><div class="object-section muted">指标 · {{ activeIndicators.length }}</div><button v-for="name in activeIndicators" :key="name" class="object-row" @click="selectedIndicator = name; indOpen = true"><AppIcon name="indicator" /><span>{{ name === 'CHIPSDIST' ? '筹码分布' : name }}</span><AppIcon name="settings" /></button><div class="object-section muted">画线 · {{ drawings.length }}</div><div v-for="drawing in drawings" :key="drawing.id" class="object-row"><AppIcon name="layers" /><span>{{ drawing.text || drawing.name }}</span><button class="icon-btn" title="删除画线" aria-label="删除画线" @click="chartPanel?.removeDrawing(drawing.id)"><AppIcon name="trash" /></button></div><p v-if="!drawings.length" class="object-empty">使用左侧工具在图表上绘制，<br />画线会自动保存在当前品种和周期。</p></template>
      </aside>
      <nav class="right-rail" aria-label="侧栏"><button v-for="item in sideTabs" :key="item.id" class="icon-btn" :class="{ active: sideTab === item.id }" :title="item.label" :aria-label="item.label" :aria-pressed="sideTab === item.id" @click="sideTab = sideTab === item.id ? '' : item.id"><AppIcon :name="item.icon" /></button><div class="rail-spacer"></div><button class="icon-btn" title="图表设置" aria-label="图表设置" @click="settingsOpen = true"><AppIcon name="settings" /></button></nav>
    </div>

    <!-- 底部状态栏: 数据源 / 标的 / 周期 / K线数 / 更新时间 -->
    <footer class="statusbar">
      <span class="dot" :class="statusColor" :title="`数据源: ${sourceLabel}`"></span>
      <span class="src">{{ sourceLabel }}</span>
      <span class="sep">·</span>
      <span class="mono">{{ current.symbol }}</span>
      <span>{{ current.name }}</span>
      <span class="sep">·</span>
      <span>{{ periodLabel }}</span>
      <span class="sep">·</span>
      <span>{{ visibleBars.length }} 根{{ replayActive ? ' · 历史回放' : '' }}</span>
      <span class="flex-spacer"></span>
      <span v-if="stale" class="warn">远端不可用，展示本地缓存</span>
      <span v-if="boardHint" class="warn">{{ boardHint }}</span>
      <span>最新K线 {{ lastBarTime }}</span>
      <span v-if="lastUpdated" class="muted">更新 {{ lastUpdated }}</span>
      <span class="clock" title="北京时间">{{ clock }}</span>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

import { fetchChips, fetchKlines, fetchQuotes, fetchStockBoards, searchSymbols } from '../api/client'
import IndicatorSettings from '../components/IndicatorSettings.vue'
import { indicatorDefinitions, loadAppearances, normalizeParams, type IndicatorAppearances } from '../components/indicatorSettings'
import AppIcon from '../components/AppIcon.vue'
import ChartSettings from '../components/ChartSettings.vue'
import { loadChartPreferences, type ChartPreferences } from '../components/chartPreferences'
import ReplayControls from '../components/ReplayControls.vue'
import { intradaySession, type ReplayGranularity } from '../chart/intradayReplay'
import { useBarReplay } from '../chart/useBarReplay'
import ChartPanel from '../components/ChartPanel.vue'
import PeriodSelector from '../components/PeriodSelector.vue'
import BoardPanel from '../components/BoardPanel.vue'
import Watchlist from '../components/Watchlist.vue'
import { PERIODS, SOURCE_LABELS, SUB_INDICATORS } from '../types'
import type { Bar, ChipsData, Period, Quote, SubIndicator, SymbolInfo, BoardInfo, StockBoards } from '../types'

const chartPanel = ref<InstanceType<typeof ChartPanel>>()
const chartSettings = ref(loadChartPreferences())
const settingsOpen = ref(false)
const sideTab = ref(localStorage.getItem('wat.sideTab') ?? 'watchlist')
const sideTabs = [{ id: 'watchlist', label: '自选列表', icon: 'list' }, { id: 'details', label: '品种详情', icon: 'info' }, { id: 'boards', label: '板块', icon: 'chart' }, { id: 'objects', label: '对象树', icon: 'layers' }]
const drawings = ref<{ id: string; name: string; text?: string }[]>([])
const notice = ref('')
const selectedRange = ref('')
const chartRanges = [{ label: '近 30 根', bars: 30 }, { label: '近 100 根', bars: 100 }, { label: '近 250 根', bars: 250 }, { label: '全部', bars: 100000 }]
let noticeTimer: number | undefined
function saveChartSettings(settings: ChartPreferences) { chartSettings.value = { ...settings }; settingsOpen.value = false }
watch(chartSettings, settings => localStorage.setItem('wat.chartSettings', JSON.stringify(settings)), { deep: true })
watch(sideTab, tab => localStorage.setItem('wat.sideTab', tab))
async function toggleFullscreen() {
  try { if (document.fullscreenElement) await document.exitFullscreen(); else await document.documentElement.requestFullscreen() }
  catch { notice.value = '当前浏览器不支持全屏显示'; clearTimeout(noticeTimer); noticeTimer = window.setTimeout(() => notice.value = '', 3000) }
}
function openSymbolSearch() { if (!searchOpen.value) toggleSearch() }

const WATCH_KEY = 'wat.watchlist'
const IND_PREFS_KEY = 'wat.inds'

const current = ref<SymbolInfo>({ symbol: '000001', name: '平安银行', market: 'cn' })
const period = ref<Period>('1d')
const bars = ref<Bar[]>([])
const hasMore = ref(false)
const stale = ref(false)
const source = ref('cache')
const loading = ref(false)
const lastUpdated = ref('')
const autoRefresh = ref((() => {
  const v = localStorage.getItem('wat.autorefresh')
  return v === null ? true : v === '1' // 默认开启, 盘中自动更新最新K线
})())

const replay = useBarReplay(bars)
const { active: replayActive, selecting: replaySelecting, playing: replayPlaying, history: replayHistory, count: replayCount, speed: replaySpeed, visibleBars, atEnd: replayAtEnd, start: startReplay, choose: chooseReplayBar, select: selectWholeBar, play: playReplay, step: stepWholeBar } = replay
const replayShowProgress = ref(localStorage.getItem('wat.replayShowProgress') !== '0')
watch(replayShowProgress, value => localStorage.setItem('wat.replayShowProgress', value ? '1' : '0'))
const replayGranularity = ref<ReplayGranularity>('1m')
const replaySelectionVersion = ref(0)
const replayDetailLoading = ref(false), replayDetailError = ref(''), replayDetailNotice = ref('')
const automaticReplaySource = ref(true)
let replayDetailRequest = 0
const minuteCache = new Map<string, Bar[]>()
function resetReplayDetail() { ++replayDetailRequest; replayDetailLoading.value = false; replayDetailError.value = ''; replayDetailNotice.value = ''; replay.clearDetail() }
function selectReplayBar(index: number) { ++replaySelectionVersion.value; resetReplayDetail(); selectWholeBar(index, replayGranularity.value === 'bar') }
function setReplayGranularity(value: ReplayGranularity) { automaticReplaySource.value = false; replayDetailNotice.value = ''; replay.pause(); resetReplayDetail(); replayGranularity.value = value }
async function advanceReplay(amount = 1) {
  if (replayDetailLoading.value || !replayActive.value || replaySelecting.value || replayAtEnd.value) return
  if (replayGranularity.value === 'bar') { stepWholeBar(amount); return }
  if (period.value !== '1d' || !/^\d{6}$/.test(current.value.symbol)) return
  if (replay.detailBars.value.length) { for (let i = 0; i < amount && replay.detailBars.value.length; i++) replay.stepDetail(); return }
  const target = replayHistory.value[replayCount.value], symbol = current.value.symbol
  let granularity = replayGranularity.value
  const request = ++replayDetailRequest, count = replayCount.value, wasPlaying = replayPlaying.value
  replayDetailLoading.value = true; replayDetailError.value = ''
  try {
    async function loadMinutes(source: Exclude<ReplayGranularity, 'bar'>) {
      const key = `${symbol}|${source}|${target.timestamp}`
      const cached = minuteCache.get(key)
      if (cached) return cached
      const start = Math.floor((target.timestamp + 8 * 3600000) / 86400000) * 86400000 - 8 * 3600000
      const last = replayHistory.value.at(-1)!.timestamp
      const lastDay = Math.floor((last + 8 * 3600000) / 86400000) * 86400000 - 8 * 3600000
      // Warm a small upcoming window in one request; only consumed fragments reach the chart.
      const upper = Math.min(start + 7 * 86400000 - 1, lastDay + 86400000 - 1, Date.now())
      const response = await fetchKlines({ symbol, period: source, limit: 2000, end_ts: upper })
      if (request !== replayDetailRequest) return undefined
      const minutes = intradaySession(target, response.bars, Number.parseInt(source))
      for (const day of replayHistory.value.filter(bar => bar.timestamp >= start && bar.timestamp <= upper)) {
        try {
          const rows = intradaySession(day, response.bars, Number.parseInt(source))
          if (minuteCache.size >= 8) minuteCache.delete(minuteCache.keys().next().value!)
          minuteCache.set(`${symbol}|${source}|${day.timestamp}`, rows)
        } catch { /* An incomplete future session is not cached as replay-ready. */ }
      }
      return minutes
    }
    let minutes: Bar[] | undefined
    try { minutes = await loadMinutes(granularity) }
    catch (cause) {
      if (request !== replayDetailRequest) return
      if (granularity !== '1m' || !automaticReplaySource.value) throw cause
      minutes = await loadMinutes('5m')
      if (request !== replayDetailRequest) return
      granularity = '5m'; replayGranularity.value = '5m'
      replayDetailNotice.value = '1 分钟数据不完整，本次回放自动使用真实 5 分钟源。'
    }
    if (!minutes) return
    if (request !== replayDetailRequest || count !== replayCount.value || !replayActive.value || replaySelecting.value) return
    replay.setDetail(minutes)
    if (!wasPlaying || replayPlaying.value) {
      const rate = Math.min(2400, replaySpeed.value * 240 / Number.parseInt(granularity))
      const batch = wasPlaying ? Math.max(1, Math.ceil(25 * rate / 1000)) : 1
      for (let i = 0; i < Math.min(amount, batch) && replay.detailBars.value.length; i++) replay.stepDetail()
    }
  } catch (error) {
    if (request !== replayDetailRequest) return
    replay.pause()
    replayDetailError.value = error instanceof Error && !('isAxiosError' in error) ? error.message : '历史分钟数据暂不可用，请选择近期日期、其他粒度或逐根模式。'
  } finally { if (request === replayDetailRequest) replayDetailLoading.value = false }
}
replay.setAdvance(advanceReplay)
replay.setCadence(() => replayGranularity.value === 'bar' ? 1 : 240 / Number.parseInt(replayGranularity.value))
replay.setSettled(async () => { await nextTick(); await chartPanel.value?.whenSettled() })
async function stepReplay() { replay.pause(); await replay.advanceOnce() }
watch([replayActive, replaySelecting, () => current.value.symbol, period], () => { resetReplayDetail(); if (!replayActive.value) minuteCache.clear() }, { flush: 'sync' })
watch(period, () => { if (period.value !== '1d') replayGranularity.value = 'bar' })
function exitReplay() { replay.stop(); if (autoRefresh.value) refreshLatest() }
function onReplayKey(event: KeyboardEvent) {
  if (!replayActive.value || event.ctrlKey || event.metaKey || event.altKey || (event.target as HTMLElement)?.closest('input, select, textarea, [role="dialog"], [contenteditable="true"]')) return
  if (event.code === 'Space' && !(event.target as HTMLElement)?.closest('button')) { event.preventDefault(); playReplay() }
  else if (event.key === 'ArrowRight') { event.preventDefault(); replay.pause(); stepReplay() }
}
const latestBar = computed(() => visibleBars.value.at(-1))
const currentQuote = computed(() => {
  if (!replayActive.value) return quotes.value[current.value.symbol]
  const bar = latestBar.value, previous = visibleBars.value.at(-2)
  if (!bar) return undefined
  const change = bar.close - (previous?.close ?? bar.open)
  return { symbol: current.value.symbol, name: current.value.name, price: bar.close, change, change_pct: change / (previous?.close || bar.open || 1) * 100 }
})
const quoteDetails = computed(() => {
  const bar = latestBar.value
  if (!bar) return []
  return [{ label: '开盘', value: bar.open.toFixed(2) }, { label: '最高', value: bar.high.toFixed(2) }, { label: '最低', value: bar.low.toFixed(2) }, { label: '收盘', value: bar.close.toFixed(2) }, { label: '成交量', value: bar.volume.toLocaleString('zh-CN') }, { label: 'K 线时间', value: new Date(bar.timestamp).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) }]
})

// ---------- 指标偏好 ----------
function loadIndPrefs(): { ma: boolean; boll: boolean; vol: boolean; chips: boolean; subs: SubIndicator[] } {
  try {
    const raw = localStorage.getItem(IND_PREFS_KEY)
    if (raw) {
      const p = JSON.parse(raw)
      return {
        ma: p.ma !== false,
        boll: p.boll === true,
        vol: p.vol !== false,
        chips: p.chips === true,
        subs: Array.isArray(p.subs) ? p.subs.filter((name: SubIndicator) => SUB_INDICATORS.includes(name)) : [],
      }
    }
  } catch {
    /* 忽略损坏的本地数据 */
  }
  return { ma: true, boll: false, vol: true, chips: false, subs: [] }
}

const indPrefs = loadIndPrefs()
const maOn = ref(indPrefs.ma)
const bollOn = ref(indPrefs.boll)
const volOn = ref(indPrefs.vol)
const chipsOn = ref(indPrefs.chips)
const subInds = ref<SubIndicator[]>(indPrefs.subs)
const chips = ref<ChipsData | null>(null)

// ---------- 指标参数设置 ----------
const IND_PARAMS_KEY = 'wat.indParams'

function loadIndParams(): Record<string, number[]> {
  let saved: Record<string, number[]> = {}
  try {
    const raw = localStorage.getItem(IND_PARAMS_KEY)
    if (raw) saved = JSON.parse(raw) ?? {}
  } catch {
    /* 忽略损坏的本地数据 */
  }
  // 每个指标按定义整理: 固定参数补齐、可变周期保留已保存条数并限制上下限
  return Object.fromEntries(indicatorDefinitions.map(def => [def.id, normalizeParams(def, saved?.[def.id])]))
}

const indParams = ref<Record<string, number[]>>(loadIndParams())

const indAppearance = ref<IndicatorAppearances>(loadAppearances())
const indicatorEnabled = computed(() => ({ MA: maOn.value, BOLL: bollOn.value, VOL: volOn.value, CHIPSDIST: chipsOn.value,
  ...Object.fromEntries(SUB_INDICATORS.map(name => [name, subInds.value.includes(name)])) }))
function isIndicatorVisible(name: string) {
  return indicatorEnabled.value[name as keyof typeof indicatorEnabled.value] && indAppearance.value[name].periods.includes(period.value)
}
const activeIndicators = computed(() => Object.keys(indicatorEnabled.value).filter(name => isIndicatorVisible(name) && !(replayActive.value && name === 'CHIPSDIST')))
const visibleSubInds = computed(() => subInds.value.filter(name => isIndicatorVisible(name)))
function saveIndicatorSettings(params: Record<string, number[]>, enabled: Record<string, boolean>, appearance: IndicatorAppearances) {
  const normalized = Object.fromEntries(indicatorDefinitions.map(def => [def.id, normalizeParams(def, params?.[def.id])]))
  indParams.value = normalized
  indAppearance.value = appearance
  maOn.value = enabled.MA; bollOn.value = enabled.BOLL; volOn.value = enabled.VOL; chipsOn.value = enabled.CHIPSDIST
  subInds.value = SUB_INDICATORS.filter(name => enabled[name])
  localStorage.setItem(IND_PARAMS_KEY, JSON.stringify(normalized))
  localStorage.setItem('wat.indAppearance', JSON.stringify(appearance))
  localStorage.setItem(IND_PREFS_KEY, JSON.stringify({ ma: maOn.value, boll: bollOn.value, vol: volOn.value, chips: chipsOn.value, subs: subInds.value }))
  indOpen.value = false
}

// ---------- 自选与行情 ----------
const watchlist = ref<SymbolInfo[]>(loadWatchlist())
const isCurrentFavorite = computed(() => watchlist.value.some(item => item.symbol === current.value.symbol && item.market === current.value.market))
function toggleCurrentFavorite() {
  if (isCurrentFavorite.value) removeFromWatch(current.value)
  else addToWatch(current.value)
}
const quotes = ref<Record<string, Quote>>({})

function loadWatchlist(): SymbolInfo[] {
  try {
    const raw = localStorage.getItem(WATCH_KEY)
    if (raw) return JSON.parse(raw) as SymbolInfo[]
  } catch {
    /* 忽略损坏的本地数据 */
  }
  return [
    { symbol: '000001', name: '平安银行', market: 'cn' },
    { symbol: '600519', name: '贵州茅台', market: 'cn' },
    { symbol: '300750', name: '宁德时代', market: 'cn' },
  ]
}

function persistWatchlist() {
  localStorage.setItem(WATCH_KEY, JSON.stringify(watchlist.value))
}

function addToWatch(s: SymbolInfo) {
  if (!watchlist.value.some((w) => w.symbol === s.symbol && w.market === s.market)) watchlist.value.push({ ...s })
  persistWatchlist()
}

function removeFromWatch(s: SymbolInfo) {
  watchlist.value = watchlist.value.filter((w) => w.symbol !== s.symbol || w.market !== s.market)
  persistWatchlist()
}

async function refreshQuotes() {
  const symbols = watchlist.value.map((w) => w.symbol)
  if (!symbols.length) return
  try {
    const list = await fetchQuotes(symbols)
    quotes.value = Object.fromEntries(list.map((q) => [q.symbol, q]))
  } catch {
    /* 报价失败静默, 下轮再试 */
  }
}

let quoteTimer: number | undefined

watch(watchlist, refreshQuotes, { deep: true })

// ---------- 品种搜索弹出 ----------
const searchOpen = ref(false)
const query = ref('')
const results = ref<SymbolInfo[]>([])
const searching = ref(false)
const searchInput = ref<HTMLInputElement>()
let queryTimer: number | undefined

function toggleSearch() {
  searchOpen.value = !searchOpen.value
  if (searchOpen.value) {
    query.value = ''
    results.value = []
    setTimeout(() => searchInput.value?.focus(), 50)
  }
}

function onQueryInput() {
  clearTimeout(queryTimer)
  const q = query.value.trim()
  if (!q) {
    results.value = []
    return
  }
  queryTimer = window.setTimeout(async () => {
    searching.value = true
    try {
      results.value = await searchSymbols(q)
    } catch {
      results.value = []
    } finally {
      searching.value = false
    }
  }, 300)
}

function pickFirst() {
  if (results.value.length) selectSymbol(results.value[0])
}

function selectSymbol(s: SymbolInfo) {
  current.value = { ...s }
  searchOpen.value = false
  query.value = ''
  results.value = []
}

function onSelectSymbol(s: SymbolInfo) {
  current.value = { ...s }
}

// ---------- 指标弹出 ----------
const indOpen = ref(false)
const selectedIndicator = ref('MA')

// ---------- K线加载 ----------
let chartRequest = 0
async function loadInitial() {
  const request = ++chartRequest, symbol = current.value.symbol, chartPeriod = period.value
  loading.value = true
  bars.value = []
  try {
    const resp = await fetchKlines({ symbol, period: chartPeriod, limit: 500 })
    if (request !== chartRequest) return
    bars.value = resp.bars
    hasMore.value = resp.has_more
    stale.value = resp.stale
    source.value = resp.source
    lastUpdated.value = stale.value ? '' : new Date().toLocaleTimeString()
  } catch (e) {
    if (request !== chartRequest) return
    bars.value = []
    console.error('加载K线失败', e)
  } finally {
    if (request === chartRequest) loading.value = false
  }
}

async function loadMore(endTs: number) {
  if (replayActive.value || loading.value || !bars.value.length) return
  const request = chartRequest
  loading.value = true
  try {
    const resp = await fetchKlines({
      symbol: current.value.symbol,
      period: period.value,
      limit: 300,
      end_ts: endTs,
    })
    if (request !== chartRequest || replayActive.value) return
    if (resp.bars.length) {
      const firstTs = resp.bars[0].timestamp
      bars.value = [...resp.bars, ...bars.value.filter((b) => b.timestamp >= firstTs)]
      hasMore.value = resp.has_more
      source.value = resp.source
    } else {
      hasMore.value = false
    }
  } finally {
    if (request === chartRequest) loading.value = false
  }
}

/** 轮询刷新: 按时间戳合并, 旧行不会被整段替换导致滚动位置跳动 */
function mergeBars(oldBars: Bar[], newBars: Bar[]): Bar[] {
  const m = new Map(oldBars.map((b) => [b.timestamp, b]))
  for (const b of newBars) m.set(b.timestamp, b)
  return [...m.values()].sort((a, b) => a.timestamp - b.timestamp)
}

async function refreshLatest() {
  if (loading.value || replayActive.value) return
  const request = chartRequest
  try {
    const resp = await fetchKlines({
      symbol: current.value.symbol,
      period: period.value,
      limit: Math.min(Math.max(bars.value.length, 100), 500),
    })
    if (request !== chartRequest || replayActive.value) return
    if (resp.bars.length) bars.value = mergeBars(bars.value, resp.bars)
    stale.value = resp.stale
    source.value = resp.source
    lastUpdated.value = resp.stale ? '' : new Date().toLocaleTimeString()
  } catch {
    /* 轮询失败静默跳过, 下一轮再试 */
  }
}

// ---------- 个股所属板块 ----------
const stockBoardSnapshot = ref<StockBoards | null>(null)
const boardTags = computed(() => stockBoardSnapshot.value?.symbol === current.value.symbol ? stockBoardSnapshot.value.boards : [])
const boardHint = ref('')
const boardBackStock = ref<SymbolInfo | null>(null)
let boardsTimer: number | undefined, boardsRequest = 0

async function loadBoards() {
  clearTimeout(boardsTimer)
  const symbol = current.value.symbol, id = ++boardsRequest
  if (!/^\d{6}$/.test(symbol)) { stockBoardSnapshot.value = null; return }
  try {
    const snapshot = await fetchStockBoards(symbol)
    if (id !== boardsRequest || current.value.symbol !== symbol) return
    stockBoardSnapshot.value = snapshot
    boardHint.value = snapshot.error ? '板块更新暂不可用，保留本地数据' : ''
    boardsTimer = window.setTimeout(loadBoards, snapshot.refreshing ? 3000 : 60000)
  } catch {
    if (id !== boardsRequest) return
    boardHint.value = '板块更新暂不可用，保留本地数据'
    boardsTimer = window.setTimeout(loadBoards, 60000)
  }
}
function jumpToBoard(board: BoardInfo) {
  if (/^\d{6}$/.test(current.value.symbol)) boardBackStock.value = { ...current.value }
  period.value = '1d'
  current.value = { symbol: board.id, name: board.name, market: 'cn' }
  sideTab.value = 'boards'
}
function selectBoardStock(stock: SymbolInfo) {
  current.value = { symbol: stock.symbol, name: stock.name, market: stock.market }
  sideTab.value = 'boards'
}

let timer: number | undefined

watch([current, period], () => {
  replay.stop()
  loadInitial()
  loadChips()
})
watch(() => current.value.symbol, () => { stockBoardSnapshot.value = null; loadBoards() })

async function loadChips() {
  const symbol = current.value.symbol
  if (!/^\d{6}$/.test(symbol)) { chips.value = null; return }
  const result = await fetchChips(symbol)
  // 防止快速切换标的时旧结果覆盖新标的
  if (current.value.symbol === symbol) chips.value = result
}

watch(autoRefresh, (on) => {
  localStorage.setItem('wat.autorefresh', on ? '1' : '0')
  clearInterval(timer)
  if (on) timer = window.setInterval(refreshLatest, 15000)
})

// ---------- 状态栏 ----------
const sourceLabel = computed(() => SOURCE_LABELS[source.value] ?? source.value)
const periodLabel = computed(() => PERIODS.find((p) => p.value === period.value)?.label ?? period.value)
const statusColor = computed(() => {
  if (stale.value) return 'red'
  return source.value === 'cache' ? 'yellow' : 'green'
})

// 最新一根K线的时间(对齐 TV 的 bar 时间展示)
const lastBarTime = computed(() => {
  if (!latestBar.value) return '--'
  const d = new Date(latestBar.value.timestamp)
  const pad = (n: number) => String(n).padStart(2, '0')
  const md = `${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
  if (period.value === '1d' || period.value === '1w' || period.value === '1M') return md
  return `${md} ${pad(d.getHours())}:${pad(d.getMinutes())}`
})

// 状态栏实时时钟(北京时间)
const clock = ref('')
let clockTimer: number | undefined

function tickClock() {
  clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
}

onMounted(() => {
  window.addEventListener('keydown', onReplayKey)
  loadInitial()
  loadChips()
  loadBoards()
  refreshQuotes()
  quoteTimer = window.setInterval(refreshQuotes, 30000)
  tickClock()
  clockTimer = window.setInterval(tickClock, 1000)
  if (autoRefresh.value) timer = window.setInterval(refreshLatest, 15000)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onReplayKey)
  ++chartRequest
  ++boardsRequest
  clearTimeout(boardsTimer)
  clearTimeout(noticeTimer)
  clearTimeout(queryTimer)
  clearInterval(timer)
  clearInterval(quoteTimer)
  clearInterval(clockTimer)
})
</script>

<style scoped>
.terminal {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.topbar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  min-height: 48px;
  background: var(--panel);
  border-bottom: 1px solid var(--border);
  position: relative;
  z-index: 20;
}

.brand {
  font-weight: 700;
  font-size: 14px;
  letter-spacing: 0.5px;
  color: var(--text);
}

.menu-wrap {
  position: relative;
}

.symbol-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px;
  font-size: 13px;
}

.symbol-btn .code {
  color: var(--accent);
  font-family: monospace;
  font-weight: 700;
}

.symbol-btn .name {
  color: var(--text);
}

.symbol-btn .caret {
  color: var(--muted);
  font-size: 10px;
}

.menu-btn.open {
  border-color: var(--accent);
  color: var(--accent);
}

.backdrop {
  position: fixed;
  inset: 0;
  z-index: 39;
}

.pop {
  position: absolute;
  top: 38px;
  left: 0;
  z-index: 40;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 6px;
  box-shadow: 0 8px 24px #000a;
  padding: 8px;
}

.search-pop {
  width: 300px;
}

.search-pop input {
  width: 100%;
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text);
  padding: 6px 10px;
  font-size: 12px;
  outline: none;
}

.search-pop input:focus {
  border-color: var(--accent);
}

.results {
  list-style: none;
  margin: 6px 0 0;
  padding: 2px;
  max-height: 300px;
  overflow-y: auto;
}

.results li {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 4px;
  cursor: pointer;
}

.results li:hover {
  background: #1c2129;
}

.s-code {
  color: var(--accent);
  font-family: monospace;
}

.s-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.add {
  padding: 0 6px;
  color: var(--muted);
}

.no-hit {
  margin: 8px 4px;
  color: var(--muted);
  font-size: 12px;
}

.auto {
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}

.board-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  padding: 4px 12px;
  background: var(--panel);
  border-bottom: 1px solid var(--border);
}

.board-bar .label {
  color: var(--muted);
  font-size: 11px;
  margin-right: 2px;
}

.board-bar .tag {
  border: 1px solid var(--border);
  background: #1c2129;
  color: #9fc0ff;
  padding: 1px 8px;
  border-radius: 10px;
  font-size: 11px;
}

.board-bar .tag:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.spacer {
  flex: 1;
}

.body {
  flex: 1;
  display: flex;
  min-height: 0;
}

.side {
  width: 320px;
  min-width: 280px;
  display: flex;
  flex-direction: column;
  background: var(--panel);
  overflow: auto;
  border-left: 1px solid var(--border);
}

.main {
  flex: 1;
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.loading {
  position: absolute;
  top: 82px;
  right: 70px;
  background: #000c;
  color: var(--accent);
  padding: 4px 12px;
  border-radius: 4px;
  font-size: 12px;
  z-index: 10;
}

.empty-hint {
  position: absolute;
  inset: 0 0 0 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  color: var(--muted);
  line-height: 1.8;
  pointer-events: none;
}

.statusbar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 12px;
  background: var(--panel);
  border-top: 1px solid var(--border);
  font-size: 11px;
  color: var(--muted);
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex: none;
}

.dot.green {
  background: #2ebd85;
}

.dot.yellow {
  background: #f0b90b;
}

.dot.red {
  background: #f6465d;
}

.src {
  color: var(--text);
}

.mono {
  font-family: monospace;
  color: var(--accent);
}

.sep {
  color: #30363d;
}

.flex-spacer {
  flex: 1;
}

.warn {
  color: #f0b90b;
}

.muted {
  color: var(--muted);
}

.clock {
  font-family: monospace;
  color: var(--text);
  background: #1c2129;
  border-radius: 3px;
  padding: 0 6px;
}
.brand { display: flex; align-items: center; gap: 6px; padding: 0 8px; color: #d1d4dc; }.brand svg { color: #82a7ff; }.brand span { font-size: 12px; }.symbol-btn { border: 0; background: transparent; padding: 8px; }.symbol-btn .code { color: var(--text); font-family: inherit; }.symbol-btn .name { color: var(--muted); font-size: 12px; }.symbol-btn svg { width: 16px; color: var(--muted); }.menu-btn { display: flex; align-items: center; gap: 6px; border: 0; background: transparent; padding: 8px; font-size: 13px; }.toolbar-divider { width: 1px; height: 24px; background: var(--border); flex-shrink: 0; }.chart-type-select { background: var(--panel); border: 0; color: var(--text); padding: 8px 4px; font-size: 12px; max-width: 95px; }.layout-label { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--muted); white-space: nowrap; }.saved-dot { width: 5px; height: 5px; border-radius: 50%; background: #089981; }.auto { font-size: 11px; white-space: nowrap; }.board-bar { padding-left: 66px; }.chart-legend { min-height: 35px; display: flex; align-items: center; gap: 20px; padding: 6px 16px 4px 66px; flex-wrap: wrap; }.legend-symbol { display: flex; align-items: center; gap: 8px; white-space: nowrap; }.legend-symbol strong { font-size: 13px; font-weight: 500; }.legend-symbol > span { color: var(--muted); font-size: 12px; }.market-dot { width: 6px; height: 6px; background: #089981; border-radius: 50%; }.ohlc-legend { display: flex; gap: 12px; color: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; }.ohlc-legend b { color: var(--text); font-weight: 400; }.indicator-chips { display: flex; gap: 12px; padding: 0 12px 5px 66px; min-height: 23px; flex-wrap: wrap; }.indicator-chips button { border: 0; padding: 1px 0; color: var(--muted); background: none; font-size: 11px; display: flex; align-items: center; gap: 6px; }.indicator-chips button span { opacity: .65; }.indicator-chips svg { width: 12px; height: 12px; opacity: 0; }.indicator-chips button:hover svg { opacity: 1; }.chart-bottom { margin-left: 52px; border-top: 1px solid var(--border); min-height: 36px; display: flex; align-items: center; gap: 14px; padding: 0 10px; color: var(--muted); font-size: 11px; }.chart-bottom > div { display: flex; align-items: center; gap: 4px; margin-right: auto; }.chart-bottom button { border: 0; background: none; padding: 6px; color: var(--muted); font-size: 11px; }.chart-bottom button.selected { color: #82a7ff; }.chart-bottom svg { width: 16px; height: 16px; }.right-rail { width: 46px; flex-shrink: 0; display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 8px 0; border-left: 1px solid var(--border); background: var(--panel); }.right-rail .active { background: #2962ff20; color: #82a7ff; }.rail-spacer { flex: 1; }.side :deep(.watchlist) { flex: 1; min-height: 180px; }.symbol-summary { padding: 20px 16px 8px; border-top: 1px solid var(--border); }.summary-caption { color: var(--muted); font-size: 11px; }.symbol-summary h2 { margin: 10px 0 16px; font-size: 17px; font-weight: 500; }.summary-price { font-size: 29px; font-variant-numeric: tabular-nums; }.summary-price span { font-size: 11px; color: var(--muted); margin-left: 8px; }.symbol-summary p { font-size: 12px; margin: 6px 0 14px; }.summary-link { display: flex; align-items: center; justify-content: space-between; width: 100%; border: 0; border-top: 1px solid var(--border); padding: 12px 0; background: none; color: var(--muted); }.summary-link svg { width: 15px; height: 15px; }.side-heading { display: flex; align-items: center; justify-content: space-between; min-height: 52px; padding: 8px 16px; border-bottom: 1px solid var(--border); font-size: 14px; }.details-content { padding: 24px 18px; }.large-symbol { width: 46px; height: 46px; border-radius: 50%; display: grid; place-items: center; background: #2a3143; color: #a7b8e6; font-size: 20px; }.details-content h2 { font-weight: 500; font-size: 21px; margin-bottom: 8px; }.detail-price { margin: 28px 0; font-size: 32px; }.detail-price small { font-size: 11px; color: var(--muted); }.detail-section-title { border-top: 1px solid var(--border); padding-top: 20px; margin: 20px 0 16px; font-weight: 500; }dl { display: grid; grid-template-columns: 1fr auto; gap: 15px; font-size: 12px; }dt { color: var(--muted); }dd { margin: 0; text-align: right; font-variant-numeric: tabular-nums; }.detail-tags { display: flex; flex-wrap: wrap; gap: 8px; }.detail-tags button { background: #2a2e39; border: 0; font-size: 11px; }.wide-button { width: 100%; margin-top: 28px; padding: 10px; background: #2962ff20; color: #82a7ff; border-color: #2962ff66; }.object-section { padding: 18px 16px 10px; font-size: 12px; }.object-row { display: flex; align-items: center; gap: 10px; padding: 8px 16px; width: 100%; min-height: 42px; border: 0; border-radius: 0; background: transparent; text-align: left; }.object-row > span { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.object-row > svg { width: 16px; height: 16px; color: var(--muted); }.object-row:hover { background: #2a2e39; }.object-empty { color: var(--muted); font-size: 12px; line-height: 1.9; padding: 16px; }.toast { position: fixed; top: 64px; left: 50%; transform: translateX(-50%); padding: 12px 20px; background: #2a2e39; border: 1px solid var(--border); border-radius: 6px; z-index: 120; }.statusbar { min-height: 26px; }.statusbar .clock { border: none; }
@media(max-width: 1200px) { .layout-label, .auto, .brand span { display: none; }.topbar { gap: 4px; }.side { width: 290px; min-width: 290px; }.symbol-btn .name { display: none; } }
@media(max-width: 850px) { .side { position: absolute; right: 46px; top: 0; bottom: 0; z-index: 15; box-shadow: -12px 0 30px #0004; }.body { position: relative; }.topbar { flex-wrap: wrap; }.ohlc-legend { display: none; }.statusbar .src, .statusbar .mono, .statusbar .muted { display: none; }.chart-type-select { max-width: 72px; }.symbol-btn { padding: 6px; }.brand { padding: 0 4px; } }
.favorite-button { color: var(--muted); }.favorite-button.favorited { color: #f5c842; }.favorite-button.favorited :deep(svg) { fill: #f5c84233; }.replay-entry.open { background: #2962ff20; color: #82a7ff; }.replay-entry:disabled { opacity: .4; cursor: default; }
</style>
