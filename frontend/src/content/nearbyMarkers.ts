import type { MapPlace, NearbyKind } from '@/types'

export type NearbyResults = { kind: NearbyKind; items: MapPlace[] }

export const nearbyMarkers = {
  transit: {
    label: '公交地铁', ink: '#245d92', fill: '#e8f5ff',
    path: 'M6 19v2m12-2v2M5 11h14M8 15h.01m8 0h.01M8 4h8a3 3 0 0 1 3 3v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a3 3 0 0 1 3-3Z',
  },
  parking: {
    label: '停车场', ink: '#57467e', fill: '#f2edff',
    path: 'M8 19V5h5a4 4 0 0 1 0 8H8',
  },
  food: {
    label: '餐饮', ink: '#995320', fill: '#fff2df',
    path: 'M4 4v5a3 3 0 0 0 6 0V4M7 4v16m12-16c-3 2-4 5-4 9h4m0-9v16',
  },
} as const

export function hasNearbyPosition(place: MapPlace) {
  const p = place.location
  return !!p && Number.isFinite(p.longitude) && Number.isFinite(p.latitude)
    && Math.abs(p.longitude) <= 180 && Math.abs(p.latitude) <= 90 && (p.longitude !== 0 || p.latitude !== 0)
}
