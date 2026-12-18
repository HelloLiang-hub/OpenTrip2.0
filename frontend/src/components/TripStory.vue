<script setup lang="ts">
import TravelIcon from '@/components/TravelIcon.vue'
import type { Attraction, DayPlan, Hotel } from '@/types'
import { computed, reactive, watch } from 'vue'
import MeituanBookingLink from '@/components/MeituanBookingLink.vue'
import SpotPhotoStack from '@/components/SpotPhotoStack.vue'
import SpotGuideText from '@/components/SpotGuideText.vue'
import { spotPhotoChoices } from '@/content/spotPhotoChoices'
import { arrivalViaHotel, arrivalPeriodText } from '@/content/arrivalRoute'
import { routeModeText, taxiEstimateText } from '@/content/routeModeText'
const props = defineProps<{ day: DayPlan; city?: string; mapLinkPrefix?: string; photos: (spot: Attraction, index: number, city: string)=>string }>()
const emit = defineEmits<{ map: [target: number | 'end', event: MouseEvent]; hotel: [item: {poi_id:string;name:string}, event:MouseEvent] }>()
const otherHotels = computed(() => (props.day.hotel_alternatives || [])
  .filter(hotel => hotel.poi_id && hotel.poi_id !== props.day.hotel?.poi_id).slice(0,2))
function pickHotel(hotel:Hotel,event:MouseEvent) {
  if (hotel.poi_id) emit('hotel',{poi_id:hotel.poi_id,name:hotel.name},event)
}
const stopLegs = computed(() => props.day.route_legs ?? [])
const startName = computed(() => props.day.custom_anchors ? props.day.start_anchor?.name
  : !props.day.is_transfer_day ? props.day.hotel?.name : undefined)
const endName = computed(() => props.day.custom_anchors ? props.day.end_anchor?.name : props.day.hotel?.name)
const legBetween = (origin: string | undefined, destination: string | undefined, position: number) => {
  if (!origin || !destination) return undefined
  const ordered = stopLegs.value[position]
  return ordered?.origin === origin && ordered.destination === destination ? ordered
    : stopLegs.value.find(leg => leg.origin === origin && leg.destination === destination)
}
const viaHotel = computed(() => props.day.attractions.length ? arrivalViaHotel(props.day) : undefined)
const morningLeg = computed(() => legBetween(startName.value,
  viaHotel.value?.name || props.day.attractions[0]?.name || (props.day.arrival_onward ? endName.value : undefined), 0))
const hotelToFirst = computed(() => legBetween(viaHotel.value?.name, props.day.attractions[0]?.name, 1))
const outboundLegs = computed(() => props.day.attractions.map((spot, index) =>
  legBetween(spot.name, props.day.attractions[index+1]?.name || endName.value, index + (startName.value ? 1 : 0))))
const minutes = (seconds: number) => Math.ceil(seconds / 60)
// 新行程用核验 POI 关联；旧行程的餐厅提示按原景点名称兼容显示。
const mealsBySpot = computed(() => props.day.attractions.map(spot => (props.day.food_hints || []).filter(hint =>
  hint.anchor_poi_id && spot.poi_id ? hint.anchor_poi_id === spot.poi_id : hint.near === spot.name)))
const unplacedMeals = computed(() => props.day.meals.filter(meal =>
  !props.day.attractions.some(s => (s.dining?.meal === '午餐' && meal.type === 'lunch') || (s.dining?.meal === '晚餐' && meal.type === 'dinner')) &&
  !(props.day.food_hints || []).some(h => (h.meal === '午餐' && meal.type === 'lunch') || (h.meal === '晚餐' && meal.type === 'dinner'))))

const missing = reactive(new Set<string>())
watch(() => props.day, () => missing.clear())
const cityName = () => props.city || props.day.city || ''
const galleries = computed(() => props.day.attractions.map((spot,index) =>
  spotPhotoChoices(spot, cityName(), props.photos(spot,index,cityName())).filter(item => !missing.has(item.url))
))
</script>

