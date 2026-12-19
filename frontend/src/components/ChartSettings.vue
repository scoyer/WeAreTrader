<template>
  <Teleport to="body"><div class="modal-shade" @click.self="$emit('close')"><section ref="dialog" class="chart-settings" role="dialog" aria-modal="true" aria-labelledby="chart-settings-title" tabindex="-1" @keydown.stop @keydown.esc="$emit('close')" @keydown.tab="trapFocus">
    <header><h2 id="chart-settings-title">图表设置</h2><button class="icon-btn" aria-label="关闭" @click="$emit('close')"><AppIcon name="close" /></button></header>
    <div class="settings-main"><nav><button v-for="(title, key) in tabs" :key="key" :class="{ selected: tab === key }" @click="tab = key">{{ title }}</button></nav><div class="settings-fields">
      <template v-if="tab === 'symbol'"><p class="eyebrow">价格图表</p><label>图表类型<select v-model="draft.candleType"><option value="candle_solid">蜡烛图</option><option value="candle_stroke">空心蜡烛图</option><option value="ohlc">美国线</option><option value="area">面积图</option></select></label><label>涨跌颜色<select v-model="draft.redUp"><option :value="true">红涨绿跌</option><option :value="false">绿涨红跌</option></select></label></template>
      <template v-else-if="tab === 'canvas'"><p class="eyebrow">画布外观</p><label>背景颜色<input v-model="draft.background" type="color" /></label><label>网格线<input v-model="draft.grid" type="checkbox" /></label><label>十字光标<input v-model="draft.crosshair" type="checkbox" /></label></template>
      <template v-else><p class="eyebrow">价格标记</p><label>显示最新价线与标签<input v-model="draft.lastPrice" type="checkbox" /></label><p class="setting-note">价格轴随可见行情自动缩放。时间轴使用北京时间。</p></template>
    </div></div>
    <footer><button class="text-button" @click="draft = { ...chartDefaults }">恢复默认</button><div><button @click="$emit('close')">取消</button><button class="primary" @click="$emit('save', draft)">确定</button></div></footer>
  </section></div></Teleport>
</template>
<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { chartDefaults, type ChartPreferences } from './chartPreferences'
const props = defineProps<{ modelValue: ChartPreferences }>()
defineEmits<{ close: []; save: [settings: ChartPreferences] }>()
const draft = ref({ ...props.modelValue }), tab = ref('symbol'), dialog = ref<HTMLElement>()
const tabs = { symbol: '品种', canvas: '画布', scales: '坐标与标记' }
const previousFocus = document.activeElement as HTMLElement | null
onMounted(() => nextTick(() => dialog.value?.focus()))
onUnmounted(() => previousFocus?.focus())
function trapFocus(event: KeyboardEvent) {
 const items = dialog.value?.querySelectorAll<HTMLElement>('button, input, select'); if (!items?.length) return
 const first = items[0], last = items[items.length - 1]
 if (event.shiftKey && (document.activeElement === first || document.activeElement === dialog.value)) { event.preventDefault(); last.focus() }
 else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
}
</script>
<style scoped>
.modal-shade { position: fixed; inset: 0; background: #0009; z-index: 100; display: grid; place-items: center; padding: 16px; }.chart-settings { width: 640px; max-width: 100%; max-height: calc(100dvh - 32px); overflow: auto; background: #1e222d; border: 1px solid #363a45; border-radius: 10px; box-shadow: 0 20px 80px #0008; outline: none; }header, footer { display: flex; justify-content: space-between; align-items: center; padding: 18px 24px; }header { border-bottom: 1px solid #363a45; }h2 { margin: 0; font-size: 20px; }.settings-main { display: flex; min-height: 310px; }nav { width: 155px; padding: 14px 0; border-right: 1px solid #363a45; flex-shrink: 0; }nav button { display: block; width: 100%; border: none; border-radius: 0; padding: 14px 20px; text-align: left; background: none; }nav .selected { background: #2962ff22; color: #82a7ff; }.settings-fields { padding: 18px 24px; flex: 1; }label { display: flex; align-items: center; justify-content: space-between; gap: 16px; min-height: 50px; }select { width: 150px; background: #1e222d; border: 1px solid #434651; border-radius: 4px; padding: 8px; color: #d1d4dc; }input[type=color] { background: none; border: 1px solid #434651; border-radius: 4px; width: 44px; height: 30px; }.eyebrow, .setting-note { color: #9598a1; font-size: 12px; line-height: 1.8; }footer { border-top: 1px solid #363a45; }footer div { display: flex; gap: 10px; }footer button { padding: 8px 18px; }.text-button { border: none; color: #9598a1; background: none; }.primary { background: #2962ff; color: white; border-color: #2962ff; }@media(max-width: 540px) { nav { width: 105px; }nav button { padding: 14px 10px; }.settings-fields { padding: 14px; }label { flex-wrap: wrap; padding: 8px 0; } }
</style>
