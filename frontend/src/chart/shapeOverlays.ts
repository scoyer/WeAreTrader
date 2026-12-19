import { registerOverlay } from 'klinecharts'

/**
 * klinecharts 9.8.12 的内置 overlay 列表不包含 rect/circle/arc
 * (源码里存在残缺定义但从未注册, createOverlay({name:'rect'}) 会直接失败)。
 * 这里注册完整可交互绘制的版本: totalStep 定义点击步数,
 * createPointFigures 把 (时间戳,价格) 锚点转成画布图形。
 */

// 半透明填充样式, 与终端主题一致
const FILL = 'rgba(76, 141, 255, 0.10)'
const STROKE = '#4c8dff'

registerOverlay({
  name: 'rect',
  totalStep: 3, // 两次点击: 对角线两端
  needDefaultPointFigure: true,
  needDefaultXAxisFigure: true,
  needDefaultYAxisFigure: true,
  createPointFigures: ({ coordinates }) => {
    if (coordinates.length < 2) return []
    const [p1, p2] = coordinates
    return [
      {
        type: 'rect',
        attrs: {
          x: Math.min(p1.x, p2.x),
          y: Math.min(p1.y, p2.y),
          width: Math.abs(p2.x - p1.x),
          height: Math.abs(p2.y - p1.y),
        },
        styles: { style: 'stroke_fill', color: FILL, borderColor: STROKE, borderSize: 1 },
      },
    ]
  },
})

registerOverlay({
  name: 'circle',
  totalStep: 3, // 两次点击: 圆心 + 半径点
  needDefaultPointFigure: true,
  needDefaultXAxisFigure: true,
  needDefaultYAxisFigure: true,
  createPointFigures: ({ coordinates }) => {
    if (coordinates.length < 2) return []
    const [c, p] = coordinates
    return [
      {
        type: 'circle',
        attrs: { x: c.x, y: c.y, r: Math.hypot(p.x - c.x, p.y - c.y) },
        styles: { style: 'stroke_fill', color: FILL, borderColor: STROKE, borderSize: 1 },
      },
    ]
  },
})

registerOverlay({
  name: 'arc',
  totalStep: 3, // 两次点击: 直径两端, 向上拱的半圆弧
  needDefaultPointFigure: true,
  needDefaultXAxisFigure: true,
  needDefaultYAxisFigure: true,
  createPointFigures: ({ coordinates }) => {
    if (coordinates.length < 2) return []
    const [p1, p2] = coordinates
    return [
      {
        type: 'arc',
        attrs: {
          x: (p1.x + p2.x) / 2,
          y: (p1.y + p2.y) / 2,
          r: Math.hypot(p2.x - p1.x, p2.y - p1.y) / 2,
          startAngle: Math.PI,
          endAngle: 0,
        },
        styles: { style: 'solid', color: STROKE, size: 1 },
      },
    ]
  },
})
