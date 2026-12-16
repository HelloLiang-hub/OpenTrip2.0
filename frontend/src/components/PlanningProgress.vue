<script setup lang="ts">
import { computed } from 'vue'
import type { TripProgressCity, TripTaskStage } from '@/types'

const props = defineProps<{
  stage: TripTaskStage
  percent: number
  city?: TripProgressCity
  error?: string
  detail?: string
}>()
const emit = defineEmits<{ back: [] }>()
const phases = computed(() => [
  { key:'attraction_search', title:'收集攻略、天气和住宿资料', source:'Tavily / 高德' },
  { key:'planning', title:'编排行程', source:'规划 Agent' },
  { key:'routing', title:'核验交通路线', source:'高德地图' },
  { key:'repair', title:'按核验结果修正', source:'规划 Agent' },
  { key:'finalizing', title:'整理路书和顺路建议', source:'行程核验' },
])
const current = computed(() => props.stage === 'completed' ? phases.value.length :
  phases.value.findIndex(phase => phase.key === props.stage))
const caption = computed(() => props.error ? '规划未完成' : props.stage === 'completed' ? '路书已生成' :
  phases.value[current.value]?.title || (props.stage==='queued'?'已排队，等待开始':'准备规划'))
const context = computed(() => props.city?.name && current.value >= 0 && current.value <= 2 ? props.city.name : '')
const pct = computed(() => Math.min(100, Math.max(0, Math.round(props.percent))))
const state = (index: number) => index < current.value ? 'done' :
  index === current.value ? (props.error ? 'paused' : 'active') : 'waiting'
</script>

<template>
  <section class="ot-plan-progress" aria-labelledby="ot-plan-progress-title">
    <header class="ot-plan-progress-head">
      <div>
        <div class="ot-plan-progress-meta">
          <svg v-if="!error" class="planning-mark" width="34" height="34" viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-linecap="round" aria-hidden="true">
            <path pathLength="1" d="M41.6 12.2A22 22 0 1 0 51.1 43" stroke-width="5.7"/>
            <path pathLength="1" d="M19 40c0-7 5-12 11-10 5 2 5 8 10 7 4-1 6-7 8-14" stroke-width="5.3"/>
            <circle cx="54.4" cy="15.8" r="4.05" fill="#ec875c" stroke="none"/>
          </svg>
          规划进度<template v-if="context && city && city.total > 1"> · 城市 {{ city.index }}/{{ city.total }}</template></div>
        <div role="status"><h2 id="ot-plan-progress-title">{{ caption }}<span v-if="context && !error"> · {{ context }}</span></h2></div>
      </div>
      <span class="ot-plan-pct" aria-hidden="true">{{ pct }}<small>%</small></span>
    </header>
    <p v-if="detail && !error" class="ot-plan-progress-meta">{{ detail }}</p>
    <div class="ot-plan-meter" :class="{ 'is-running': !error && stage !== 'completed' }" role="progressbar"
      aria-label="行程规划阶段进度" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="pct">
      <div class="ot-plan-meter-fill" :style="{width:pct+'%'}"></div>
    </div>
    <ol class="ot-plan-stages" aria-label="规划步骤">
      <li v-for="(phase, i) in phases" :key="phase.key" class="ot-plan-stage" :data-state="state(i)" :aria-current="current === i ? 'step' : undefined">
        <span class="ot-plan-stage-node" aria-hidden="true">
          <svg v-if="state(i) === 'done'" viewBox="0 0 16 16" width="14" height="14" fill="none"><path d="m3 8 3 3 7-7" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>
          <span v-else>{{ i + 1 }}</span>
        </span>
        <span class="ot-plan-stage-title">{{ phase.title }}</span>
        <small class="ot-plan-stage-source" v-if="state(i) === 'active'">{{ phase.source }}</small>
        <span class="ot-plan-stage-state" :class="{ 'ot-plan-stage-dot': state(i)==='active' }">
          {{ state(i) === 'done' ? '已处理' : state(i) === 'active' ? '进行中' : state(i) === 'paused' ? '未完成' : '待开始' }}
        </span>
      </li>
    </ol>
    <div v-if="error" class="ot-plan-progress-error">
      <p role="alert">{{ error }}</p><button type="button" class="ot-lite" @click="emit('back')">返回表单</button>
    </div>
  </section>
</template>

