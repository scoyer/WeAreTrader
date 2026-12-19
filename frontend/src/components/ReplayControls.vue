<template>
  <section class="replay-controls" aria-label="K线回放控制">
    <div class="replay-topline"><span class="replay-badge"><span></span>K 线回放</span><span class="replay-time">{{ selecting ? '点击图表选择起点' : formatTime(replayTimestamp ?? history[count - 1]?.timestamp) }}</span><button class="icon-btn" title="退出回放，返回最新行情" aria-label="退出回放" @click="$emit('exit')"><AppIcon name="close" /></button></div>
    <div class="replay-actions">
      <button class="choose-bar" :class="{ selected: selecting }" @click="$emit('choose')"><AppIcon name="replay" />选取 K 线</button>
      <label class="date-picker" title="在已加载的历史范围内选择日期"><AppIcon name="calendar" /><input type="datetime-local" aria-label="回放起始时间" :value="dateValue" :min="formatInput(history[0]?.timestamp)" :max="formatInput(history.at(-1)?.timestamp)" @focus="$emit('pause')" @change="selectDate" /></label>
      <label class="granularity-control">源数据<select :value="granularity" aria-label="回放源数据粒度" @change="$emit('granularity', ($event.target as HTMLSelectElement).value as ReplayGranularity)"><option value="bar">逐根 K 线</option><option v-for="value in ['1m', '5m', '15m']" :key="value" :value="value" :disabled="!canIntraday">真实 {{ value.replace('m', ' 分钟') }}</option></select></label>
      <span class="replay-divider"></span>
      <button class="play-button" :disabled="selecting || atEnd" :title="playing ? '暂停（空格）' : '播放（空格）'" :aria-label="playing ? '暂停回放' : '播放回放'" @click="$emit('play')"><AppIcon :name="playing ? 'pause' : 'play'" /></button>
      <button class="icon-btn" :disabled="selecting || atEnd || detailLoading" :title="granularity === 'bar' ? '前进一根（→）' : '前进一个分钟片段（→）'" aria-label="前进一根K线" @click="$emit('step')"><AppIcon name="step" /></button>
      <select :value="REPLAY_SPEEDS.includes(speed) ? speed : 'custom'" aria-label="回放速度" @change="selectSpeed"><option v-for="value in REPLAY_SPEEDS" :key="value" :value="value">{{ value < 1 ? `${formatSeconds(1 / value)} 秒/根图表K线` : `${value} 根图表K线/秒` }}</option><option value="custom">自定义</option></select>
      <label class="custom-speed"><input type="number" :value="speed" :min="MIN_REPLAY_SPEED" :max="MAX_REPLAY_SPEED" step="0.01" aria-label="自定义回放速度" @change="customSpeed" />根图表K线/秒</label>
      <span class="speed-description">{{ formatSeconds(1 / speed) }} 秒/根图表K线</span>
      <label class="progress-control" title="只显示下一步等待进度，不修改 K 线价格"><input type="checkbox" :checked="showProgress" aria-label="显示回放推进进度" @change="$emit('show-progress', ($event.target as HTMLInputElement).checked)" />推进进度</label>
      <button class="return-live" @click="$emit('exit')">返回最新行情</button>
    </div>
    <div v-if="granularity !== 'bar'" class="intraday-status" :class="{ failed: detailError }" role="status">{{ detailError || (detailLoading ? '正在读取真实历史分钟数据，等待期间暂停推进…' : `按真实 ${granularity.replace('m', ' 分钟')} 聚合日线，倍速按日线计；单步推进一个源片段 · 当前片段 ${detailCount} / ${detailTotal || '—'} · 不补造缺失行情数据`) }}<span v-if="!canIntraday"> · 仅支持 A 股日线图</span></div>
    <div v-if="detailNotice" class="render-note">{{ detailNotice }}</div>
    <div v-if="!selecting && currentBar" class="replay-direction" role="status"><span class="direction-pill" :class="closeChange > 0 ? 'up' : closeChange < 0 ? 'down' : ''">{{ closeChange > 0 ? '↗' : closeChange < 0 ? '↘' : '→' }} 较前收 {{ closeChange > 0 ? '+' : '' }}{{ closeChange.toFixed(2) }} <span v-if="previousBar?.close">({{ (closeChange / previousBar.close * 100).toFixed(2) }}%)</span></span><span>{{ partial ? '形成中日线' : '本根' }} {{ currentBar.close > currentBar.open ? '收高于开' : currentBar.close < currentBar.open ? '收低于开' : '开收持平' }}</span><span>开 {{ currentBar.open.toFixed(2) }} → {{ partial ? '当前' : '收' }} {{ currentBar.close.toFixed(2) }}</span></div>
    <div v-if="showProgress && playing && !selecting && !atEnd" class="playback-progress" aria-label="回放等待进度"><span v-if="detailLoading" class="waiting-data">等待真实分钟数据…</span><div v-else-if="granularity !== 'bar'" class="progress-track"><span :style="{ animation: 'none', transform: `scaleX(${detailTotal ? detailCount / detailTotal : 0})`, transition: 'transform 25ms linear' }"></span></div><div v-else :key="`${count}-${speed}`" class="progress-track"><span :style="{ animationDuration: (1000 / speed) + 'ms' }"></span></div></div>
    <div class="render-note">实体、上下影线及指标只按真实片段更新；进度条不是逐秒价格走势。</div>
    <div class="replay-bottomline"><span>{{ error || (selecting ? '仅可选择已加载历史；可退出后向左拖动加载更早数据。' : atEnd ? '已到达本次回放末尾' : `${partial ? '已完成' : '已显示'} ${count} / ${history.length} 根 · 空格播放/暂停，→ ${granularity === 'bar' ? '逐根前进' : '按分钟片段前进'}`) }}</span><span>右侧自选和板块报价仍为最新快照</span></div>
  </section>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { REPLAY_SPEEDS, MIN_REPLAY_SPEED, MAX_REPLAY_SPEED } from '../chart/useBarReplay'
