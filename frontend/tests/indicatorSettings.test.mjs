import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import ts from 'typescript'

const compile = url => ts.transpileModule(
  fs.readFileSync(url, 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } },
).outputText
const dataUrl = source => 'data:text/javascript;base64,' + Buffer.from(source).toString('base64')

const typesURL = dataUrl(compile(new URL('../src/types.ts', import.meta.url)))
const settingsURL = dataUrl(
  compile(new URL('../src/components/indicatorSettings.ts', import.meta.url))
    .replace("from '../types'", `from '${typesURL}'`),
)

const {
  indicatorDefinitions, findDefinition, defaultParams, normalizeParams, paramRows,
  plotNames, plotCount, maxPlotCount, suggestPeriod, paletteColor, defaultAppearance,
} = await import(settingsURL)

test('definitions expose variable period specs for MA/VOL/RSI', () => {
  for (const id of ['MA', 'VOL', 'RSI']) {
    const def = findDefinition(id)
    assert.ok(def?.variable, `${id} should support variable periods`)
    assert.ok(def.variable.max > def.variable.defaults.length)
  }
  assert.equal(findDefinition('BOLL').variable, undefined)
  assert.equal(findDefinition('CHIPSDIST').variable, undefined)
})

test('normalizeParams fills defaults and keeps saved variable periods', () => {
  const ma = findDefinition('MA')
  assert.deepEqual(normalizeParams(ma), [5, 10, 30, 60])
  assert.deepEqual(normalizeParams(ma, [7, 21, 55, 144, 233, 377, 610, 987]), [7, 21, 55, 144, 233, 377, 610, 987])
  // 超过上限截断
  assert.equal(normalizeParams(ma, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]).length, ma.variable.max)
  // 低于下限补齐
  assert.equal(normalizeParams(ma, [8]).length, ma.variable.min)
  // 超出范围收敛到边界, 非数字回退默认值
  assert.deepEqual(normalizeParams(ma, [0, -3, 1.5, Number.NaN]), [1, 1, 2, 60])
})

test('fixed params keep bounds and decimals', () => {
  const boll = findDefinition('BOLL')
  assert.deepEqual(normalizeParams(boll, [30, 2.5]), [30, 2.5])
  assert.deepEqual(normalizeParams(boll, [0, -1]), [1, 0.1])
  const macd = findDefinition('MACD')
  assert.deepEqual(normalizeParams(macd, [8, 21, 5]), [8, 21, 5])
  assert.equal(normalizeParams(macd, [12.7, 30, 9])[0], 13)
})

test('paramRows indexes align with params array', () => {
  const ma = findDefinition('MA')
  const values = normalizeParams(ma, [5, 10, 30, 60, 120])
  const rows = paramRows(ma, values)
  assert.deepEqual(rows.map(row => row.label), ['周期 1', '周期 2', '周期 3', '周期 4', '周期 5'])
  assert.deepEqual(rows.map(row => row.index), [0, 1, 2, 3, 4])
  assert.ok(rows.every(row => row.variable && row.integer && row.min === 1 && row.max === 1000))

  const macdRows = paramRows(findDefinition('MACD'), [12, 26, 9])
  assert.deepEqual(macdRows.map(row => row.index), [0, 1, 2])
  assert.ok(macdRows.every(row => !row.variable))
})

test('plot count and names follow variable period count', () => {
  const ma = findDefinition('MA')
  assert.equal(plotCount(ma, [5, 10, 30, 60]), 4)
  assert.equal(plotCount(ma, [5, 10, 30, 60, 120, 250]), 6)
  assert.deepEqual(plotNames(ma, [5, 10]), ['MA 1', 'MA 2'])
  assert.equal(maxPlotCount(ma), ma.variable.max)

  const vol = findDefinition('VOL')
  assert.deepEqual(plotNames(vol, [5, 10, 20]), ['均量线 1', '均量线 2', '均量线 3'])
  const boll = findDefinition('BOLL')
  assert.equal(plotCount(boll, [20, 2]), 3)
  assert.deepEqual(plotNames(boll, [20, 2]), ['中轨', '上轨', '下轨'])
})

test('defaultParams and suggestPeriod build valid additions', () => {
  assert.deepEqual(defaultParams(findDefinition('MA')), [5, 10, 30, 60])
  assert.deepEqual(defaultParams(findDefinition('RSI')), [6, 12, 24])
  assert.deepEqual(defaultParams(findDefinition('KDJ')), [9, 3, 3])
  const ma = findDefinition('MA')
  assert.equal(suggestPeriod(ma, [5, 10, 30, 60]), 120)
  assert.equal(suggestPeriod(ma, [900]), ma.variable.maxValue)
})

test('palette color has valid hex for every plotted line', () => {
  for (let i = 0; i < 20; i++) assert.match(paletteColor(i), /^#[0-9a-f]{6}$/i)
  assert.notEqual(paletteColor(0), paletteColor(8))
})

test('defaultAppearance covers max plot count of a definition', () => {
  const ma = findDefinition('MA')
  const appearance = defaultAppearance(ma)
  assert.equal(appearance.colors.length, maxPlotCount(ma))
  assert.equal(appearance.width, 1)
  assert.ok(appearance.periods.includes('1d'))
})
