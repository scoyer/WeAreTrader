import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import ts from 'typescript'
import { createRenderer, ref, nextTick } from 'vue'

const require = createRequire(import.meta.url)
const vueURL = pathToFileURL(require.resolve('vue/dist/vue.runtime.esm-bundler.js')).href
const source = fs.readFileSync(new URL('../src/chart/useBarReplay.ts', import.meta.url), 'utf8')
const intradaySource = fs.readFileSync(new URL('../src/chart/intradayReplay.ts', import.meta.url), 'utf8')
const compile = source => ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText
const intradayURL = 'data:text/javascript;base64,' + Buffer.from(compile(intradaySource)).toString('base64')
const compiled = compile(source).replace("from 'vue'", `from '${vueURL}'`).replace("from './intradayReplay'", `from '${intradayURL}'`)
const { useBarReplay } = await import('data:text/javascript;base64,' + Buffer.from(compiled).toString('base64'))
const { intradaySession } = await import(intradayURL)

const renderer = createRenderer({
  createComment: () => ({}), createText: () => ({}), createElement: () => ({}),
  insert() {}, remove() {}, setText() {}, setElementText() {}, patchProp() {},
  parentNode: () => null, nextSibling: () => null,
})
function harness(t) {
  const timers = new Map(), stored = new Map()
  let sequence = 0, replay
  const originalClear = globalThis.clearTimeout
  globalThis.window = { setTimeout(fn, delay) { const id = ++sequence; timers.set(id, { fn: () => { timers.delete(id); return fn() }, delay }); return id } }
  globalThis.clearTimeout = id => timers.delete(id)
  globalThis.localStorage = { getItem: key => stored.get(key) ?? null, setItem: (key, value) => stored.set(key, value) }
  const bars = ref(Array.from({ length: 5 }, (_, index) => ({ timestamp: index * 1000, open: index, close: index + 1, high: index + 2, low: index, volume: 100 })))
  const app = renderer.createApp({ setup() { replay = useBarReplay(bars); return () => null } })
  app.mount({})
  t.after(() => { app.unmount(); globalThis.clearTimeout = originalClear; delete globalThis.window; delete globalThis.localStorage })
  return { replay, bars, timers, stored, unmount: () => app.unmount() }
}

test('selection freezes the loaded history and cuts future bars', t => {
  const { replay, bars } = harness(t)
  replay.start(); replay.select(1)
  assert.equal(replay.visibleBars.value.length, 2)
  bars.value = [...bars.value, { ...bars.value.at(-1), timestamp: 6000 }]
  assert.equal(replay.history.value.length, 5)
  assert.equal(replay.visibleBars.value.length, 2)
  replay.stop()
  assert.equal(replay.visibleBars.value.length, 6)
})

test('invalid selection, step, finish and stop respect boundaries', t => {
  const { replay, timers } = harness(t)
  replay.start(); replay.select(-1)
  assert.equal(replay.selecting.value, true)
  replay.play(); assert.equal(timers.size, 0)
  replay.select(3); replay.play()
  assert.equal(replay.playing.value, true)
  timers.values().next().value.fn()
  assert.equal(replay.count.value, 5)
  assert.equal(replay.playing.value, false)
  assert.equal(timers.size, 0)
  replay.step(); assert.equal(replay.count.value, 5)
  replay.stop(); assert.equal(replay.history.value.length, 0)
})

test('changing speed replaces the timer and reselection pauses it', async t => {
  const { replay, timers, stored } = harness(t)
  replay.start(); replay.select(0); replay.play()
  assert.equal(timers.values().next().value.delay, 1000)
  replay.speed.value = 5; await nextTick()
  assert.equal(timers.size, 1)
  assert.equal(timers.values().next().value.delay, 200)
  assert.equal(stored.get('wat.replaySpeed'), '5')
  replay.choose(); assert.equal(timers.size, 0)
  assert.equal(replay.selecting.value, true)
})

test('unmount cancels playback', t => {
  const { replay, timers, unmount } = harness(t)
  replay.start(); replay.select(0); replay.play()
  unmount(); assert.equal(timers.size, 0)
})


test('custom speeds include very slow and fast playback and reject invalid values', async t => {
  const { replay, timers } = harness(t)
  replay.start(); replay.select(0); replay.speed.value = 0.01; await nextTick(); replay.play()
  assert.equal(timers.values().next().value.delay, 100000)
  replay.speed.value = 100; await nextTick()
  assert.equal(timers.values().next().value.delay, 30)
  replay.speed.value = 0; await nextTick()
  assert.equal(replay.speed.value, 100)
  replay.speed.value = NaN; await nextTick()
  assert.equal(replay.speed.value, 100)
})

