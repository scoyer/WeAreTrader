<template>
  <Teleport to="body">
    <div class="settings-backdrop" @mousedown.self="emit('close')" @keydown.esc.stop="emit('close')">
      <section ref="dialog" class="indicator-settings" role="dialog" aria-modal="true" aria-labelledby="indicator-title" tabindex="-1" @keydown.stop @keydown.tab="trapFocus">
        <header class="settings-header"><h2 id="indicator-title">指标设置</h2><button class="icon-button" aria-label="关闭" @click="emit('close')">×</button></header>
        <div class="settings-layout">
          <aside class="indicator-list" aria-label="选择指标">
            <template v-for="group in ['主图', '副图']" :key="group">
              <div class="list-heading">{{ group }}</div>
              <button v-for="item in indicatorDefinitions.filter(i => i.pane === group)" :key="item.id" :class="{ selected: selected === item.id }" @click="selected = item.id">
                <span class="indicator-code">{{ item.id === 'CHIPSDIST' ? '筹码' : item.id }}</span><span class="enabled-dot" :class="{ enabled: draftEnabled[item.id] }"></span><small>{{ item.name }}</small>
              </button>
            </template>
          </aside>
          <div class="settings-detail">
            <div class="detail-title"><div><h3>{{ definition.id === 'CHIPSDIST' ? '筹码分布' : definition.id }}</h3><span>{{ definition.name }}</span></div><label class="enable-control"><input v-model="draftEnabled[selected]" type="checkbox" />启用指标</label></div>
            <div class="settings-tabs" role="tablist" aria-label="设置分类"><button v-for="(label, key) in tabs" :id="`tab-${key}`" :key="key" role="tab" :aria-selected="tab === key" aria-controls="settings-panel" :class="{ current: tab === key }" @click="tab = key">{{ label }}</button></div>
            <div id="settings-panel" class="settings-content" role="tabpanel" :aria-labelledby="`tab-${tab}`">
              <template v-if="tab === 'inputs'">
                <div class="section-caption">计算参数<span v-if="definition.variable" class="caption-note"> · 周期可增删 {{ variableCount }}/{{ definition.variable.max }}</span></div>
                <div v-for="(row, index) in rows" :key="selected + index" class="field-row">
                  <span>{{ row.label }}</span>
                  <span class="param-control">
                    <input v-model.number="draftParams[selected][row.index]" type="number" :min="row.min" :max="row.max" :step="row.step" :aria-label="row.label" />
                    <button v-if="row.variable" type="button" class="param-remove" :disabled="variableCount <= definition.variable!.min" :title="`删除 ${row.label}`" :aria-label="`删除 ${row.label}`" @click="removeParam(row.index)">×</button>
                  </span>
                </div>
                <button v-if="definition.variable && variableCount < definition.variable.max" type="button" class="param-add" @click="addParam">+ {{ definition.variable.addLabel }}</button>
                <p v-if="!rows.length" class="settings-note">按换手率衰减模型计算持仓成本分布，无需设置计算参数。红色表示获利，绿色表示套牢。</p>
                <p v-else-if="definition.variable" class="settings-note">可添加 {{ definition.variable.min }}–{{ definition.variable.max }} 条周期，每条使用独立的颜色与参数。</p>
                <p v-if="error" class="settings-error" role="alert">{{ error }}</p>
              </template>
              <template v-else-if="tab === 'style'">
                <div class="section-caption">线条</div>
                <label v-for="(plot, index) in plots" :key="selected + index" class="field-row"><span>{{ plot }}</span><span class="color-control"><input v-model="draftAppearance[selected].colors[index]" type="color" :aria-label="plot + '颜色'" /><span :style="{ background: draftAppearance[selected].colors[index], height: draftAppearance[selected].width + 'px' }"></span></span></label>
                <label v-if="plots.length" class="field-row"><span>线宽</span><select v-model.number="draftAppearance[selected].width"><option v-for="width in [1, 2, 3, 4]" :key="width" :value="width">{{ width }} px</option></select></label>
                <p v-else class="settings-note">筹码分布使用固定的获利／套牢配色。</p>
              </template>
              <template v-else>
                <div class="section-caption">显示在以下图表周期</div>
                <label class="period-all"><input type="checkbox" :checked="draftAppearance[selected].periods.length === PERIODS.length" @change="toggleAll" />所有周期</label>
                <div class="period-grid"><label v-for="period in PERIODS" :key="period.value"><input v-model="draftAppearance[selected].periods" type="checkbox" :value="period.value" />{{ period.label }}</label></div>
                <p class="settings-note">仅在勾选的周期显示此指标。</p>
              </template>
            </div>
          </div>
        </div>
        <footer class="settings-footer"><button class="reset-button" @click="reset">恢复默认</button><div><button @click="emit('close')">取消</button><button class="confirm-button" @click="save">确定</button></div></footer>
      </section>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { PERIODS } from '../types'
