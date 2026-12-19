<template>
  <section class="board-panel">
    <header><strong>{{ isBoard ? '板块详情' : '所属板块' }}</strong><button class="icon-btn" title="检查更新" aria-label="检查板块更新" :disabled="busy" @click="isBoard ? load() : emit('refresh')"><AppIcon name="reset" /></button></header>
    <div class="board-scroll">
      <template v-if="!isBoard">
        <div class="stock-title">{{ name }}<small>{{ symbol }}</small></div>
        <div v-for="group in groups" :key="group.kind" class="board-group"><h4>{{ group.label }}</h4><button v-for="board in stock?.boards.filter(item => item.kind === group.kind)" :key="board.id" class="board-link" @click="emit('open-board', board)"><span>{{ board.name }}<small>{{ board.id.toUpperCase() }}</small></span><AppIcon name="chevron" /></button><p v-if="!stock?.boards.some(item => item.kind === group.kind)" class="muted">{{ stock?.refreshing ? '正在补全板块关系…' : '暂无已缓存数据' }}</p></div>
      </template>
      <template v-else>
        <button v-if="backStock" class="back-stock" @click="emit('select-stock', backStock)">‹ 返回 {{ backStock.name }}</button>
        <div class="stock-title">{{ detail?.board.name || name }}<small>{{ symbol.toUpperCase() }} · {{ detail?.board.kind === 'industry' ? '行业' : '概念／特色' }}</small></div>
        <div class="board-price" :class="changeClass(detail?.quote?.change_pct)">{{ display(detail?.quote?.price) }}<span v-if="detail?.quote?.change_pct != null">{{ signed(detail.quote.change_pct) }}%</span></div>
        <small v-if="detail?.quote_stale">指数报价暂不可用，沿用上次快照或显示空值</small>
        <div class="breadth"><span>上涨 <b class="up">{{ detail?.rising ?? '—' }}</b></span><span>下跌 <b class="down">{{ detail?.falling ?? '—' }}</b></span><span>平盘 <b>{{ detail?.flat ?? '—' }}</b></span></div>
        <div v-if="detail?.unavailable" class="muted small">{{ detail.unavailable }} 只暂无涨跌数据</div>
        <div class="members-title">成分股 <span>{{ detail?.total ?? '—' }}</span></div>
        <input v-model="query" class="member-search" placeholder="搜索成分股代码 / 名称" aria-label="搜索成分股" />
        <div class="member-head"><span>品种</span><button @click="ascending = !ascending">涨跌幅 {{ ascending ? '↑' : '↓' }}</button></div>
        <button v-for="member in filteredMembers" :key="member.symbol" class="member-row" @click="emit('select-stock', member)"><span>{{ member.name }}<small>{{ member.symbol }}</small></span><span :class="changeClass(member.change_pct)">{{ display(member.price) }}<small>{{ member.change_pct == null ? '—' : signed(member.change_pct) + '%' }}</small></span></button>
        <p v-if="detail?.members.length && !filteredMembers.length" class="empty-board">无匹配成分股</p>
        <p v-if="!detail?.members.length" class="empty-board">{{ detail?.refreshing ? '正在后台获取成分股，首次加载可能较慢…' : '暂无已缓存的成分股' }}</p>
      </template>
      <div class="snapshot-status" role="status"><span v-if="error">{{ error }}</span><span v-else-if="snapshot?.refreshing">后台更新中，优先展示已缓存数据</span><span v-else-if="snapshot?.error">更新暂不可用，保留上次成功数据</span><span v-else-if="snapshot?.stale">等待后台更新</span><span v-else>本地快照</span><small>东财 · 免费延迟数据</small><small>{{ snapshot?.updated_at ? '获取于 ' + formatTime(snapshot.updated_at) : '首次访问后自动建立缓存' }}</small><small>板块关系约每日检查，成分行情约每 15 分钟检查；获取时间不代表行情实时。</small></div>
    </div>
  </section>
