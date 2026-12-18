<template>
  <div class="ot ot-planning">
    <a class="trip-skip" href="#plan">跳到旅行规划</a>
    <OpenTripHeader />
    <main class="journey">
      <div class="journey-banner" data-enter>
        <img srcset="/art/lake-express-mobile.jpg 880w, /art/lake-express.jpg 1774w" sizes="100vw" src="/art/lake-express.jpg" fetchpriority="high" width="1774" height="887" alt="雪山湖畔的红色列车">
        <div class="journey-copy wrap">
          <span>OpenTrip 旅行路书</span>
          <h1>下一站，去哪儿？</h1>
        </div>
      </div>
      <div class="journey-body wrap">
        <section id="plan" class="journey-paper" tabindex="-1" aria-label="旅行规划">
          <PlanningProgress v-if="loading" :stage="loadingStage" :percent="loadingProgress"
            :city="progressCity" :detail="progressDetail" :error="progressError" @back="resetProgress" />
          <form v-else class="ot-home-form" @invalid.capture="revealInvalidField" @submit.prevent="handleSubmit">
            <div class="ot-form-cities">
              <h2><EnvironmentOutlined />行程安排</h2>
              <p id="trip-limit-hint" class="ot-trip-limit-hint">最多 {{ MAX_DESTINATIONS }} 个目的地，全程合计最多 {{ MAX_TRIP_DAYS }} 天。</p>
              <div v-for="(item, index) in formData.cities" :key="item.key" class="ot-form-city" :class="{ 'new-stop': index > 0 }">
                <div v-if="index > 0" class="ot-city-head">
                  <span>第 {{ index + 1 }} 站</span>
                  <button class="ot-city-remove" type="button" :aria-label="'移除第 ' + (index + 1) + ' 个城市'" @click="removeCity(index)">移除</button>
                </div>
                <div class="ot-trip-fields" :class="{ 'ot-extra-city': index > 0 }">
                  <div class="ot-trip-field ot-city-field">
                    <label :for="'city-' + item.key">目的地</label>
                    <CityPicker :input-id="'city-' + item.key" :selected="item.destination"
                      @clear="item.destination = undefined; clearDestinationPlaces(item)"
                      @select="chooseDestination(item, $event)" />
                  </div>
                  <DepartureDatePicker v-if="index === 0" v-model="formData.start_date" class="ot-trip-field" />
                  <div class="ot-trip-field ot-days-field">
                    <label :for="'stay-' + item.key">停留天数</label>
                    <div class="ot-stepper">
                      <button type="button" aria-label="减少停留天数" :disabled="Number(item.days) <= 1" @click="stepDays(item, -1)"><MinusOutlined /></button>
                      <input :id="'stay-' + item.key" v-model.number="item.days" type="number" inputmode="numeric" required min="1" :max="maxStayDays(item)" aria-describedby="trip-limit-hint">
                      <button type="button" aria-label="增加停留天数" :disabled="Number(item.days) >= maxStayDays(item)" @click="stepDays(item, 1)"><PlusOutlined /></button>
                    </div>
                  </div>
                </div>
                <details class="ot-agent-constraints ot-arrival" :id="'arrival-' + item.key">
                  <summary>抵达安排 <small>{{ item.arrivalPlace?.name || item.arrival_time || periodLabel(item.arrivalPeriod) || '选填' }}</small><DownOutlined /></summary>
                  <section class="ot-arrival-fields">
                    <PlacePicker :input-id="'arrival-place-' + item.key" :city="item.destination?.name || ''"
                      :city-adcode="item.destination?.adcode" label="到达地点" arrival :disabled="!item.destination"
                      :model-value="item.arrivalQuery || ''" :selected-id="item.arrivalPlace?.id"
                      @update:model-value="editArrivalPlace(item, $event)" @select="pickArrivalPlace(item, $event)" />
                    <small v-if="item.arrivalPlace?.address" class="ot-form-hint">{{ item.arrivalPlace.address }}</small>
                    <label v-if="item.arrivalPlace?.stay_candidate" class="ot-constraint-check">
                      <input type="checkbox" v-model="item.arrivalAsStay"> 将此地点设为本次住宿
                    </label>
                    <div class="ot-arrival-timing">
                      <label>大概时段
                        <select :value="item.arrivalPeriod || ''" @change="changeArrivalPeriod(item, $event)">
                          <option value="">不指定</option><option value="morning">上午</option>
                          <option value="afternoon">下午</option><option value="evening">晚上</option>
                        </select>
                      </label>
                      <TripTimePicker :input-id="'arrival-time-' + item.key" label="或填写准确时间"
                        :model-value="item.arrival_time || ''" @update:model-value="changeArrivalTime(item, $event)" />
                    </div>
                    <label>抵达后去哪
                      <select :value="item.arrivalOnward || 'hotel_first'" @change="item.arrivalOnward = ($event.target as HTMLSelectElement).value as ArrivalOnward">
                        <option value="hotel_first">先去酒店（默认）</option>
                        <option value="direct">直接去玩</option>
                      </select>
                    </label>
                  </section>
                </details>
                <button v-if="item.arrivalAsStay" type="button" disabled class="ot-booking-row ot-stay-locked">
                  指定住宿 <small>{{ item.arrivalPlace?.name }}</small><LockOutlined aria-hidden="true" />
                </button>
                <details v-else class="ot-booking-row">
                  <summary>指定住宿 <small>{{ item.booked_hotel || '选填' }}</small><DownOutlined /></summary>
                  <PlacePicker :input-id="'booked-hotel-' + item.key" :city="item.destination?.name || ''" label="住宿地点" hotel :disabled="!item.destination"
                    :model-value="item.booked_hotel || ''" :selected-id="item.booked_hotel_poi_id"
                    @update:model-value="updateStayText(item, $event)"
                    @select="pickStay(item, $event)" />
                </details>
              </div>
              <button v-if="formData.cities.length < MAX_DESTINATIONS" class="ot-add-city" type="button" :disabled="totalDays >= MAX_TRIP_DAYS" @click="addCity">
                <PlusOutlined /> 添加城市
              </button>
              <details class="ot-agent-constraints">
                <summary>必去景点与交通限制 <small>{{ fixedStops.length ? fixedStops.length + ' 处' : noDriving && formData.transportation !== '驾车' ? '不驾车' : '选填' }}</small><DownOutlined /></summary>
                <label class="ot-constraint-check" v-if="formData.transportation !== '驾车'">
                  <input type="checkbox" v-model="noDriving"> 不使用驾车备选
                </label>
                <div v-for="(row, i) in fixedStops" :key="i" class="ot-fixed-row">
                  <label>必去景点 <input v-model.trim="row.name" maxlength="90" placeholder="如：栈桥"></label>
                  <label>第几天 <input v-model.number="row.day" type="number" min="1" :max="totalDays" placeholder="不限"></label>
                  <TripTimePicker :input-id="'fixed-time-' + i" label="预约时间" v-model="row.time" />
                  <button class="ot-lite" type="button" @click="fixedStops.splice(i,1)">移除</button>
                </div>
                <button v-if="fixedStops.length < 12" class="ot-lite" type="button" @click="fixedStops.push({name:'',day:'',time:''})">＋ 添加必去景点</button>
              </details>

            </div>

            <section class="ot-form-preferences" aria-labelledby="ot-preferences-title">
              <h2 id="ot-preferences-title"><SlidersOutlined />出行偏好</h2>
              <fieldset class="ot-option-field">
                <legend>交通方式</legend>
                <div class="ot-option-group ot-option-group--transport">
                  <label v-for="option in transportOptions" :key="option.value" class="ot-option">
                    <input v-model="formData.transportation" type="radio" name="transportation" :value="option.value">
                    <span>
                      <TravelIcon class="travel-mode" :kind="option.value === '公共交通' ? 'transit' : option.value === '驾车' ? 'driving' : 'walking'" />
                      {{ option.label }}
                      <CheckCircleFilled v-if="formData.transportation === option.value" class="choice-check" />
                    </span>
                  </label>
                </div>
              </fieldset>
              <fieldset class="ot-option-field">
                <legend>住宿偏好</legend>
                <div class="ot-option-group ot-option-group--stay">
                  <label v-for="option in accommodationOptions" :key="option.value" class="ot-option">
                    <input v-model="formData.accommodation" type="radio" name="accommodation" :value="option.value">
                    <span>{{ option.label }}</span>
                  </label>
                </div>
              </fieldset>
              <details class="ot-extra-prefs">
                <summary>
                  <span class="ot-extra-title">兴趣偏好</span>
                  <span>{{ formData.preferences.length ? '已选 ' + formData.preferences.length + ' 项' : '选填' }}</span>
                  <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                </summary>
                <div class="ot-chip-list">
                  <button v-for="option in interestOptions" :key="option.value" class="ot-interest" type="button" :aria-pressed="formData.preferences.includes(option.value)" @click="togglePreference(option.value)">{{ t(option.labelKey) }}</button>
                </div>
              </details>
              <label class="ot-trip-notes" for="trip-notes">特殊需求 <span>选填</span><textarea id="trip-notes" v-model="formData.free_text_input" rows="2" placeholder="如：避开排队" maxlength="1200"></textarea></label>
            </section>
            <div class="journey-actions">
              <div class="ot-plan-total" aria-live="polite">
                <CalendarOutlined /><span>共 <b :key="totalDays">{{ totalDays }}</b> 天</span><small v-if="computedEndDate">{{ dayjs(formData.start_date).format('M月D日') }}至{{ computedEndDate.format('M月D日') }}</small>
              </div>
              <button class="ot-primary" type="submit">生成旅行路书 <ArrowRightOutlined /></button>
            </div>
          </form>
        </section>
        <section id="history" class="ot-history" aria-labelledby="ot-history-title">
          <h2 id="ot-history-title"><HistoryOutlined />历史行程</h2>
          <p v-if="historyLoading" class="ot-empty-copy">正在读取记录…</p>
          <p v-else-if="historyFailed" role="alert">无法读取历史行程。<button type="button" class="ot-link" @click="loadHistoryPlans">重试</button></p>
          <p v-else-if="!historyPlans.length" class="ot-empty-copy">生成的路书会保存在这里。</p>
          <button v-for="plan in historyPlans" :key="plan.plan_id" type="button" class="ot-history-row" @click="openHistoryPlan(plan.plan_id)">
            <span class="ot-ticket-details"><b>{{ plan.city }} · {{ plan.travel_days }} 天</b><span>{{ plan.start_date }} 至 {{ plan.end_date }}</span></span>
            <span class="ot-open">查看路书 <RightOutlined /></span>
          </button>
        </section>
      </div>
    </main>
  </div>
