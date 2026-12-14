import type { Attraction } from '@/types'
import { findTripPhoto, type TripPhoto } from '@/content/tripPhotos'

export type SpotPhotoChoice = { url: string; kind: 'amap' | 'licensed' | 'legacy'; credit?: TripPhoto }
export function spotPhotoChoices(spot: Attraction, city: string, legacyUrl = ''): SpotPhotoChoice[] {
  const valid = new Set<string>()
  const entries = spot.amap_photos?.length ? spot.amap_photos : spot.amap_photo ? [spot.amap_photo] : []
  if (spot.location_verified === true) for (const photo of entries) {
    if (!photo || photo.city !== city || photo.place_name !== spot.name) continue
    try {
      const url = new URL(photo.url)
      if (url.protocol === 'https:' && !url.username && !url.password && !url.port &&
          /\.(autonavi|amap)\.com$/.test(url.hostname) && url.pathname !== '/') valid.add(url.href)
    } catch { /* Ignore malformed provider records. */ }
    if (valid.size === 3) break
  }
  if (valid.size) return Array.from(valid, url => ({ url, kind: 'amap' }))
  const credit = findTripPhoto(city, spot.name)
  if (credit) return [{ url: credit.src, kind: 'licensed', credit }]
  return legacyUrl ? [{ url: legacyUrl, kind: 'legacy' }] : []
}
