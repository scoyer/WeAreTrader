<template>
  <div class="watchlist">
    <div class="watch-head"><strong>自选列表 <span class="count">{{ items.length }}</span></strong><button class="icon-btn" title="添加品种" aria-label="添加品种" @click="$emit('add')"><AppIcon name="plus" /></button></div>
    <div class="table-head"><button @click="setSort('symbol')">品种 {{ sort === 'symbol' ? direction > 0 ? '↑' : '↓' : '' }}</button><button @click="setSort('price')">最新价 {{ sort === 'price' ? direction > 0 ? '↑' : '↓' : '' }}</button><button @click="setSort('change_pct')">涨跌幅 {{ sort === 'change_pct' ? direction > 0 ? '↑' : '↓' : '' }}</button></div>
    <ul><li v-for="s in sortedItems" :key="s.market + s.symbol" :class="{ active: s.symbol === active }">
      <button class="watch-row" @click="$emit('select', s)"><span class="symbol-cell"><span class="symbol-avatar">{{ s.name.slice(0, 1) }}</span><span><b>{{ s.symbol }}</b><small>{{ s.name }}</small></span></span><span class="quote-value" :class="pctClass(s.symbol)">{{ quotes[s.symbol]?.price.toFixed(2) ?? '—' }}</span><span class="quote-value" :class="pctClass(s.symbol)">{{ formatPct(s.symbol) }}</span></button>
      <button class="remove-symbol" :aria-label="'移除' + s.name" title="移除自选" @click="$emit('remove', s)">×</button>
    </li></ul>
    <div v-if="!items.length" class="watch-empty"><AppIcon name="list" /><p>关注你的市场</p><span>添加品种，集中查看最新行情</span><button @click="$emit('add')">添加品种</button></div>
  </div>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import type { Quote, SymbolInfo } from '../types'
const props = defineProps<{ items: SymbolInfo[]; active: string; quotes: Record<string, Quote> }>()
defineEmits<{ select: [s: SymbolInfo]; remove: [s: SymbolInfo]; add: [] }>()
const sort = ref(''), direction = ref(1)
function setSort(key: string) { direction.value = sort.value === key ? -direction.value : 1; sort.value = key }
const sortedItems = computed(() => [...props.items].sort((a, b) => {
  if (!sort.value) return 0
  if (sort.value === 'symbol') return a.symbol.localeCompare(b.symbol) * direction.value
  const key = sort.value as 'price' | 'change_pct'
  return ((props.quotes[a.symbol]?.[key] ?? -Infinity) - (props.quotes[b.symbol]?.[key] ?? -Infinity)) * direction.value
}))
function pctClass(symbol: string) { const n = props.quotes[symbol]?.change_pct ?? 0; return n > 0 ? 'up' : n < 0 ? 'down' : 'flat' }
function formatPct(symbol: string) { const q = props.quotes[symbol]; return q ? `${q.change_pct > 0 ? '+' : ''}${q.change_pct.toFixed(2)}%` : '—' }
</script>
<style scoped>
.watchlist { display: flex; flex-direction: column; min-height: 0; height: 100%; }.watch-head { display: flex; align-items: center; justify-content: space-between; padding: 12px 14px; border-bottom: 1px solid var(--border); }.watch-head strong { font-weight: 500; font-size: 14px; }.count { color: var(--muted); font-size: 11px; margin-left: 8px; }.table-head { display: grid; grid-template-columns: 1fr 72px 76px; padding: 5px 10px; border-bottom: 1px solid var(--border); }.table-head button { border: 0; background: none; color: var(--muted); font-size: 11px; padding: 6px 0; text-align: right; }.table-head button:first-child { text-align: left; }ul { list-style: none; margin: 0; padding: 0; overflow-y: auto; }li { position: relative; border-bottom: 1px solid #ffffff04; }.watch-row { width: 100%; display: grid; grid-template-columns: minmax(0, 1fr) 72px 76px; align-items: center; padding: 11px 10px; background: transparent; border: 0; border-radius: 0; text-align: left; }.watch-row:hover { background: #2a2e39; }li.active { background: #2962ff15; box-shadow: inset 2px 0 #2962ff; }.symbol-cell { display: flex; gap: 8px; align-items: center; min-width: 0; }.symbol-cell > span:last-child { min-width: 0; }.symbol-cell b { font-size: 12px; font-weight: 500; }.symbol-cell small { display: block; margin-top: 3px; font-size: 10px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }.symbol-avatar { display: grid; place-items: center; width: 25px; height: 25px; flex-shrink: 0; border-radius: 50%; background: #2a3143; color: #a7b8e6; font-size: 11px; }.quote-value { font-variant-numeric: tabular-nums; text-align: right; font-size: 12px; }.up { color: var(--up); }.down { color: var(--down); }.flat { color: var(--muted); }.remove-symbol { position: absolute; right: 2px; top: -2px; background: var(--panel); border: 0; padding: 0 3px; font-size: 11px; opacity: 0; }li:hover .remove-symbol, li:focus-within .remove-symbol { opacity: 1; }.watch-empty { text-align: center; padding: 40px 16px; color: var(--muted); }.watch-empty svg { margin: auto; }.watch-empty p { color: var(--text); }.watch-empty span { display: block; font-size: 12px; margin-bottom: 20px; }
</style>
