<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

const frames = [
  { src:'/art/roadbook-reflection.webp', phone:'/art/roadbook-cover-alpine-phone.webp' },
  { src:'/art/roadbook-mist.webp', phone:'/art/roadbook-cover-meadow-phone.webp' },
  { src:'/art/roadbook-river-valley.webp', phone:'/art/roadbook-river-valley-mobile.webp' },
] as const
const phoneQuery = '(max-width: 690px)'
const phone = ref(false)
const root = ref<HTMLElement>()
const current = ref(0)
const previous = ref(-1)
const wanted = ref<number>()
const requestedThrough = ref(0)
const ready = reactive(new Set<number>())
const unavailable = reactive(new Set<number>())
const inView = ref(false)
const foreground = ref(true)
const stillOnly = ref(false)
const paused = ref(false)
const failed = ref(false)
const ended = computed(() => !phone.value && current.value === frames.length - 1)
const action = computed(() => ended.value ? '重播封面动效' : paused.value ? '继续封面动效' : '暂停封面动效')
const canAdvance = computed(() => inView.value && foreground.value && !stillOnly.value && !paused.value && !failed.value)
let media: MediaQueryList | undefined
let layout: MediaQueryList | undefined
let observer: IntersectionObserver | undefined
let timer: number | undefined
let alive = true

function stopTimer() {
  if (timer !== undefined) window.clearTimeout(timer)
  timer = undefined
}
function nextFrame() {
  for (let step = 1; step < frames.length; step++) {
    const candidate = current.value + step
    if (!phone.value && candidate >= frames.length) return undefined
    const index = candidate % frames.length
    if (!unavailable.has(index)) return index
  }
  return undefined
}
function schedule() {
  stopTimer()
  if (!canAdvance.value || ended.value || wanted.value !== undefined) return
  const next = nextFrame()
  if (next === undefined) return
  // Load the next banner at low priority while the current one is on screen.
  requestedThrough.value = Math.max(requestedThrough.value, next)
  timer = window.setTimeout(() => {
    timer = undefined
    if (!canAdvance.value) return
    if (unavailable.has(next)) { schedule(); return }
    wanted.value = next
    revealIfReady()
  }, phone.value ? 9000 : 8000)
}
function revealIfReady() {
  if (!alive || wanted.value === undefined || !canAdvance.value || !ready.has(wanted.value)) return
  previous.value = current.value
  current.value = wanted.value
  wanted.value = undefined
  schedule()
}
async function onLoad(index:number, event:Event) {
  const img = event.target as HTMLImageElement
  try { await img.decode() } catch { if (!img.naturalWidth) return }
  if (!alive) return
  ready.add(index)
  revealIfReady()
}
function onError(index:number) {
  unavailable.add(index)
  ready.delete(index)
  if (index === wanted.value) wanted.value = undefined
  if (phone.value) schedule()
  else if (index > 0) {
    failed.value = true
    stopTimer()
  }
}
function syncLayout() {
  phone.value = !!layout?.matches
  failed.value = false
  unavailable.clear()
  wanted.value = undefined
  schedule()
}
function syncVisibility() { foreground.value = document.visibilityState !== 'hidden' }
function syncMotion() {
  const connection = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection
  stillOnly.value = !!(media?.matches || connection?.saveData)
  if (stillOnly.value) {
    current.value = 0
    previous.value = -1
    wanted.value = undefined
  }
}
function toggle() {
  if (ended.value) {
    previous.value = current.value
    current.value = 0
    wanted.value = undefined
    paused.value = false
    schedule()
  } else paused.value = !paused.value
}
watch(canAdvance, active => {
  if (active) {
    revealIfReady()
    if (timer === undefined) schedule()
  } else stopTimer()
})
onMounted(() => {
  layout = window.matchMedia(phoneQuery)
  phone.value = layout.matches
  layout.addEventListener('change', syncLayout)
  media = window.matchMedia('(prefers-reduced-motion: reduce)')
  media.addEventListener('change', syncMotion)
  syncMotion()
  syncVisibility()
  document.addEventListener('visibilitychange', syncVisibility)
  if (root.value && 'IntersectionObserver' in window) {
    observer = new IntersectionObserver(([entry]) => {
      inView.value = entry.isIntersecting && entry.intersectionRatio >= .35
    }, {threshold:[0,.35,1]})
    observer.observe(root.value)
  } else inView.value = true
})
onBeforeUnmount(() => {
  alive = false
  stopTimer()
  observer?.disconnect()
  media?.removeEventListener('change', syncMotion)
  layout?.removeEventListener('change', syncLayout)
  document.removeEventListener('visibilitychange', syncVisibility)
})
</script>