<template>
  <div v-if="day.hotel" class="ot-stay-row">
    <div class="ot-stay ot-hotel-summary">
      <span class="ot-hotel-kicker">{{ day.custom_anchors ? '住宿' : day.is_transfer_day ? '当晚住宿' : '起点与终点' }}</span>
      <div class="ot-hotel-heading">
        <b class="ot-hotel-name">{{ day.hotel.name }}</b>
        <MeituanBookingLink v-if="day.hotel.source === 'meituan'" :url="day.hotel.source_url" :hotel-name="day.hotel.name" />
      </div>
      <div class="ot-hotel-meta">
        <span v-if="day.hotel.source === 'meituan'">美团推荐，未预订</span>
        <span v-else-if="day.hotel.source === 'recommended'">推荐，未预订</span>
        <span v-if="day.hotel_status === 'unresolved_location'">地址待核对</span>
        <span v-if="day.hotel.rating">{{ day.hotel.source === 'meituan' ? '美团评分' : '高德评分' }} {{ day.hotel.rating }}</span>
        <span v-if="day.hotel.avg_spend_cny && day.hotel.avg_spend_cny > 0">高德人均消费参考 ¥{{ day.hotel.avg_spend_cny.toLocaleString('zh-CN') }}</span>
        <span v-if="day.hotel.source === 'meituan' && day.hotel.price_range">{{ day.hotel.price_range }}（参考）</span>
      </div>
      <small v-if="day.hotel_reason" class="ot-hotel-reason">{{ day.hotel_reason }}</small>
    </div>
    <details v-if="otherHotels.length" class="ot-other-hotels">
      <summary>其他推荐 <span>{{ otherHotels.length }}</span></summary>
      <ul>
        <li v-for="hotel in otherHotels" :key="hotel.poi_id!">
          <div class="ot-other-hotel-heading">
            <b>{{ hotel.name }}</b>
            <small>{{ [hotel.address,hotel.type,hotel.rating ? (hotel.source === 'meituan' ? '美团评分 ' : '高德评分 ') + hotel.rating : '',hotel.price_range ? hotel.price_range + '（参考）' : ''].filter(Boolean).join(' · ') }}</small>
          </div>
          <div class="ot-other-hotel-actions">
            <MeituanBookingLink v-if="hotel.source === 'meituan'" :url="hotel.source_url" :hotel-name="hotel.name" />
            <button type="button" class="ot-use-hotel" @click="pickHotel(hotel,$event)">用作住宿</button>
          </div>
        </li>
      </ul>
    </details>
  </div>
  <p v-else-if="!day.hotel && day.hotel_status && !day.custom_anchors" class="ot-stay">酒店待确认</p>
  <p v-if="day.arrival_onward" class="ot-stay">
    抵达<span v-if="day.arrival_time || day.arrival_period"> · {{ day.arrival_time || (day.arrival_period && arrivalPeriodText[day.arrival_period]) }}</span>
    <b v-if="day.start_anchor"> · {{ day.start_anchor.name }}</b>
    <span> · {{ day.arrival_onward === 'hotel_first' ? '先到住宿' : '直接去玩' }}</span>
    <template v-if="day.end_anchor"> · 当晚住宿：<b>{{ day.end_anchor.name }}</b></template>
  </p>
  <p v-else-if="day.custom_anchors && (day.start_anchor || day.end_anchor)" class="ot-stay">起点 · <b>{{ day.start_anchor?.name || day.attractions[0]?.name || '未设置' }}</b>　终点 · <b>{{ day.end_anchor?.name || day.attractions[day.attractions.length - 1]?.name || '未设置' }}</b></p>
  <div v-if="morningLeg" class="ot-x-transfer ot-morning-leg">
    <div><strong>{{ morningLeg.origin }} → {{ morningLeg.destination }}</strong>
      <span><TravelIcon :kind="morningLeg.mode" /> {{ routeModeText(morningLeg) }} · {{ morningLeg.status === 'verified' && morningLeg.duration_s != null ? '约 ' + minutes(morningLeg.duration_s) + ' 分钟' : '暂无已核验路线' }}</span>
      <span class="trip-fare" v-if="taxiEstimateText(morningLeg)" title="高德估算，非实时下单价">{{ taxiEstimateText(morningLeg) }}</span>
      <span v-if="morningLeg.schedule_conflict" class="ot-leg-caution">时间偏紧</span></div>
    <button type="button" class="ot-link ot-map-jump" :id="mapLinkPrefix && mapLinkPrefix+'-departure'" @click="emit('map', 0, $event)">查看路线</button>
  </div>
  <div v-if="hotelToFirst" class="ot-x-transfer ot-morning-leg">
    <div><strong>{{ hotelToFirst.origin }} → {{ hotelToFirst.destination }}</strong>
      <span>{{ routeModeText(hotelToFirst) }} · {{ hotelToFirst.status === 'verified' && hotelToFirst.duration_s != null
        ? '约 ' + minutes(hotelToFirst.duration_s) + ' 分钟' : '暂无已核验路线' }}</span></div>
    <button type="button" class="ot-link ot-map-jump" @click="emit('map', 0, $event)">查看路线</button>
  </div>
  <ol v-if="day.attractions.length" class="ot-x-story">
    <li v-for="(spot, index) in day.attractions" :key="index" class="ot-x-stop">
      <div class="ot-x-time"><span>第 {{ index + 1 }} 站</span><time v-if="spot.start_time">{{ spot.start_time }}</time></div>
      <div class="ot-x-storyBody">
        <article class="ot-x-spot" :class="{ 'ot-has-photo': galleries[index]?.length, 'ot-dining-stop': spot.dining }">
          <SpotPhotoStack v-if="galleries[index]?.length" :items="galleries[index]!" :place="spot.name"
            :approximate="spot.location_match === 'provider_first'" @unavailable="missing.add($event)" />
          <div class="ot-x-spotcopy">
            <div v-if="spot.visit_duration" class="ot-x-kicker">{{ spot.dining ? spot.dining.meal + ' · 用餐预留' : '建议停留' }} {{ spot.visit_duration }} 分钟</div>
            <h3>{{ spot.name }}</h3>
            <p v-if="spot.dining?.cuisine" class="ot-dining-detail">菜系 · {{ spot.dining.cuisine }}</p>
            <p v-if="spot.dining?.signature_dishes.length" class="ot-dining-detail">招牌参考 · {{ spot.dining.signature_dishes.join('、') }}</p>
            <a v-if="spot.dining?.list_year && spot.dining.list_url && /^https:\/\/(plat\.dianping\.com|www\.dianping\.com|www\.meituan\.com)\//.test(spot.dining.list_url)"
              class="ot-dining-list" :href="spot.dining.list_url" target="_blank" rel="noopener noreferrer">{{ spot.dining.list_year }} 大众点评必吃榜 ↗</a>
            <SpotGuideText v-if="spot.description" :key="spot.name" :text="spot.description" :place="spot.name" />
            <p v-if="spot.address" class="ot-spot-address">{{ spot.address }}</p>
            <p v-if="spot.reservation_required" class="ot-x-warn">预约提醒：{{ spot.reservation_tips || '请提前核实' }}</p>
          </div>
        </article>
        <slot v-if="!spot.dining" name="actions" :index="index" />
        <section v-if="mealsBySpot[index]?.length" class="ot-nearby-meals" aria-label="此景点附近用餐">
          <div v-for="meal in mealsBySpot[index]" :key="meal.meal + '-' + meal.poi_id" class="ot-nearby-meal">
            <p class="ot-meal-title"><span>{{ meal.meal }}建议</span><strong>{{ meal.name }}</strong></p>
            <p v-if="meal.cuisine || meal.signature_dishes?.length" class="ot-meal-specialty">
              <template v-if="meal.cuisine">{{ meal.cuisine }}</template>
              <template v-if="meal.signature_dishes?.length">{{ meal.cuisine ? ' · ' : '' }}招牌参考：{{ meal.signature_dishes.join('、') }}</template>
            </p>
            <p v-if="meal.address" class="ot-meal-address">{{ meal.address }}</p>
          </div>
        </section>
        <div v-for="leg in outboundLegs[index] ? [outboundLegs[index]!] : []" :key="index" class="ot-x-transfer">
          <div><strong>{{ leg.origin }} → {{ leg.destination }}</strong>
            <span><TravelIcon :kind="leg.mode" /> {{ routeModeText(leg) }} · {{ leg.status === 'verified' && leg.duration_s != null ? '约 ' + minutes(leg.duration_s) + ' 分钟' : '暂无已核验路线' }}</span>
            <span class="trip-fare" v-if="taxiEstimateText(leg)" title="高德估算，非实时下单价">{{ taxiEstimateText(leg) }}</span>
            <span v-if="leg.schedule_conflict" class="ot-leg-caution">时间偏紧</span></div>
          <button type="button" class="ot-link ot-map-jump" :id="mapLinkPrefix && mapLinkPrefix+'-leg-'+index"
            @click="emit('map', index+1 < day.attractions.length ? index+1 : 'end', $event)">查看路线</button>
        </div>
      </div>
    </li>
  </ol>
  <p v-else class="ot-x-empty-text">当天暂未安排景点。</p>
  <p v-if="unplacedMeals.length" class="ot-stay">其他用餐参考 · {{ unplacedMeals.map(m=>m.name).join(' · ') }}</p>
