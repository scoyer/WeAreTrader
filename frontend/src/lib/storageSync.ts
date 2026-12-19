/**
 * 本地记录持久化同步。
 *
 * 前端各处的读写仍走 localStorage(同步、零改造), 这里做一层"镜像":
 * 1. 启动时 GET /api/config, 用服务端记录(位于 ~/.cache/wearetrader/config.db)覆盖本地,
 *    服务端没有、本地有的键则上传补齐 —— 于是清浏览器缓存/换浏览器也能拿到同一份记录;
 * 2. 运行时拦截 localStorage 对 `wat.*` 的写入, 防抖批量 PUT 回后端;
 * 3. 页面隐藏/卸载时用 keepalive 再冲一次, 避免刚改就关页面丢记录。
 *
 * 冲突策略: 单用户单设备, 以服务端为准(last-write-wins, 按 key 粒度)。
 */

const API = '/api/config'
const PREFIX = 'wat.'
const FLUSH_DELAY = 300
const RETRY_MAX = 30000
const HYDRATE_TIMEOUT = 2000

type Value = string | null

let patched = false
let hydrating = false
let flushing = false
let timer: ReturnType<typeof setTimeout> | null = null
let retryDelay = 0
const pending = new Map<string, Value>()

function storage(): Storage | null {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage
  } catch {
    return null
  }
}

function managed(key: string): boolean {
  return key.startsWith(PREFIX)
}

function schedule(delay = FLUSH_DELAY) {
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => {
    timer = null
    void flush()
  }, delay)
}

function enqueue(key: string, value: Value) {
  if (hydrating) return
  pending.set(key, value)
  retryDelay = 0
  schedule()
}

async function flush(): Promise<void> {
  if (flushing || pending.size === 0) return
  const entries = [...pending.entries()]
  pending.clear()
  const items: Record<string, Value> = {}
  for (const [key, value] of entries) items[key] = value

  flushing = true
  try {
    const res = await fetch(API, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items }),
    })
    if (!res.ok) throw new Error(`config PUT ${res.status}`)
    retryDelay = 0
  } catch {
    // 后端未起/网络抖动: 保留改动并退避重试, 不丢内存里的待写内容
    for (const [key, value] of entries) if (!pending.has(key)) pending.set(key, value)
    retryDelay = retryDelay ? Math.min(retryDelay * 2, RETRY_MAX) : 1000
    schedule(retryDelay)
  } finally {
    flushing = false
  }
}

/** 立即冲一次(页面卸载/测试用), keepalive 保证请求不被中断。 */
function flushKeepalive() {
  if (timer) {
    clearTimeout(timer)
    timer = null
  }
  if (pending.size === 0) return
  const items: Record<string, Value> = {}
  for (const [key, value] of pending) items[key] = value
  pending.clear()
  try {
    void fetch(API, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items }),
      keepalive: true,
    })
  } catch {
    /* 页面已卸载, 忽略 */
  }
}

function patchStorage() {
  const ls = storage()
  if (patched || !ls) return
  patched = true

  const rawSet = Storage.prototype.setItem
  const rawRemove = Storage.prototype.removeItem

  Storage.prototype.setItem = function (key: string, value: string) {
    rawSet.call(this, key, value)
    if (this === ls && managed(key)) enqueue(key, String(value))
  }
  Storage.prototype.removeItem = function (key: string) {
    rawRemove.call(this, key)
    if (this === ls && managed(key)) enqueue(key, null)
  }
}

async function hydrate() {
  const ls = storage()
  if (!ls) return
  let items: Record<string, unknown> = {}
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), HYDRATE_TIMEOUT)
  try {
    const res = await fetch(API, { cache: 'no-store', signal: controller.signal })
    if (!res.ok) return
    const body = (await res.json()) as { items?: Record<string, unknown> }
    items = body.items ?? {}
  } catch {
    return // 后端不可用: 保持 localStorage 现状, 等运行期写入时再同步
  } finally {
    clearTimeout(timeout)
  }

  hydrating = true
  try {
    for (const [key, value] of Object.entries(items)) {
      if (!managed(key) || typeof value !== 'string') continue
      if (ls.getItem(key) === value) continue
      Storage.prototype.setItem.call(ls, key, value) // 服务端为准
    }
    // 本地独有(或服务端缺)的键推回服务端
    const localKeys: string[] = []
    for (let i = 0; i < ls.length; i++) {
      const key = ls.key(i)
      if (key && managed(key) && !(key in items)) localKeys.push(key)
    }
    for (const key of localKeys) {
      const value = ls.getItem(key)
      if (value !== null) pending.set(key, value)
    }
  } finally {
    hydrating = false
  }
  if (pending.size > 0) schedule(0)
}

let started: Promise<void> | null = null

/** 在 createApp().mount() 之前 await, 保证各组件读到的都是最新记录。 */
export function initStorageSync(): Promise<void> {
  if (!started) {
    patchStorage()
    if (typeof window !== 'undefined') {
      window.addEventListener('pagehide', flushKeepalive)
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') flushKeepalive()
      })
    }
    started = hydrate()
  }
  return started
}

/** 供调试/测试观察: 待写入条数。 */
export function pendingCount(): number {
  return pending.size
}