</template>
<script setup lang="ts">
import TravelIcon from '@/components/TravelIcon.vue'
import { EnvironmentOutlined, SlidersOutlined, HistoryOutlined, ArrowRightOutlined, DownOutlined, CheckCircleFilled, PlusOutlined, MinusOutlined, CalendarOutlined, RightOutlined } from '@ant-design/icons-vue'
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { message } from 'ant-design-vue'
import { generateTripPlan, getTripHistory, resumeTripPlan } from '@/services/api'
import { getCurrentLocale } from '@/i18n'
import OpenTripHeader from '@/components/OpenTripHeader.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import CityPicker from '@/components/CityPicker.vue'
import { LockOutlined } from '@ant-design/icons-vue'
import TripTimePicker from '@/components/TripTimePicker.vue'
import DepartureDatePicker from '@/components/DepartureDatePicker.vue'
import PlanningProgress from '@/components/PlanningProgress.vue'
import type { TripFormData, TripProgressCity, TripTaskStage, TripHistoryItem, CityStay, DestinationCity, MapPlace, ArrivalOnward, ArrivalPeriod } from '@/types'
import dayjs from 'dayjs'

type FormCity = Omit<CityStay, 'city' | 'map_city' | 'city_adcode'> & {
  key: number; destination?: DestinationCity; arrivalPlace?: MapPlace; arrivalQuery?: string
  arrivalAsStay?: boolean; arrivalOnward?: ArrivalOnward; arrivalPeriod?: ArrivalPeriod
}

