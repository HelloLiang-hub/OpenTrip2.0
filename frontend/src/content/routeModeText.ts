import type { RouteLeg } from '@/types'

const modeNames = { transit: '公交 / 地铁', walking: '步行', driving: '驾车' }

export function routeModeText(leg: RouteLeg): string {
  if (leg.taxi_reason === 'faster') return '建议打车'
  if (leg.taxi_reason === 'transit_unavailable') return '打车备选'
  if (leg.requested_mode === 'transit' && leg.mode === 'driving') return '驾车备选'
  return modeNames[leg.mode] || '路线'
}

/** 只在建议打车的已核验路段展示出租车估价，不当作下单价。 */
export function taxiEstimateText(leg: RouteLeg): string {
  const n = leg.taxi_estimate_cny
  if (!leg.taxi_reason || leg.status !== 'verified' || typeof n !== 'number' || !Number.isFinite(n) || n <= 0) return ''
  return '出租车估价 ¥' + n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
}