<style scoped>
.ot-plan-progress-head .ot-plan-progress-meta {display:flex;align-items:center;gap:6px;margin-bottom:8px;font-size:14px}
.planning-mark {color:var(--ocean)}
@media (prefers-reduced-motion:no-preference) {
  .planning-mark path {stroke-dasharray:1;animation:trace 650ms ease-out both}
  .planning-mark path + path {animation-delay:500ms}
  .planning-mark circle {animation:arrive 280ms 1s ease-out both;transform-box:fill-box;transform-origin:center}
  @keyframes trace {from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
  @keyframes arrive {from{transform:scale(0)}75%{transform:scale(1.2)}to{transform:scale(1)}}
}
.ot-plan-progress{--p-ink:#193e60;--p-muted:#4b657d;--p-blue:#245d92;min-width:0}
.ot-plan-progress-head{display:flex;align-items:end;justify-content:space-between;gap:8px}
.ot-plan-progress-meta{font-size:12px;font-weight:700;color:var(--p-muted)}
.ot-plan-progress-head h2{font-size:clamp(19px,3vw,24px);line-height:1.28;letter-spacing:-.026em;color:var(--p-ink);overflow-wrap:anywhere}
.ot-plan-progress-head h2 span{font-size:.69em;font-weight:650;color:var(--p-muted);letter-spacing:0}
.ot-plan-pct{font-size:31px;line-height:1;font-weight:760;font-variant-numeric:tabular-nums;letter-spacing:-.055em;white-space:nowrap;color:var(--p-blue)}
.ot-plan-pct small{font-size:13px;margin-left:3px;letter-spacing:0}
.ot-plan-meter{position:relative;height:6px;margin:13px 0 16px;overflow:hidden;border-radius:4px;background:#dceaf6}
.ot-plan-meter-fill{height:100%;overflow:hidden;border-radius:inherit;background:linear-gradient(90deg,#a5d7f7,#4c93d1);position:relative}
.ot-plan-stages{margin:0;padding:0;list-style:none}
.ot-plan-stage{position:relative;display:grid;grid-template-columns:24px auto minmax(0,1fr) auto;align-items:center;gap:7px;min-height:44px;padding:4px 8px;
  border:1px solid transparent;border-radius:8px;color:var(--p-ink)}
.ot-plan-stage:not(:last-child)::after{content:"";position:absolute;left:19px;top:calc(50% + 12px);height:20px;border-left:1px solid #c4d9eb;pointer-events:none}
.ot-plan-stage[data-state="active"]{background:var(--trip-tint)}
.ot-plan-stage-node{display:grid;place-items:center;width:23px;height:23px;border-radius:50%;border:1px solid #c3d8ea;background:#fff;color:#375b79;font-size:11px;font-weight:720}
.ot-plan-stage[data-state="done"] .ot-plan-stage-node{color:#2f6898;background:#e5f2fc;border-color:#c5dcee}
.ot-plan-stage[data-state="active"] .ot-plan-stage-node{color:#153f64;background:#c8e9ff;border-color:#76aed9}
.ot-plan-stage-title{font-size:14px;font-weight:600}
.ot-plan-stage-state{grid-column:4;color:var(--p-muted);font-size:12px;white-space:nowrap}
.ot-plan-stage-source{font-size:11px;color:var(--p-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ot-plan-stage-dot{color:#225582;font-weight:720}
.ot-plan-progress-error{margin-top:12px;padding-top:10px;border-top:1px solid #cdddeb;display:grid;justify-items:start;gap:8px}
.ot-plan-progress-error p{font-size:13px;color:#873326;overflow-wrap:anywhere}
@media(prefers-reduced-motion:no-preference){
  .ot-plan-meter-fill{transition:width 370ms cubic-bezier(.25,.65,.25,1)}
  .ot-plan-meter.is-running .ot-plan-meter-fill::after{content:"";position:absolute;inset:0;background:linear-gradient(100deg,transparent,#fff9,transparent);animation:ot-plan-light 2.7s ease-in-out infinite}
  .ot-plan-stage[data-state="active"] .ot-plan-stage-node{animation:ot-plan-pulse 2.4s ease-out infinite}
  @keyframes ot-plan-light{0%{transform:translateX(-100%)}66%,100%{transform:translateX(100%)}}
  @keyframes ot-plan-pulse{0%,90%,100%{box-shadow:0 0 0 0 #58a7e700}45%{box-shadow:0 0 0 4px #58a7e744}}
}
</style>