type LandingFormData = {
  cities: FormCity[]
  start_date: string
  transportation: string
  accommodation: string
  preferences: string[]
  free_text_input: string
}

const router = useRouter()
const { t } = useI18n()

const loading = ref(false)
const loadingProgress = ref(0)
const loadingStage = ref<TripTaskStage>('submitted')
const progressCity = ref<TripProgressCity>()
const progressError = ref('')
const progressDetail = ref('')
const noDriving = ref(false)
const fixedStops = ref<{name:string;day:number|'';time:string}[]>([])
const ACTIVE_TASK = 'opentripAgentActiveTask'
const MAX_DESTINATIONS = 3
const MAX_TRIP_DAYS = 7
const planCode = ref('')
const historyFailed = ref(false)
const historyLoading = ref(false)
const historyPlans = ref<TripHistoryItem[]>([])

const resetProgress = () => {
  loading.value = false
  loadingStage.value = 'submitted'
  loadingProgress.value = 0
  progressCity.value = undefined
  progressError.value = ''
  progressDetail.value = ''
}

const transportOptions = [
  { value: '公共交通', label: '公共交通' },
  { value: '驾车', label: '自驾' },
  { value: '步行', label: '步行' },
]
// 表单显示、提交与美团的档次词用同一个值，避免泛称「高端」。
const accommodationOptions = ['经济型', '舒适型', '高档型', '豪华型', '民宿'].map(tier => ({ value: tier, label: tier }))

