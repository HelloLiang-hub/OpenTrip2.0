<template>
  <div class="ot ot-planning">
    <a class="trip-skip" href="#plan">跳到旅行规划</a>
    <OpenTripHeader />
    <main class="journey">
      <div class="journey-banner" data-enter>
        <img srcset="/art/lake-express-mobile.jpg 880w, /art/lake-express.jpg 1774w" sizes="100vw" src="/art/lake-express.jpg" fetchpriority="high" width="1774" height="887" alt="雪山湖畔的红色列车，AI 生成风景">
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
                      @clear="item.destination = undefined; clearConfirmedHotel(item)"
                      @select="item.destination = $event" />
                  </div>
                  <label v-if="index === 0" class="ot-trip-field ot-departure-field" for="departure-date">
                    出发日期
                    <span class="ot-date-control">
                      <span class="ot-date-copy" :class="{ 'is-empty': !formData.start_date }" aria-hidden="true">
                        {{ formData.start_date ? dayjs(formData.start_date).format('YYYY/MM/DD') : '请选择日期' }}
                      </span>
                      <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor"
                        stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                        <rect x="3.5" y="5" width="17" height="15" rx="2"/>
                        <path d="M7.5 3.5v3M16.5 3.5v3M3.5 10h17"/>
                      </svg>
                      <input id="departure-date" v-model="formData.start_date" type="date" required @click="openDeparturePicker">
                    </span>
                  </label>
                  <div class="ot-trip-field ot-days-field">
                    <label :for="'stay-' + item.key">停留天数</label>
                    <div class="ot-stepper">
                      <button type="button" aria-label="减少停留天数" :disabled="Number(item.days) <= 1" @click="stepDays(item, -1)"><MinusOutlined /></button>
                      <input :id="'stay-' + item.key" v-model.number="item.days" type="number" inputmode="numeric" required min="1" :max="maxStayDays(item)" aria-describedby="trip-limit-hint">
                      <button type="button" aria-label="增加停留天数" :disabled="Number(item.days) >= maxStayDays(item)" @click="stepDays(item, 1)"><PlusOutlined /></button>
                    </div>
                  </div>
                </div>
                <details class="ot-booking-row" :open="wideAtStart">
                  <summary>住宿安排 <small>{{ item.booked_hotel || '已订酒店可填写' }}</small><DownOutlined /></summary>
                  <PlacePicker :input-id="'booked-hotel-' + item.key" :city="item.destination?.name || ''" hotel
                    :model-value="item.booked_hotel || ''" :selected-id="item.booked_hotel_poi_id"
                    @update:model-value="item.booked_hotel = $event; item.booked_hotel_poi_id = undefined"
                    @select="item.booked_hotel = $event.name; item.booked_hotel_poi_id = $event.id" />
                </details>
                <details v-if="index > 0" class="ot-agent-constraints">
                  <summary>到站信息 <small>{{ item.arrival_station || item.arrival_time || '选填' }}</small><DownOutlined /></summary>
                  <div><label>到站地点 <input v-model.trim="item.arrival_station" maxlength="100" placeholder="如：青岛站"></label>
                  <label>到站时间 <input v-model="item.arrival_time" type="time"></label></div>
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
                  <label>预约时间 <input v-model="row.time" type="time"></label>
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
                      <svg class="travel-mode" viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                        <path v-if="option.value === '公共交通'" d="M5 14V6Q5 3 8 3H16Q19 3 19 6V14Q19 17 16 17H8Q5 17 5 14ZM5 11H19M12 4V11M8 14H8.2M16 14H15.8M9 17L5 21M15 17L19 21M8 19H16"/>
                        <path v-else-if="option.value === '驾车'" d="M3 17V12L6 6Q6.5 5 8 5H16Q17.5 5 18 6L21 12V17ZM4 11H20M6 14H8M16 14H18M5 17V19M19 17V19M3 9H4M20 9H21"/>
                        <path v-else d="M15 4A1.6 1.6 0 1 1 11.8 4A1.6 1.6 0 1 1 15 4ZM5 13L7 9L12 7L16 12L20 13M12 7L10 14L15 17L17 22M10 14L8 19L4 21"/>
                      </svg>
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
import PlanningProgress from '@/components/PlanningProgress.vue'
import type { TripFormData, TripProgressCity, TripTaskStage, TripHistoryItem, CityStay, DestinationCity } from '@/types'
import dayjs from 'dayjs'

type FormCity = Omit<CityStay, 'city' | 'map_city' | 'city_adcode'> & { key: number; destination?: DestinationCity }

type LandingFormData = {
  cities: FormCity[]
  start_date: string
  transportation: string
  accommodation: string
  preferences: string[]
  free_text_input: string
}

const wideAtStart = window.matchMedia('(min-width: 960px)').matches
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

const clearConfirmedHotel = (item: FormCity) => {
  if (!item.booked_hotel_poi_id) return
  item.booked_hotel = ''
  item.booked_hotel_poi_id = undefined
}

function openDeparturePicker(event: MouseEvent) {
  const field = event.currentTarget as HTMLInputElement
  try { field.showPicker?.() } catch { /* Fall back to the native tap behavior. */ }
}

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

    const citiesPayload: CityStay[] = validCities.map(cs => ({ city: cs.destination!.name, city_adcode: cs.destination!.adcode, days: cs.days || 1, booked_hotel: cs.booked_hotel?.trim() || '', booked_hotel_poi_id: cs.booked_hotel_poi_id, arrival_station:cs.arrival_station || undefined, arrival_time:cs.arrival_time || undefined }))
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
.ot-agent-constraints .ot-constraint-check{display:flex;align-items:center;margin-bottom:10px}
.ot-constraint-check input{width:16px;height:16px}
@media(max-width:560px){.ot-fixed-row,.ot-agent-constraints>div{grid-template-columns:repeat(2,minmax(0,1fr))}}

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
.ot-home-form .ot-trip-field > :is(input, .ot-stepper, .ot-date-control) {
  display: block; width: 100%; min-width: 0; height: var(--trip-field-height);
  min-height: var(--trip-field-height); margin: 0;
}
.ot-home-form .ot-trip-field .ot-stepper { display: grid; }
/* The visible field owns the layout. iOS's native date widget only handles input;
   its intrinsic minimum size cannot stretch the form or overlay the day stepper. */
.ot-home-form .ot-departure-field .ot-date-control {
  position: relative; isolation: isolate; overflow: hidden;
  display: flex; align-items: center; justify-content: space-between; gap: 5px; padding-inline: 10px;
  border: 1px solid var(--form-border); border-radius: 8px; background: #fcfeff;
  color: var(--form-ink); cursor: pointer;
}
.ot-home-form .ot-date-copy {
  min-width: 0; font: 400 15px/1.25 var(--sans);
  font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.ot-home-form .ot-date-copy.is-empty { color: #526b82; }
.ot-home-form .ot-date-control svg { flex-shrink: 0; color: #3a648a; pointer-events: none; }
.ot-home-form .ot-date-control input[type="date"] {
  position: absolute; inset: 0; z-index: 1; display: block;
  width: 100%; height: 100%; min-width: 0; min-height: 0; max-width: 100%; max-height: 100%;
  opacity: 0; margin: 0; padding: 0; border: 0; cursor: pointer;
}
.ot-home-form .ot-date-control:focus-within {
  border-color: #5791bc; outline: 2px solid #5791bc; outline-offset: -1px;
}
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