<template>
  <figure class="ot-cover-frames" ref="root" aria-hidden="true" :data-frame="current">
    <picture v-for="(frame,index) in frames.slice(0,requestedThrough + 1)" :key="frame.src"
      :class="{ 'is-current': index === current, 'was-current': index === previous }">
      <source media="(max-width:690px)" :srcset="frame.phone">
      <img :src="frame.src" alt="" :fetchpriority="index === 0 ? 'high' : 'low'" decoding="async"
        @load="onLoad(index,$event)" @error="onError(index)">
    </picture>
  </figure>
  <button v-if="!stillOnly && !failed" type="button" class="ot-cover-motion" :aria-label="action" :title="action" @click="toggle">
    <svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path v-if="ended" d="M5 7a5.5 5.5 0 1 1-.3 5M5 3v4h4"/>
      <path v-else-if="paused" d="m7 5 8 5-8 5z"/>
      <path v-else d="M7 5v10m6-10v10"/>
    </svg>
  </button>
</template>

<style scoped>
.ot-cover-frames {
  position:absolute;inset:0;z-index:-1;margin:0;overflow:hidden;pointer-events:none;
  border-radius:inherit;background:#142f48;box-shadow:0 5px 16px #122d3d29;
}
.ot-cover-frames picture {
  position:absolute;inset:0;display:block;opacity:0;
}
.ot-cover-frames picture.was-current {opacity:1;z-index:0}
.ot-cover-frames picture.is-current {opacity:1;z-index:1;transition:opacity 1.5s ease-in-out}
.ot-cover-frames img {display:block;width:100%;height:100%;object-fit:cover;object-position:center 51%}
.ot-cover-frames::after {
  position:absolute;inset:0;z-index:2;content:"";
  background:
    linear-gradient(90deg,#0b233bf2 0%,#102d46c9 34%,#112f4718 82%),
    linear-gradient(0deg,#0d2d4487,transparent 54%);
}
.ot-cover-motion {
  position:absolute;z-index:2;top:12px;right:12px;display:grid;place-items:center;
  width:32px;height:32px;padding:0;border-radius:7px;
  color:#f4f9ff;background:#132f4bcc;border:1px solid #d6e9fa61;
}
.ot-cover-motion:hover {background:#1e4469;border-color:#e0eefdba}
.ot-cover-motion:focus-visible {outline:2px solid #eff8ff;outline-offset:2px}
@media(max-width:690px) {
  .ot-cover-frames picture.is-current {transition-duration:1.15s}
  .ot-cover-frames img {object-position:57% 50%}
  .ot-cover-frames::after {
    background:linear-gradient(90deg,#0b233b9a,#112f471f 94%),linear-gradient(0deg,#0a22379a,transparent 77%);
  }
  .ot-cover-motion {top:5px;right:5px;width:44px;height:44px;border:0;background:none;isolation:isolate}
  .ot-cover-motion::before {content:"";position:absolute;inset:6px;z-index:-1;border:1px solid #d6e9fa61;border-radius:7px;background:#132f4bc4}
  .ot-cover-motion:hover {background:none}
  .ot-cover-motion:hover::before {background:#1e4469}
}
@media(prefers-reduced-motion:reduce) {
  .ot-cover-frames picture.is-current {transition:none}
  .ot-cover-motion {display:none}
}
</style>
