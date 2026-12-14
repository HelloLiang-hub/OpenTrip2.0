import type { Location, RouteLeg } from '@/types'

export function amapTravelMode(preference: string): RouteLeg['mode'] {
  if (/公交|地铁|公共交通|transit|subway|train/i.test(preference)) return 'transit'
  if (/步行|徒步|walk|徒歩/i.test(preference)) return 'walking'
  return /驾|车|drive|car|taxi/i.test(preference) ? 'driving' : 'transit'
}

export function amapDirections(from: Location, to: Location, mode: RouteLeg['mode']) {
  if (from.longitude === to.longitude && from.latitude === to.latitude) return ''
  const url = new URL('https://uri.amap.com/navigation')
  url.searchParams.set('from', `${from.longitude},${from.latitude}`)
  url.searchParams.set('to', `${to.longitude},${to.latitude}`)
  url.searchParams.set('mode', { walking: 'walk', driving: 'car', transit: 'bus' }[mode])
  url.searchParams.set('src', 'OpenTrip')
  url.searchParams.set('callnative', '1')
  return url.toString()
}