import type { ReplayGranularity } from '../chart/intradayReplay'
import type { Bar } from '../types'
const props = defineProps<{ selecting: boolean; playing: boolean; speed: number; count: number; history: Bar[]; atEnd: boolean; showProgress: boolean; granularity: ReplayGranularity; canIntraday: boolean; detailLoading: boolean; detailError: string; detailNotice: string; partial: boolean; detailCount: number; detailTotal: number; currentBar?: Bar; replayTimestamp?: number }>()
const emit = defineEmits<{ 'show-progress': [value: boolean]; granularity: [value: ReplayGranularity]; pause: []; choose: []; play: []; step: []; exit: []; speed: [value: number]; select: [index: number] }>()
const error = ref('')
const currentBar = computed(() => props.currentBar ?? props.history[props.count - 1])
const previousBar = computed(() => props.history[props.count - (props.partial ? 1 : 2)])
const closeChange = computed(() => previousBar.value ? currentBar.value.close - previousBar.value.close : 0)
function formatSeconds(value: number) { return Number(value.toFixed(2)).toString() }
function customSpeed(event: Event) {
  const input = event.target as HTMLInputElement
  const value = Number(input.value)
  if (!Number.isFinite(value) || value < MIN_REPLAY_SPEED || value > MAX_REPLAY_SPEED) {
    error.value = `速度范围为 ${MIN_REPLAY_SPEED}–${MAX_REPLAY_SPEED} 根/秒`; input.value = String(props.speed); return
  }
  error.value = ''; emit('speed', value)
}
function selectSpeed(event: Event) {
  const input = event.target as HTMLSelectElement
  if (input.value === 'custom') { input.closest('.replay-actions')?.querySelector<HTMLInputElement>('.custom-speed input')?.focus(); return }
  error.value = ''; emit('speed', Number(input.value))
}
const dateValue = computed(() => formatInput(props.replayTimestamp ?? props.history[props.count - 1]?.timestamp))
function formatInput(timestamp?: number) { return timestamp == null ? '' : new Date(timestamp + 8 * 3600000).toISOString().slice(0, 16) }
function formatTime(timestamp?: number) { return timestamp == null ? '—' : new Date(timestamp).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) }
function selectDate(event: Event) {
  const value = (event.target as HTMLInputElement).value
  const timestamp = Date.parse(value + '+08:00')
  const history = props.history
  if (!Number.isFinite(timestamp) || timestamp < history[0].timestamp || timestamp > history[history.length - 1].timestamp) {
    error.value = '请选择已加载历史范围内的日期与时间'; return
  }
  error.value = ''
  emit('select', history.findIndex(bar => bar.timestamp >= timestamp))
}
</script>
<style scoped>
.replay-controls { margin: 0 12px 10px 64px; background: #1e222d; border: 1px solid #434651; border-radius: 8px; box-shadow: 0 4px 16px #0004; padding: 8px 12px; z-index: 8; flex-shrink: 0; }.replay-topline, .replay-actions, .replay-bottomline { display: flex; align-items: center; gap: 10px; }.replay-topline { margin-bottom: 5px; }.replay-badge { display: flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 500; white-space: nowrap; }.replay-badge > span { width: 6px; height: 6px; border-radius: 50%; background: #2962ff; }.replay-time { color: #9598a1; font-size: 11px; font-variant-numeric: tabular-nums; margin-right: auto; }.replay-topline .icon-btn { height: 25px; width: 25px; padding: 4px; }.replay-actions { flex-wrap: wrap; }.replay-actions button { display: flex; align-items: center; justify-content: center; gap: 6px; border: none; background: transparent; height: 32px; font-size: 12px; }.replay-actions button:hover { background: #2a2e39; }.replay-actions .selected { background: #2962ff22; color: #82a7ff; }.replay-actions svg { width: 17px; height: 17px; }.replay-actions .play-button { width: 34px; background: #2962ff; color: white; }.replay-divider { width: 1px; height: 22px; background: #434651; }.date-picker { display: flex; align-items: center; gap: 6px; color: #9598a1; }.date-picker input { color: #d1d4dc; background: transparent; border: 1px solid #434651; padding: 5px; border-radius: 4px; font-size: 11px; max-width: 190px; }.replay-actions select { background: #1e222d; color: #d1d4dc; border: 1px solid #434651; border-radius: 4px; height: 30px; font-size: 11px; }.return-live { margin-left: auto; color: #82a7ff; }.replay-bottomline { margin-top: 9px; font-size: 10px; color: #787b86; justify-content: space-between; flex-wrap: wrap; gap: 4px; }button:disabled { opacity: .35; cursor: default; }@media(max-width: 850px) { .replay-controls { margin: 0 8px 8px 58px; padding: 8px; }.replay-actions { gap: 5px; }.date-picker input { max-width: 160px; }.replay-divider { display: none; }.return-live { margin-left: 0; } }
.custom-speed { display: flex; align-items: center; gap: 5px; font-size: 11px; color: #9598a1; }.custom-speed input { width: 65px; height: 30px; background: #131722; border: 1px solid #434651; border-radius: 4px; color: #d1d4dc; padding: 4px 6px; }.speed-description { color: #787b86; font-size: 10px; white-space: nowrap; }.replay-direction { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; color: #9598a1; margin-top: 10px; font-size: 11px; font-variant-numeric: tabular-nums; }.direction-pill { color: #b2b5be; border-radius: 4px; padding: 4px 8px; background: #ffffff08; }.direction-pill.up { color: var(--up); background: color-mix(in srgb, var(--up) 10%, transparent); }.direction-pill.down { color: var(--down); background: color-mix(in srgb, var(--down) 10%, transparent); }
.granularity-control { display: flex; align-items: center; gap: 6px; color: #9598a1; font-size: 11px; }.intraday-status { margin-top: 10px; font-size: 11px; color: #82a7ff; line-height: 1.7; }.intraday-status.failed { color: #f5c842; }
.progress-control { display: flex; gap: 5px; align-items: center; white-space: nowrap; font-size: 11px; color: #b2b5be; }.progress-control input { accent-color: #2962ff; }.render-note { margin-top: 8px; color: #787b86; font-size: 10px; line-height: 1.6; }
.playback-progress { margin-top: 10px; height: 12px; display: flex; align-items: center; }.progress-track { width: 100%; height: 3px; border-radius: 3px; overflow: hidden; background: #363a45; }.progress-track span { display: block; width: 100%; height: 100%; background: #2962ff; transform-origin: left; animation: replay-wait linear forwards; }.waiting-data { font-size: 10px; color: #9598a1; }@keyframes replay-wait { from { transform: scaleX(0); } to { transform: scaleX(1); } }
</style>