const interestOptions = [
  { value: '历史文化', labelKey: 'home.interests.history' },
  { value: '自然风光', labelKey: 'home.interests.nature' },
  { value: '美食', labelKey: 'home.interests.food' },
  { value: '购物', labelKey: 'home.interests.shopping' },
  { value: '艺术', labelKey: 'home.interests.art' },
  { value: '休闲', labelKey: 'home.interests.leisure' },
]

let nextCityKey = 1
const formData = reactive<LandingFormData>({
  cities: [{ key: 0, days: 2 }],
  start_date: '',
  transportation: '公共交通',
  accommodation: '经济型',
  preferences: [],
  free_text_input: '',
})

const stayDays = (item: FormCity) => Math.max(1, Number(item.days) || 1)
const totalDays = computed(() => formData.cities.reduce((sum, cs) => sum + stayDays(cs), 0))
// 给其他目的地保留各自天数，当前站只能使用剩余天数。
const maxStayDays = (item: FormCity) => Math.max(1, MAX_TRIP_DAYS - (totalDays.value - stayDays(item)))

const computedEndDate = computed(() => {
  if (!formData.start_date) return null
  return dayjs(formData.start_date).add(totalDays.value - 1, 'day')
})

// 切换城市时，不将上一城的地点和抵达约束带进来。
function clearDestinationPlaces(item: FormCity) {
  Object.assign(item, { booked_hotel: '', booked_hotel_poi_id: undefined,
    arrivalQuery: '', arrivalPlace: undefined, arrivalAsStay: false,
    arrival_time: '', arrivalPeriod: undefined, arrivalOnward: 'hotel_first' })
}
function chooseDestination(item: FormCity, destination: DestinationCity) {
  if (item.destination && item.destination.adcode !== destination.adcode) clearDestinationPlaces(item)
  item.destination = destination
}
function editArrivalPlace(item: FormCity, value: string) {
  item.arrivalQuery = value
  item.arrivalPlace = undefined
  item.arrivalAsStay = false
}
function pickArrivalPlace(item: FormCity, place: MapPlace) {
  item.arrivalPlace = place
  item.arrivalQuery = place.name
  item.arrivalAsStay = place.stay_candidate === true
}
function updateStayText(item: FormCity, value: string) {
  item.booked_hotel = value
  item.booked_hotel_poi_id = undefined
  if (value.trim()) item.arrivalAsStay = false
}
function pickStay(item: FormCity, place: MapPlace) {
  updateStayText(item, place.name)
  item.booked_hotel_poi_id = place.id
}
function changeArrivalTime(item: FormCity, value: string) {
  item.arrival_time = value
  if (item.arrival_time) item.arrivalPeriod = undefined
}
function changeArrivalPeriod(item: FormCity, event: Event) {
  item.arrivalPeriod = (event.target as HTMLSelectElement).value as ArrivalPeriod || undefined
  if (item.arrivalPeriod) item.arrival_time = ''
}
const periodLabel = (period?: ArrivalPeriod) => period ? {
  morning:'上午', afternoon:'下午', evening:'晚上',
}[period] : ''

const stepDays = (item: FormCity, delta: number) => {
  item.days = Math.min(maxStayDays(item), Math.max(1, Math.round(stayDays(item)) + delta))
  if (window.matchMedia('(prefers-reduced-motion: no-preference)').matches) {
    document.getElementById('stay-' + item.key)?.animate(
      [{ transform: 'translateY(' + delta * 3 + 'px)', opacity: .6 }, { transform: 'none', opacity: 1 }],
      { duration: 180, easing: 'ease-out' }
    )
  }
}

const addCity = async () => {
  if (formData.cities.length >= MAX_DESTINATIONS || totalDays.value >= MAX_TRIP_DAYS) return
  const key = nextCityKey++
  formData.cities.push({ key, days: Math.min(2, MAX_TRIP_DAYS - totalDays.value) })
  await nextTick()
  document.getElementById('city-' + key)?.focus()
}

const removeCity = (index: number) => {
  if (formData.cities.length <= 1) return
  formData.cities.splice(index, 1)
}

