import { computed, onUnmounted, ref, watch, type Ref } from 'vue'
import { aggregateIntraday } from './intradayReplay'
import type { Bar } from '../types'

export const REPLAY_SPEEDS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5, 10, 20, 30, 50, 100]
export const MIN_REPLAY_SPEED = 0.01
export const MAX_REPLAY_SPEED = 100
function validSpeed(value: number) { return Number.isFinite(value) && value >= MIN_REPLAY_SPEED && value <= MAX_REPLAY_SPEED }

export function useBarReplay(bars: Ref<Bar[]>) {
  const active = ref(false), selecting = ref(false), playing = ref(false)
  const history = ref<Bar[]>([]), count = ref(0)
  const detailBars = ref<Bar[]>([]), detailCount = ref(0)
  const cursorTime = ref<number>()
  const partial = computed(() => detailCount.value > 0)
  const replayTimestamp = computed(() => cursorTime.value ?? history.value[count.value - 1]?.timestamp)
  function clearDetail() { detailBars.value = []; detailCount.value = 0; cursorTime.value = history.value[count.value - 1]?.timestamp }
  function setDetail(bars: Bar[]) { clearDetail(); detailBars.value = bars }
  function stepDetail() {
    if (!active.value || selecting.value || !detailBars.value.length || atEnd.value) return
    detailCount.value += 1
    const time = detailBars.value[detailCount.value - 1].timestamp
    cursorTime.value = time
    if (detailCount.value === detailBars.value.length) {
      const completed = aggregateIntraday(history.value[count.value].timestamp, detailBars.value)
      history.value = history.value.map((bar, index) => index === count.value ? completed : bar)
      count.value += 1; clearDetail(); cursorTime.value = time
      if (atEnd.value) pause()
    }
  }
  const stored = Number(localStorage.getItem('wat.replaySpeed'))
  const speed = ref(validSpeed(stored) ? stored : 1)
  const visibleBars = computed(() => {
    if (!active.value) return bars.value
    const complete = history.value.slice(0, count.value)
    return partial.value ? [...complete, aggregateIntraday(history.value[count.value].timestamp, detailBars.value.slice(0, detailCount.value))] : complete
  })
  const atEnd = computed(() => count.value >= history.value.length)
  let timer: number | undefined
  const processing = ref(false)
  let advance: (count: number) => void | Promise<void> = step
  let settled: () => void | Promise<void> = () => {}
  let cadence: () => number = () => 1
  function setAdvance(handler: (count: number) => void | Promise<void>) { advance = handler }
  function setSettled(handler: () => void | Promise<void>) { settled = handler }
  function setCadence(handler: () => number) { cadence = handler }
  function clearPlayback() { clearTimeout(timer); timer = undefined }
  function pause() { playing.value = false; clearPlayback() }
  function schedule() {
    clearPlayback()
    if (!playing.value || processing.value || !active.value || selecting.value || atEnd.value) return
    const rate = Math.min(2400, speed.value * cadence())
    const quantum = Math.max(1, Math.ceil(25 * rate / 1000))
    timer = window.setTimeout(() => { timer = undefined; void run(quantum) }, quantum * 1000 / rate)
  }
  async function run(amount: number) {
    if (processing.value || !active.value || selecting.value || atEnd.value) return
    processing.value = true
    try { await advance(amount); await settled() }
    catch { pause() }
    finally { processing.value = false; schedule() }
  }
  function advanceOnce() { return run(1) }
  function stop() { pause(); clearDetail(); active.value = false; selecting.value = false; history.value = []; count.value = 0; cursorTime.value = undefined }
  function start() {
    if (bars.value.length < 2) return
    pause(); clearDetail(); history.value = [...bars.value]; count.value = history.value.length
    cursorTime.value = history.value.at(-1)?.timestamp
    active.value = true; selecting.value = true
  }
  function select(index: number, includeSelected = true) {
    if (!active.value || !Number.isInteger(index) || index < 0 || index >= history.value.length) return
    pause(); clearDetail(); count.value = index + (includeSelected ? 1 : 0); cursorTime.value = history.value[index].timestamp; selecting.value = false
  }
  function choose() { pause(); clearDetail(); count.value = history.value.length; cursorTime.value = history.value.at(-1)?.timestamp; selecting.value = true }
  function step(amount = 1) {
    if (!active.value || selecting.value || atEnd.value) { pause(); return }
    count.value = Math.min(history.value.length, count.value + amount)
    cursorTime.value = history.value[count.value - 1]?.timestamp
    if (atEnd.value) pause()
  }
  function play() {
    if (playing.value) { pause(); return }
    if (!active.value || selecting.value || atEnd.value) return
    playing.value = true
    schedule()
  }
  watch(speed, (value, previous) => {
    if (!validSpeed(value)) { speed.value = validSpeed(previous) ? previous : 1; return }
    localStorage.setItem('wat.replaySpeed', String(speed.value))
    if (playing.value) schedule()
  })
  onUnmounted(pause)
  return { processing, setCadence, setSettled, advanceOnce, partial, replayTimestamp, detailBars, detailCount, setDetail, clearDetail, stepDetail, setAdvance, active, selecting, playing, history, count, speed, visibleBars, atEnd, start, stop, pause, choose, select, step, play }
}
