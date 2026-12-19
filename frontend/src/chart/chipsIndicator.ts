import { registerIndicator } from 'klinecharts'

import type { ChipsData } from '../types'

/**
 * 筹码分布指标: 以自定义 draw 在主图右侧绘制横向筹码条。
 * 数据由后端 /api/chips 计算(换手率衰减模型), 通过 extendData 注入。
 * 红色=获利筹码(成本不高于现价), 绿色=套牢筹码, 黄色虚线=平均成本。
 */

const PROFIT_COLOR = 'rgba(246, 70, 93, 0.42)'
const TRAPPED_COLOR = 'rgba(46, 189, 133, 0.42)'
const AVG_COLOR = '#f0b90b'
const TEXT_COLOR = '#8b949e'

registerIndicator({
  name: 'CHIPSDIST',
  shortName: '筹码分布',
  calc: () => [],
  draw: ({ ctx, bounding, indicator, yAxis, kLineDataList }) => {
    const chips = indicator.extendData as ChipsData | undefined
    if (!chips || !chips.prices?.length || chips.prices.length < 2 || !kLineDataList.length) {
      return false
    }
    const width = bounding.width
    const rightX = width - 72 // 避开右侧价格轴
    const maxBarW = width * 0.2
    const step = chips.prices[1] - chips.prices[0]
    const maxW = Math.max(...chips.weights)
    if (maxW <= 0) return false
    const cur = chips.current_price

    for (let i = 0; i < chips.prices.length; i++) {
      const w = (chips.weights[i] / maxW) * maxBarW
      if (w < 0.5) continue
      const yTop = yAxis.convertToPixel(chips.prices[i] + step / 2)
      const yBot = yAxis.convertToPixel(chips.prices[i] - step / 2)
      const h = Math.max(1, yBot - yTop - 0.5)
      if (yBot < 0 || yTop > bounding.height) continue
      ctx.fillStyle = chips.prices[i] - step / 2 <= cur ? PROFIT_COLOR : TRAPPED_COLOR
      ctx.fillRect(rightX - w, yTop, w, h)
    }

    // 平均成本虚线
    const yAvg = yAxis.convertToPixel(chips.avg_cost)
    if (yAvg >= 0 && yAvg <= bounding.height) {
      ctx.strokeStyle = AVG_COLOR
      ctx.lineWidth = 1
      ctx.setLineDash([4, 3])
      ctx.beginPath()
      ctx.moveTo(width * 0.3, yAvg)
      ctx.lineTo(rightX, yAvg)
      ctx.stroke()
      ctx.setLineDash([])
    }

    // 统计图例(右上角)
    ctx.font = '11px -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif'
    ctx.textAlign = 'right'
    ctx.fillStyle = TEXT_COLOR
    const pct = (chips.profit_ratio * 100).toFixed(1)
    ctx.fillText(`筹码 获利${pct}% 均价${chips.avg_cost.toFixed(2)}`, rightX - 4, 16)
    ctx.fillText(
      `90%成本 ${chips.range90[0].toFixed(2)}~${chips.range90[1].toFixed(2)} · ${chips.bars_used}日`,
      rightX - 4,
      32,
    )
    return false
  },
})