</template>

<style scoped>
.ot-hotel-summary{display:grid;gap:3px}
.ot-hotel-heading{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;min-width:0}
.ot-hotel-kicker{font-size:.76rem;font-weight:650;color:#426483;line-height:1.4}
.ot-hotel-name{display:block;min-width:0;padding-block:3px;color:#173f65;font-size:1rem;line-height:1.4;overflow-wrap:anywhere}
.ot-hotel-heading :deep(.ot-meituan-book){flex:none}
.ot-hotel-meta{display:flex;flex-wrap:wrap;gap:2px 0;color:#426483;font-size:.79rem}
.ot-hotel-meta span+span::before{content:'·';padding-inline:5px}
.ot-other-hotels{max-width:100%;color:#2d5774}
.ot-other-hotels summary{cursor:pointer;font-size:.84rem;font-weight:650;padding:.4rem 0}
.ot-other-hotels summary span{margin-inline-start:.25rem}
.ot-other-hotels ul{padding:0;margin:0 0 .5rem;list-style:none;background:#f3f8fc;border:1px solid #dbe8f0;border-radius:10px}
.ot-other-hotels li{padding:.5rem .65rem;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start;gap:8px;min-width:0;overflow-wrap:anywhere;font-size:.86rem}
.ot-other-hotels li+li{border-top:1px solid #dbe8f0}
.ot-other-hotel-heading b{display:block;min-width:0;padding-block:3px;line-height:22px}
.ot-other-hotel-actions{display:grid;justify-items:stretch;align-content:start;gap:2px}
.ot-other-hotel-actions :deep(.ot-meituan-book),.ot-other-hotels .ot-use-hotel{justify-content:flex-end;box-sizing:border-box;min-width:82px;min-height:28px;font-size:.75rem;font-weight:600;line-height:1.4;color:#285d84}
.ot-other-hotels .ot-use-hotel{display:inline-flex;align-items:center;padding:0 5px;border:0;background:none;font-family:inherit;white-space:nowrap;cursor:pointer}
.ot-other-hotels .ot-use-hotel:hover{text-decoration:underline}
.ot-other-hotels .ot-use-hotel:focus-visible{outline:2px solid currentColor;outline-offset:2px;border-radius:3px}
.ot-other-hotels small{display:block;color:#466478}

.ot-hotel-rating{white-space:nowrap;font-weight:650;color:#285a7a}
.ot-dining-stop{border-color:#e3d9c8!important;background:#fdfbf6!important}
.ot-dining-detail{margin-block:4px;color:#6c4c29;font-size:.86rem}
.ot-dining-list{display:inline-block;margin-block:3px 7px;color:#77501e;text-decoration:underline;text-underline-offset:3px;font-size:.8rem}

.ot-nearby-meals{display:grid;gap:6px;margin:8px 0 10px;min-width:0}
.ot-nearby-meal{padding:9px 12px;border:1px solid #dbe8f3;border-radius:8px;background:#f3f8fc;color:#254a67}
.ot-nearby-meal p{margin:0;overflow-wrap:anywhere}
.ot-meal-title{display:flex;align-items:baseline;flex-wrap:wrap;gap:3px 8px;font-size:.9rem}
.ot-meal-title span{font-size:.75rem;color:#496b88}
.ot-nearby-meal .ot-meal-specialty,.ot-nearby-meal .ot-meal-address{font-size:.82rem;margin-top:4px;color:#365c7a}
</style>