import {
  defaultAppearance, defaultParams, indicatorDefinitions, normalizeParams, paramRows, plotNames,
  suggestPeriod, variableParamCount, type IndicatorAppearances,
} from './indicatorSettings'
const props = defineProps<{ params: Record<string, number[]>; enabled: Record<string, boolean>; appearance: IndicatorAppearances; initialIndicator?: string }>()
const emit = defineEmits<{ close: []; save: [params: Record<string, number[]>, enabled: Record<string, boolean>, appearance: IndicatorAppearances] }>()
const draftParams = ref<Record<string, number[]>>(Object.fromEntries(
  indicatorDefinitions.map(item => [item.id, normalizeParams(item, props.params?.[item.id])]),
))
const draftEnabled = ref({ ...props.enabled })
const draftAppearance = ref<IndicatorAppearances>(JSON.parse(JSON.stringify(props.appearance)))
const selected = ref(props.initialIndicator || 'MA')
const tab = ref('inputs')
const tabs = { inputs: '输入', style: '样式', visibility: '可见性' }
const definition = computed(() => indicatorDefinitions.find(i => i.id === selected.value)!)
const rows = computed(() => paramRows(definition.value, draftParams.value[selected.value]))
const variableCount = computed(() => variableParamCount(definition.value, draftParams.value[selected.value]))
const plots = computed(() => plotNames(definition.value, draftParams.value[selected.value]))
const error = ref('')
const dialog = ref<HTMLElement>()
const previousFocus = document.activeElement as HTMLElement | null
onMounted(() => nextTick(() => dialog.value?.focus()))
onUnmounted(() => previousFocus?.focus())
function trapFocus(event: KeyboardEvent) {
  const items = dialog.value?.querySelectorAll<HTMLElement>('button, input, select')
  if (!items?.length) return
  const first = items[0], last = items[items.length - 1]
  if (event.shiftKey && (document.activeElement === first || document.activeElement === dialog.value)) { event.preventDefault(); last.focus() }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
}
function toggleAll(event: Event) { draftAppearance.value[selected.value].periods = (event.target as HTMLInputElement).checked ? PERIODS.map(p => p.value) : [] }
function addParam() {
  const def = definition.value, values = draftParams.value[selected.value]
  if (!def.variable || variableCount.value >= def.variable.max) return
  values.push(suggestPeriod(def, values))
  error.value = ''
}
function removeParam(index: number) {
  const def = definition.value, values = draftParams.value[selected.value]
  if (!def.variable || variableCount.value <= def.variable.min || index < def.params.length) return
  values.splice(index, 1)
  error.value = ''
}
function reset() {
  const def = definition.value
  draftParams.value[selected.value] = defaultParams(def)
  draftAppearance.value[selected.value] = defaultAppearance(def)
  error.value = ''
}
function save() {
  for (const item of indicatorDefinitions) {
    if (!item.params.length && !item.variable) continue
    const values = draftParams.value[item.id]
    const itemRows = paramRows(item, values)
    for (const row of itemRows) {
      const value = values?.[row.index]
      const range = row.integer ? `${row.min}–${row.max} 的整数` : `${row.min}–${row.max}`
      if (typeof value !== 'number' || !Number.isFinite(value) || value < row.min || value > row.max || (row.integer && !Number.isInteger(value))) {
        selected.value = item.id; tab.value = 'inputs'
        error.value = `${row.label} 需为 ${range}。`
        return
      }
    }
    if (item.variable) {
      const count = variableParamCount(item, values)
      if (count < item.variable.min || count > item.variable.max) {
        selected.value = item.id; tab.value = 'inputs'
        error.value = `请保留 ${item.variable.min}–${item.variable.max} 条周期。`
        return
      }
    }
  }
  if (draftParams.value.MACD[0] >= draftParams.value.MACD[1]) { selected.value = 'MACD'; tab.value = 'inputs'; error.value = '快线长度必须小于慢线长度。'; return }
  emit('save', draftParams.value, draftEnabled.value, draftAppearance.value)
}
</script>