test('minute aggregation exposes only revealed minutes and completes one daily candle', t => {
  const { replay } = harness(t)
  replay.start(); replay.select(0)
  const minutes = [
    { timestamp: 1100, open: 5, close: 6, high: 7, low: 4, volume: 20 },
    { timestamp: 1200, open: 6, close: 10, high: 12, low: 5, volume: 30 },
  ]
  replay.setDetail(minutes); replay.stepDetail()
  assert.equal(replay.count.value, 1)
  assert.equal(replay.visibleBars.value.length, 2)
  assert.equal(replay.visibleBars.value.at(-1).high, 7)
  assert.equal(replay.visibleBars.value.at(-1).volume, 20)
  replay.stepDetail()
  assert.equal(replay.count.value, 2)
  assert.equal(replay.visibleBars.value.length, 2)
  assert.equal(replay.visibleBars.value.at(-1).high, 12)
  assert.equal(replay.visibleBars.value.at(-1).volume, 50)
  assert.equal(replay.partial.value, false)
})

test('intraday replay refuses missing minutes and inconsistent price bases', () => {
  const dayStart = Date.parse('2026-11-27T00:00:00+08:00')
  const timestamps = [...Array.from({ length: 120 }, (_, i) => dayStart + (9 * 60 + 31 + i) * 60000), ...Array.from({ length: 120 }, (_, i) => dayStart + (13 * 60 + 1 + i) * 60000)]
  const minutes = timestamps.map((timestamp, i) => ({ timestamp, open: 10 + i / 100, close: 10 + (i + 1) / 100, high: 10.02 + (i + 1) / 100, low: 9.99 + i / 100, volume: 100 }))
  const day = { timestamp: dayStart, open: 10, close: 12.4, high: 12.42, low: 9.99, volume: 24000 }
  assert.equal(intradaySession(day, minutes, 1).length, 240)
  assert.throws(() => intradaySession(day, minutes.slice(1), 1), /缺少完整/)
  assert.throws(() => intradaySession({ ...day, close: 20 }, minutes, 1), /口径不一致/)
})

test('candle wicks stay unchanged between real fragment advances', t => {
  const { replay, timers } = harness(t)
  replay.start(); replay.select(0)
  replay.setDetail([
    { timestamp: 1100, open: 10, close: 10.1, high: 10.2, low: 9.9, volume: 20 },
    { timestamp: 1200, open: 10.1, close: 10.5, high: 11, low: 9.8, volume: 30 },
    { timestamp: 1300, open: 10.5, close: 10.3, high: 10.6, low: 10.2, volume: 10 },
  ])
  replay.setAdvance(replay.stepDetail)
  replay.stepDetail()
  const first = { ...replay.visibleBars.value.at(-1) }
  assert.equal(first.high, 10.2)
  assert.equal(first.low, 9.9)
  replay.play()
  assert.deepEqual(replay.visibleBars.value.at(-1), first)
  assert.equal(timers.size, 1)
  timers.values().next().value.fn()
  assert.equal(replay.visibleBars.value.at(-1).high, 11)
  assert.equal(replay.visibleBars.value.at(-1).low, 9.8)
  const second = { ...replay.visibleBars.value.at(-1) }
  replay.pause()
  assert.deepEqual(replay.visibleBars.value.at(-1), second)
  assert.equal(timers.size, 0)
})


test('daily speed batches real minute candles at frame cadence', async t => {
  const { replay, timers } = harness(t)
  replay.start(); replay.select(0)
  replay.setDetail(Array.from({ length: 240 }, (_, i) => ({ timestamp: 1000 + i, open: 10, close: 10 + i / 100, high: 10.1 + i / 100, low: 9.9, volume: 100 })))
  replay.setCadence(() => 240)
  replay.setAdvance(amount => { for (let i = 0; i < amount; i++) replay.stepDetail() })
  replay.play()
  assert.equal(timers.values().next().value.delay, 25)
  timers.values().next().value.fn()
  assert.equal(replay.detailCount.value, 6)
  assert.equal(replay.visibleBars.value.at(-1).high, 10.15)
  for (let i = 0; i < 8; i++) await Promise.resolve()
  assert.equal(timers.size, 1)
  replay.pause()
  await replay.advanceOnce()
  assert.equal(replay.detailCount.value, 7, 'manual step consumes one minute, not a playback batch')
})

test('playback waits for rendering and never catches up after a stalled frame', async t => {
  const { replay, timers } = harness(t)
  let release
  replay.start(); replay.select(0)
  replay.setSettled(() => new Promise(resolve => { release = resolve }))
  replay.play()
  timers.values().next().value.fn()
  for (let i = 0; i < 4; i++) await Promise.resolve()
  assert.equal(replay.count.value, 2)
  assert.equal(replay.processing.value, true)
  assert.equal(timers.size, 0, 'there is no timer while indicators/rendering are pending')
  release()
  for (let i = 0; i < 8; i++) await Promise.resolve()
  assert.equal(replay.count.value, 2, 'render completion does not skip historical candles')
  assert.equal(timers.values().next().value.delay, 1000)
  replay.pause()
})


test('intraday selection starts before the selected daily candle, without revealing its wick', t => {
  const { replay } = harness(t)
  replay.start(); replay.select(2, false)
  assert.equal(replay.count.value, 2)
  assert.equal(replay.visibleBars.value.at(-1).timestamp, 1000)
  assert.equal(replay.replayTimestamp.value, 2000)
  replay.select(0, false)
  assert.equal(replay.visibleBars.value.length, 0)
  assert.equal(replay.atEnd.value, false)
})