const togglePreference = (value: string) => {
  const index = formData.preferences.indexOf(value)
  if (index === -1) formData.preferences.push(value)
  else formData.preferences.splice(index, 1)
}

const openHistoryPlan = (planId: string) => {
  if (!planId) return
  sessionStorage.removeItem('tripPlan')
  sessionStorage.removeItem('graphData')
  sessionStorage.setItem('planId', planId)
  router.push({ path: '/result', query: { plan_id: planId } })
}

const loadHistoryPlans = async () => {
  historyFailed.value = false
  historyLoading.value = true
  try {
    historyPlans.value = await getTripHistory(8)
  } catch {
    historyPlans.value = []
    historyFailed.value = true
  } finally {
    historyLoading.value = false
  }
}

onMounted(async () => {
  void loadHistoryPlans()
  const existing = sessionStorage.getItem(ACTIVE_TASK)
  if (!existing) return
  loading.value = true
  planCode.value = existing
  try {
    const result = await resumeTripPlan(existing,{
      onTaskEvent(event) {
        loadingStage.value = event.stage
        loadingProgress.value = event.progress
        progressDetail.value = event.message
      }
    })
    if (result.success && result.data) {
      sessionStorage.removeItem(ACTIVE_TASK)
      sessionStorage.setItem('tripPlan',JSON.stringify(result.data))
      sessionStorage.setItem('planId',existing)
      await router.replace({path:'/result',query:{plan_id:existing}})
    }
  } catch (e) {
    const message=(e as Error).message
    progressError.value=message
    if (!message.includes('恢复进度')) sessionStorage.removeItem(ACTIVE_TASK)
  }
})

function getTravelerId() {
  const key = 'opentrip-traveler'
  const prior = localStorage.getItem(key)
  if (prior) return prior
  const id = globalThis.crypto?.randomUUID?.() || String(Date.now())
  localStorage.setItem(key, id)
  return id
}

function revealInvalidField(event: Event) {
  const field = event.target as HTMLInputElement
  const group = field.closest('details')
  if (group) group.open = true
}

