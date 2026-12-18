import type { DayPlan } from '@/types'

// 与后端抵达路线保持一致：同一酒店不重复加入中途站。
export function arrivalViaHotel(day: DayPlan) {
  const hotel = day.hotel
  const start = day.start_anchor
  if (day.arrival_onward !== 'hotel_first' || !start || !hotel?.location || start.poi_id === hotel.poi_id ||
    (start.location.longitude === hotel.location.longitude && start.location.latitude === hotel.location.latitude)) return undefined
  return hotel
}

export const arrivalPeriodText = { morning: '上午', afternoon: '下午', evening: '晚上' } as const
