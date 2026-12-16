<script setup lang="ts">
import TravelIcon from '@/components/TravelIcon.vue'
import { computed, ref, useId, watch } from 'vue'
import type { RouteLeg } from '@/types'
import { routeModeText, taxiEstimateText } from '@/content/routeModeText'

const props = defineProps<{
  leg?: RouteLeg
  selected: boolean
  from: string
  to: string
  issue: string
  directions?: string
}>()
const isVerified = computed(() => props.leg?.status === 'verified')
const steps = computed(() => isVerified.value && props.leg?.mode === 'transit' ? props.leg.steps ?? [] : [])
const detailsOpen = ref(false)
const detailsId = useId()
watch(() => props.selected, (selected) => { if (!selected) detailsOpen.value = false })
const shortLine = (label: string) => {
  // Route directions may themselves contain parentheses, e.g. 北区汽车站(中山北路).
  return label.replace(/[（(].*(?:--|—|→).*[）)]$/, '').trim() || label
}
const vehicles = computed(() => steps.value.filter(step => step.label !== '步行')
  .map(step => shortLine(step.label)).filter((line,i,all) => i === 0 || line !== all[i-1]))
const routeLineup = computed(() => vehicles.value.slice(0,2).join(' → ') +
  (vehicles.value.length > 2 ? ' 等 ' + vehicles.value.length + ' 段' : ''))
const minutes = (seconds: number) => Math.ceil(seconds / 60)
</script>

<template>
  <div class="ot-map-hop-card" :class="{ 'is-current-leg': selected }">
    <div v-if="selected" class="ot-map-leg-label">
      <span class="ot-map-leg-kicker">到达路段</span>
      <strong>{{ from }} <span aria-hidden="true">→</span><span class="ot-map-sr"> 至 </span> {{ to }}</strong>
    </div>
    <div v-if="isVerified && leg" class="ot-map-hop-meta">
      <span class="ot-map-hop-mode" :class="{ 'is-fallback': leg.requested_mode === 'transit' && leg.mode === 'driving' }"><TravelIcon :kind="leg.mode" /> {{ routeModeText(leg) }}</span>
      <span v-if="leg.duration_s != null">· {{ minutes(leg.duration_s) }} 分钟</span>
      <span v-if="leg.distance_m != null">· {{ (leg.distance_m / 1000).toFixed(1) }} 公里</span>
      <span class="trip-fare" v-if="taxiEstimateText(leg)" title="高德估算，非实时下单价">· {{ taxiEstimateText(leg) }}</span>
    </div>
    <span v-else class="ot-map-hop-empty">{{ issue || '路线未核验' }}</span>
    <p v-if="selected && routeLineup" class="ot-map-lineup">{{ routeLineup }}</p>
    <p v-if="selected && isVerified && leg?.transit_departure_at" class="ot-map-lineup">按计划出发 {{ leg.transit_departure_at.split('T')[1] }} 查询，班次以当天为准</p>
    <p v-if="selected && leg?.taxi_reason && isVerified" class="ot-map-lineup">
      <template v-if="leg.transit_duration_s">公交约 {{ minutes(leg.transit_duration_s) }} 分钟 · </template>
      <template v-else>公交暂未核验 · </template>高德驾车估时，不含等车<template v-if="taxiEstimateText(leg)"> · 费用非实时下单价</template>
    </p>
    <p v-if="selected && leg?.schedule_conflict" class="ot-map-leg-warning">换乘前留足时间</p>
    <div v-if="selected && (steps.length || directions)" class="ot-map-leg-actions">
      <button v-if="steps.length" type="button" class="ot-map-leg-action ot-map-leg-toggle"
        :aria-expanded="detailsOpen" :aria-controls="detailsId" @click="detailsOpen = !detailsOpen">
        {{ detailsOpen ? '收起换乘' : '查看换乘' }}
        <svg aria-hidden="true" width="13" height="13" viewBox="0 0 16 16"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </button>
      <a v-if="directions" :href="directions" class="ot-map-leg-action ot-map-leg-nav" target="_blank" rel="noopener noreferrer"
        :aria-label="'在高德打开从' + from + '到' + to + '的路线'">{{ isVerified ? '高德导航' : '到高德查路线' }} <span aria-hidden="true">↗</span></a>
    </div>
    <ol v-if="selected && steps.length" v-show="detailsOpen" :id="detailsId" class="ot-map-leg-steps">
      <li v-for="(step, index) in steps" :key="index">
        <div><b>{{ step.label }}</b>
          <small v-if="step.departure || step.arrival">{{ [step.departure,step.arrival].filter(Boolean).join(' → ') }}</small>
        </div>
        <small v-if="step.duration_s != null" class="ot-map-step-time">{{ minutes(step.duration_s) }} 分钟</small>
      </li>
    </ol>
  </div>
</template>