const handleSubmit = async () => {
  // 自由输入只用于搜索；每一站必须选中官方区划。
  const validCities = formData.cities
  const missing = validCities.find(cs => !cs.destination)
  if (missing) {
    message.error('请从下拉列表选择每一站的城市或县。')
    document.getElementById('city-' + missing.key)?.focus()
    return
  }
  if (!formData.start_date) {
    message.error(t('home.messages.selectDate'))
    document.getElementById('departure-date')?.focus()
    return
  }
  if (validCities.length > MAX_DESTINATIONS) {
    message.warning(`最多添加 ${MAX_DESTINATIONS} 个目的地。`)
    return
  }
  if (totalDays.value > MAX_TRIP_DAYS) {
    message.warning(t('home.messages.travelDaysTooLong', { max: MAX_TRIP_DAYS }))
    return
  }

  const unselectedArrival = validCities.find(cs => cs.arrivalQuery?.trim() && !cs.arrivalPlace)
  if (unselectedArrival) {
    document.getElementById('arrival-' + unselectedArrival.key)?.setAttribute('open', '')
    document.getElementById('arrival-place-' + unselectedArrival.key)?.focus()
    message.warning('请从候选中选择到达地点，或清空地点只填时间。')
    return
  }
  if (fixedStops.value.some(x=>x.name && x.time && !x.day)) { message.warning('请为有预约时间的景点指定第几天'); return }
  loading.value = true
  loadingProgress.value = 0
  loadingStage.value = 'submitted'
  progressCity.value = undefined
  progressError.value = ''
  planCode.value = ''

  try {
    sessionStorage.removeItem('tripPlan')
    sessionStorage.removeItem('graphData')
    sessionStorage.removeItem('planId')

    const citiesPayload: CityStay[] = validCities.map(cs => ({
      city: cs.destination!.name, city_adcode: cs.destination!.adcode, days: cs.days || 1,
      // 勾选期间只提交抵达住宿；取消勾选仍保留之前手动选过的住宿。
      booked_hotel: cs.arrivalAsStay ? '' : cs.booked_hotel?.trim() || '',
      booked_hotel_poi_id: cs.arrivalAsStay ? undefined : cs.booked_hotel_poi_id,
      ...(cs.arrivalPlace || cs.arrival_time || cs.arrivalPeriod ? { arrival: {
        poi_id: cs.arrivalPlace?.id, time: cs.arrival_time || undefined, period: cs.arrivalPeriod,
        onward: cs.arrivalOnward || 'hotel_first', use_as_stay: cs.arrivalAsStay || false,
      }} : {}),
    }))
    const endDate = computedEndDate.value!

    const requestData: TripFormData = {
      city: citiesPayload[0].city,
      cities: citiesPayload,
      start_date: formData.start_date,
      end_date: endDate.format('YYYY-MM-DD'),
      travel_days: totalDays.value,
      transportation: formData.transportation,
      accommodation: formData.accommodation,
      preferences: formData.preferences,
      free_text_input: formData.free_text_input,
      no_driving: formData.transportation !== '驾车' && noDriving.value,
      required_stops: fixedStops.value.filter(x=>x.name).map(x=>({name:x.name,day:Number(x.day)||undefined,time:x.time||undefined})),
      language: getCurrentLocale(),
      user_id: getTravelerId(),
    }

    const response = await generateTripPlan(requestData, {
      onTaskCreated: (task) => {
        planCode.value = task.plan_id || task.task_id
        sessionStorage.setItem(ACTIVE_TASK,task.task_id)
        loadingStage.value = 'initializing'
      },
      onTaskEvent: (event) => {
        if (event.plan_id) planCode.value = event.plan_id
        if (event.status !== 'failed') {
          loadingStage.value = event.stage
          progressDetail.value = event.message
          progressCity.value = event.city_progress
          if (Number.isFinite(event.progress)) loadingProgress.value = Math.max(0, Math.min(100, event.progress))
        }
      }
    })

    sessionStorage.removeItem(ACTIVE_TASK)
    if (response.success && response.data) {
      loadingProgress.value = 100
      loadingStage.value = 'completed'
      const planId = response.plan_id || planCode.value
      sessionStorage.setItem('tripPlan', JSON.stringify(response.data))
      if (planId) sessionStorage.setItem('planId', planId)
      message.success(t('home.messages.generateSuccess'))
      setTimeout(() => {
        if (planId) {
          router.push({ path: '/result', query: { plan_id: planId } })
        } else {
          router.push('/result')
        }
      }, 500)
    } else {
      sessionStorage.removeItem('tripPlan')
      sessionStorage.removeItem('graphData')
      sessionStorage.removeItem('planId')
      progressError.value = response.message || t('home.messages.generateFailed')
    }
  } catch (error: any) {
    sessionStorage.removeItem('tripPlan')
    sessionStorage.removeItem('graphData')
    sessionStorage.removeItem('planId')
    if (!String(error.message).includes('恢复进度')) sessionStorage.removeItem(ACTIVE_TASK)
    progressError.value = error.message || t('home.messages.generateRetry')
  }
}
</script>