<style scoped>
.settings-backdrop { position: fixed; inset: 0; z-index: 100; display: flex; align-items: center; justify-content: center; padding: 20px; background: #0008; }
.indicator-settings { width: 700px; max-width: 100%; max-height: calc(100dvh - 40px); display: flex; flex-direction: column; background: #1e222d; border: 1px solid #363a45; border-radius: 12px; box-shadow: 0 16px 64px #0009; color: #d1d4dc; outline: none; }
.settings-header { padding: 18px 24px; display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #363a45; }
h2 { margin: 0; font-size: 20px; font-weight: 600; }.icon-button { border: 0; background: transparent; font-size: 27px; padding: 0 5px; color: #b2b5be; }
.settings-layout { display: flex; min-height: 390px; overflow: auto; }.indicator-list { width: 174px; flex-shrink: 0; padding: 12px 0; border-right: 1px solid #363a45; }.list-heading { padding: 10px 20px 7px; color: #787b86; font-size: 11px; }.indicator-list button { display: flex; flex-wrap: wrap; align-items: center; width: 100%; padding: 10px 20px; border: 0; border-radius: 0; text-align: left; background: transparent; }.indicator-list button:hover { background: #2a2e39; }.indicator-list button.selected { background: #2962ff26; color: #82a7ff; }.indicator-code { font-weight: 600; font-size: 13px; }.indicator-list small { width: 100%; margin-top: 4px; color: #9598a1; font-size: 11px; }.enabled-dot { width: 5px; height: 5px; border-radius: 50%; background: #50535e; margin-left: auto; }.enabled-dot.enabled { background: #26a69a; }
.settings-detail { flex: 1; min-width: 0; }.detail-title { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 22px 24px 18px; }h3 { font-size: 18px; margin: 0 0 5px; }.detail-title span { font-size: 12px; color: #9598a1; }.enable-control { display: flex; align-items: center; gap: 6px; white-space: nowrap; font-size: 12px; }.settings-tabs { display: flex; gap: 26px; padding: 0 24px; border-bottom: 1px solid #363a45; }.settings-tabs button { padding: 10px 0 12px; background: transparent; border: 0; border-bottom: 2px solid transparent; border-radius: 0; color: #9598a1; font-size: 13px; }.settings-tabs button.current { border-bottom-color: #2962ff; color: #82a7ff; }.settings-content { padding: 22px 24px; }.section-caption { margin-bottom: 16px; color: #787b86; font-size: 11px; }.caption-note { color: #82a7ff; }.field-row { display: flex; align-items: center; justify-content: space-between; gap: 20px; margin-bottom: 16px; min-height: 32px; }.field-row > input, select, .param-control input { width: 130px; height: 34px; border: 1px solid #434651; border-radius: 4px; padding: 0 10px; background: #1e222d; color: #d1d4dc; font-size: 13px; box-sizing: border-box; }.param-control { display: flex; align-items: center; gap: 8px; }.param-control input { width: 102px; }.param-remove { display: grid; place-items: center; width: 26px; height: 26px; padding: 0; border: 1px solid #434651; border-radius: 4px; background: transparent; color: #b2b5be; font-size: 15px; line-height: 1; }.param-remove:hover:not(:disabled) { border-color: #f77c80; color: #f77c80; }.param-remove:disabled { opacity: .3; cursor: default; }.param-add { margin: -4px 0 16px; padding: 7px 14px; border: 1px dashed #434651; border-radius: 4px; background: transparent; color: #82a7ff; font-size: 12px; }.param-add:hover { border-color: #2962ff; background: #2962ff12; }.field-row input:focus, select:focus { outline: 1px solid #2962ff; border-color: #2962ff; }.color-control { width: 130px; display: flex; gap: 14px; align-items: center; }.color-control input { width: 36px; height: 30px; padding: 3px; background: transparent; border: 1px solid #434651; border-radius: 4px; }.color-control span { width: 65px; }.period-all, .period-grid label { display: flex; align-items: center; gap: 8px; }.period-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin: 22px 0; }.settings-note { color: #9598a1; font-size: 12px; line-height: 1.8; }.settings-error { color: #f77c80; font-size: 12px; }.settings-footer { display: flex; justify-content: space-between; border-top: 1px solid #363a45; padding: 16px 24px; gap: 12px; }.settings-footer div { display: flex; gap: 10px; }.settings-footer button { padding: 8px 18px; background: transparent; border-color: #434651; font-size: 13px; }.settings-footer .reset-button { border-color: transparent; color: #9598a1; padding-left: 0; }.settings-footer .confirm-button { background: #2962ff; color: white; border-color: #2962ff; }button:focus-visible { outline: 2px solid #82a7ff; outline-offset: -2px; }input[type=checkbox] { width: 15px; height: 15px; accent-color: #2962ff; }
@media (max-width: 600px) { .settings-backdrop { padding: 8px; }.indicator-list { width: 105px; }.indicator-list button { padding: 10px; }.indicator-list small { display: none; }.detail-title { flex-wrap: wrap; }.detail-title, .settings-content { padding: 16px; }.settings-tabs { padding: 0 16px; gap: 20px; }.field-row { gap: 8px; }.field-row > input, select, .color-control, .param-control { width: 95px; }.param-control input { width: 67px; }.settings-footer { padding: 12px 16px; } }
</style>