</template>
<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { fetchBoardDetail } from '../api/client'
import type { BoardDetail, BoardInfo, StockBoards, SymbolInfo } from '../types'
const props = defineProps<{ symbol: string; name: string; stock: StockBoards | null; backStock: SymbolInfo | null }>()
const emit = defineEmits<{ 'open-board': [board: BoardInfo]; 'select-stock': [stock: SymbolInfo]; refresh: [] }>()
const groups = [{ kind: 'industry', label: '所属行业' }, { kind: 'concept', label: '概念与特色板块' }]
const isBoard = computed(() => /^bk\d+$/i.test(props.symbol))
const detail = ref<BoardDetail | null>(null), error = ref(''), busy = ref(false), query = ref(''), ascending = ref(false)
const snapshot = computed(() => isBoard.value ? detail.value : props.stock)
const filteredMembers = computed(() => (detail.value?.members || []).filter(member => member.symbol.includes(query.value.trim()) || member.name.includes(query.value.trim())).slice().sort((a, b) => {
  if (a.change_pct == null) return b.change_pct == null ? 0 : 1
  if (b.change_pct == null) return -1
  return (a.change_pct - b.change_pct) * (ascending.value ? 1 : -1)
}))
let timer: number | undefined, request = 0
async function load() {
  clearTimeout(timer)
  if (!isBoard.value) return
  const id = ++request, symbol = props.symbol
  busy.value = true
  try {
    const data = await fetchBoardDetail(symbol)
    if (id !== request) return
    detail.value = data; error.value = ''
  } catch {
    if (id !== request) return
    error.value = '暂时无法检查更新，已有数据仍可查看'
  } finally {
    if (id === request) { busy.value = false; timer = window.setTimeout(load, detail.value?.refreshing ? 3000 : 60000) }
  }
}
function display(value?: number | null) { return value == null ? '—' : value.toFixed(2) }
function signed(value: number) { return (value > 0 ? '+' : '') + value.toFixed(2) }
function changeClass(value?: number | null) { return value == null || value === 0 ? '' : value > 0 ? 'up' : 'down' }
function formatTime(value: string) { return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) }
watch(() => props.symbol, () => { ++request; clearTimeout(timer); detail.value = null; query.value = ''; error.value = ''; busy.value = false; load() }, { immediate: true })
onUnmounted(() => { ++request; clearTimeout(timer) })
</script>
<style scoped>
.board-panel { display: flex; flex-direction: column; min-height: 0; height: 100%; }header { display: flex; align-items: center; justify-content: space-between; padding: 9px 14px; border-bottom: 1px solid var(--border); min-height: 52px; }header strong { font-size: 14px; font-weight: 500; }.board-scroll { overflow: auto; padding: 16px; }.stock-title { font-size: 20px; margin: 8px 0 20px; }small { display: block; color: var(--muted); font-size: 11px; margin-top: 5px; }.board-group h4, .members-title { font-size: 12px; color: var(--muted); font-weight: 400; margin: 22px 0 10px; }.board-link, .member-row { display: flex; align-items: center; justify-content: space-between; width: 100%; border: 0; border-radius: 4px; background: transparent; padding: 10px 6px; text-align: left; }.board-link svg { width: 15px; color: var(--muted); }.board-link:hover, .member-row:hover { background: #2a2e39; }.board-price { font-size: 28px; font-variant-numeric: tabular-nums; }.board-price span { font-size: 13px; margin-left: 12px; }.breadth { display: flex; justify-content: space-between; gap: 8px; margin: 22px 0 12px; font-size: 12px; color: var(--muted); }.breadth b { font-weight: 500; }.up { color: var(--up); }.down { color: var(--down); }.member-search { width: 100%; padding: 8px 10px; border: 1px solid var(--border); border-radius: 4px; background: transparent; color: var(--text); }.member-head { display: flex; justify-content: space-between; color: var(--muted); font-size: 11px; margin: 12px 0 4px; }.member-head button { border: 0; padding: 0; background: none; color: var(--muted); }.member-row > span:last-child { text-align: right; font-variant-numeric: tabular-nums; }.member-row > span:last-child small { color: inherit; }.snapshot-status { border-top: 1px solid var(--border); margin-top: 24px; padding: 16px 0; font-size: 12px; color: #9598a1; line-height: 1.8; }.snapshot-status small { line-height: 1.7; }.back-stock { border: 0; background: none; padding: 0; color: #82a7ff; margin-bottom: 12px; }.empty-board { padding: 16px 0; color: var(--muted); font-size: 12px; line-height: 1.9; }.muted, .small { font-size: 11px; color: var(--muted); }
</style>