<style scoped>
.ot-agent-constraints{padding:10px 0;display:grid;gap:8px;color:#19354f}
.ot-agent-constraints summary{cursor:pointer;font-weight:650;min-height:48px}
.ot-agent-constraints summary small{margin-left:6px;color:#526d83;font-weight:400}
.ot-agent-constraints label{display:grid;gap:5px;min-width:0;font-size:13px}
.ot-agent-constraints input:not([type=checkbox]){box-sizing:border-box;width:100%;min-width:0;min-height:38px;border:1px solid #c9dae8;border-radius:8px;padding:6px 8px;background:#f8fbfe;color:inherit}
.ot-fixed-row,.ot-agent-constraints>div{display:grid;grid-template-columns:minmax(110px,2fr) minmax(70px,1fr) minmax(90px,1fr) auto;gap:8px;margin-bottom:10px;align-items:end}
.ot-arrival-fields{display:grid;gap:8px;padding-bottom:8px}
.ot-arrival-timing{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.ot-arrival-fields select,.ot-arrival-fields input:not([type=checkbox]){width:100%;min-width:0;min-height:44px;font-size:16px}
.ot-arrival-fields select{border:1px solid #c9dae8;border-radius:8px;padding:6px 8px;background:#f8fbfe;color:inherit}
.ot-arrival-fields .ot-constraint-check{min-height:40px;margin:0}
.ot-agent-constraints .ot-constraint-check{display:flex;align-items:center;margin-bottom:10px}
.ot-constraint-check input{width:16px;height:16px}
@media(max-width:560px){
  .ot-fixed-row,.ot-agent-constraints>div{grid-template-columns:repeat(2,minmax(0,1fr))}
  .ot-fixed-row label>input,.ot-arrival .ot-place-picker>input{font-size:16px}
  .ot-fixed-row .ot-lite{min-height:44px}
}

.ot-home-form {
  container-type: inline-size;
  --form-ink: #19354f;
  --form-border: #c9dae8;
  --form-accent: #245d92;
  --form-tint: #eaf4fc;
  --trip-field-height: 48px;
}
.ot-home-form label, .ot-option-field legend { color: var(--form-ink); font-size: 14px; font-weight: 650; }
.ot-form-cities { display: grid; gap: 0; }
.ot-home-form .ot-trip-limit-hint { margin: 0 0 12px; color: #49647c; font-size: 13px; line-height: 1.5; }
.ot-home-form .ot-trip-fields { grid-template-columns: minmax(0, 1fr) minmax(136px, 1fr) minmax(108px, .74fr); gap: 10px; }
.ot-home-form .ot-extra-city { grid-template-columns: minmax(0, 1fr) minmax(108px, .39fr); margin-top: 0; }
.ot-home-form .ot-trip-fields .ot-city-field { grid-column: auto; }
.ot-home-form .ot-trip-fields .ot-trip-field {
  display: grid; align-content: start; align-items: start; gap: 6px; min-width: 0; line-height: 1.45;
}
.ot-home-form .ot-trip-field > :is(input, .ot-stepper) {
  display: block; width: 100%; min-width: 0; height: var(--trip-field-height);
  min-height: var(--trip-field-height); margin: 0;
}
.ot-home-form .ot-trip-field .ot-stepper { display: grid; }
.ot-form-city + .ot-form-city { padding-top: 12px; border-top: 1px dashed var(--form-border); }
.ot-city-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 7px; color: var(--form-ink); font-size: 14px; font-weight: 700; }
.ot-city-remove { background: none; border: 0; border-radius: 6px; color: #526c84; min-height: 34px; padding: 4px 9px; font-size: 13px; }
.ot-city-remove:hover { background: var(--form-tint); }
.ot-home-form :is(input:not([type=radio],[type=checkbox]),textarea) {
  width: 100%; min-height: 44px; padding: 8px 10px; margin-top: 6px; border: 1px solid var(--form-border);
  border-radius: 8px; background: #fcfeff; box-shadow: none; color: var(--form-ink); font-size: 15px;
}
.ot-home-form :is(input,textarea)::placeholder { color: #667d91; opacity: 1; }
.ot-home-form :is(input:not([type=radio],[type=checkbox]), textarea):focus { border-color: #6e9cc2; }
.ot-booking-row { margin-top: 12px; }
.ot-home-form .ot-stay-locked {
  display:flex;align-items:center;gap:8px;width:100%;min-width:0;min-height:48px;
  padding:0;border:0;background:transparent;color:#617387;font:650 14px/1.3 var(--sans,system-ui);
  text-align:left;cursor:not-allowed;opacity:.8;
}
.ot-stay-locked small { flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px;font-weight:400; }
.ot-stay-locked .anticon { flex:none;color:#617387;font-size:13px; }
.ot-home-form .ot-add-city {
  justify-self: start; min-height: 44px; margin: 0; padding: 4px 9px;
  border: 1px solid #cbddea; background: #f9fcff; color: var(--form-accent); font-weight: 650;
}
.ot-home-form .ot-add-city:hover { text-decoration: none; background: var(--form-tint); }
.ot-add-city span { margin-inline-end: 2px; }
.ot-stepper {
  display: grid; grid-template-columns: 44px minmax(0, 1fr) 44px; align-items: stretch;
  margin-top: 6px; min-height: 44px; background: #fcfeff; border: 1px solid var(--form-border); border-radius: 8px;
}
.ot-stepper button { padding: 0; border: 0; border-radius: 6px; background: transparent; color: var(--form-accent); font-size: 17px; line-height: 1; }
.ot-stepper button:hover:not(:disabled) { background: var(--form-tint); }
.ot-stepper button:disabled { color: #506b83; }
.ot-home-form .ot-stepper input[type=number] {
  appearance: textfield; -moz-appearance: textfield; padding: 0; margin: 0; border: 0; text-align: center; min-height: 0; height: 100%;
  font-variant-numeric: tabular-nums; background: transparent;
}
.ot-stepper input::-webkit-outer-spin-button, .ot-stepper input::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
.ot-form-preferences { display: grid; gap: 12px; border-top: 1px solid var(--form-border); margin-top: 17px; padding-top: 13px; }
.ot-form-preferences h2 { margin: 0; font-size: 17px; font-weight: 720; color: var(--form-ink); }
.ot-option-field legend { float: none; width: auto; margin: 0 0 6px; }
.ot-option-group { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.ot-option-group--stay { grid-template-columns: repeat(5, minmax(0, 1fr)); }
.ot-option { position: relative; cursor: pointer; }
.ot-home-form .ot-option input {
  position: absolute; width: 1px; height: 1px; min-height: 0; padding: 0; margin: 0;
  border: 0; opacity: 0; clip-path: inset(50%);
}
.ot-option > span {
  display: flex; align-items: center; justify-content: center; padding: 5px 4px; min-height: 42px;
  border: 1px solid var(--form-border); border-radius: 8px; background: #fcfeff; text-align: center;
  font-size: 13px; font-weight: 550; line-height: 1.3; white-space: nowrap;
}
.ot-option > span::before {
  content: ''; display: inline-block; flex: none; width: 12px; height: 12px; margin-inline-end: 6px;
  border: 1px solid #8ea8bb; border-radius: 50%;
}
.ot-option:hover > span { background: #f2f8fd; }
.ot-option input:checked + span { border-color: #87b2d4; background: var(--form-tint); color: #194d79; font-weight: 720; }
.ot-option input:checked + span::before { border: 4px solid #3373a6; background: #fff; }
.ot-option input:focus-visible + span, .ot-home-form :is(button,summary,input,textarea):focus-visible {
  outline: 2px solid #28649b; outline-offset: 2px;
}
.ot-extra-prefs, .ot-trip-notes { margin: 0; }
.ot-extra-prefs summary {
  display: flex; align-items: center; gap: 6px; min-height: 38px; padding: 3px 0; border-radius: 5px; list-style: none;
}
.ot-extra-prefs summary::-webkit-details-marker { display: none; }
.ot-extra-prefs summary > .ot-extra-title { color: var(--form-ink); font-size: 14px; font-weight: 650; }
.ot-extra-prefs svg { margin-inline-start: auto; transition: transform 150ms ease; }
.ot-extra-prefs[open] svg { transform: rotate(180deg); }
.ot-chip-list { display: flex; flex-wrap: wrap; gap: 7px; margin: 4px 0 2px; }
.ot-interest {
  padding: 4px 10px; min-height: 36px; border: 1px solid var(--form-border); border-radius: 8px;
  background: #fcfeff; color: var(--form-ink); font-size: 13px;
}
.ot-interest:is(:hover,[aria-pressed=true]) { background: var(--form-tint); border-color: #87b2d4; }
.ot-interest[aria-pressed=true] { color: #194d79; font-weight: 700; }
.ot-home-form .ot-trip-notes textarea { display: block; min-height: 64px; resize: vertical; }
.ot-trip-notes > span { color: #4b647a; font-size: 12px; font-weight: 400; margin-inline-start: 3px; }
.ot-plan-total { line-height: 1.45; color: #3f5971; font-size: 14px; }
.ot-plan-total b { color: var(--form-ink); font-variant-numeric: tabular-nums; }
.ot-plan-total small { font-size: 12px; }
@container (max-width: 420px) {
  .ot-home-form .ot-trip-fields { grid-template-columns: minmax(0, 1fr) minmax(108px, .78fr); }
  .ot-home-form .ot-trip-fields:not(.ot-extra-city) .ot-city-field { grid-column: 1 / -1; }
  .ot-option > span::before { display: none; }
  .ot-option input:checked + span { box-shadow: inset 0 0 0 1px #87b2d4; }
  .ot-plan-total small { display: block; }
}
@container (max-width: 300px) {
  .ot-option-group--stay { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .ot-home-form .ot-trip-fields:not(.ot-extra-city) { grid-template-columns: minmax(0, 1fr) minmax(110px, .80fr); }

  .ot-plan-total small { display: inline; }
}
@media (pointer: coarse) {
  .ot-home-form :is(input:not([type=radio],[type=checkbox]),textarea) { font-size: 16px; }



  .ot-home-form :is(.ot-add-city,.ot-interest,.ot-city-remove), .ot-extra-prefs summary, .ot-option > span { min-height: 44px; }
}
@media (prefers-reduced-motion: reduce) {
  .ot-extra-prefs svg { transition: none; }
}
@media (forced-colors: active) {
  .ot-option input:checked + span { border-color: Highlight; }
  .ot-option input:checked + span::before { border-color: Highlight; }
}
</style>
