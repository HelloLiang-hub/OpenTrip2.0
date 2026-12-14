<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CalendarOutlined, EnvironmentOutlined, DownloadOutlined, LeftOutlined, RightOutlined } from '@ant-design/icons-vue'
import RoadbookCover from './RoadbookCover.vue'
import PhotoCredit from './PhotoCredit.vue'
import type { SpotPhotoChoice } from '@/content/spotPhotoChoices'
import type { TripPlan } from '@/types'

const props = defineProps<{ plan: TripPlan; duration: string; stops: number; photos: (SpotPhotoChoice & {place:string})[] }>()
defineEmits<{ download: [event: MouseEvent]; missing: [url:string] }>()
const index = ref(0)
const current = computed(() => props.photos[index.value])
watch(() => props.photos, () => index.value = 0)
function move(direction:number) {
  const n = props.photos.length
  if (n) index.value = (index.value + direction + n) % n
}
let swipe: { x:number; y:number; id:number } | undefined
function startSwipe(event: PointerEvent) {
  if (event.isPrimary && event.pointerType !== 'mouse') swipe = { x:event.clientX, y:event.clientY, id:event.pointerId }
}
function endSwipe(event: PointerEvent) {
  if (!swipe || event.pointerId !== swipe.id) return
  const dx = event.clientX - swipe.x
  const dy = event.clientY - swipe.y
  swipe = undefined
  if (Math.abs(dx) > 38 && Math.abs(dx) > Math.abs(dy)*1.3) move(dx < 0 ? 1 : -1)
}
const date = (value:string) => value.replace(/-/g, '.')
</script>
<template>
  <header class="folio">
    <div class="folio-art" @keydown.left.prevent="move(-1)" @keydown.right.prevent="move(1)">
      <template v-if="current">
        <img :key="current.url" class="folio-image" draggable="false" @pointerdown="startSwipe" @pointerup="endSwipe" @pointercancel="swipe=undefined"
          :src="current.url" :alt="current.place" fetchpriority="high" referrerpolicy="no-referrer" @error="$emit('missing', ($event.target as HTMLImageElement).getAttribute('src') || '')">
        <div class="folio-source">
          <PhotoCredit v-if="current.credit" :photo="current.credit" />
          <span v-else>{{ current.place }} · 高德地图</span>
        </div>
        <div v-if="photos.length>1" class="folio-controls">
          <button type="button" aria-label="上一张封面" @click="move(-1)"><LeftOutlined /></button>
          <span aria-live="polite">{{ index+1 }} / {{ photos.length }}</span>
          <button type="button" aria-label="下一张封面" @click="move(1)"><RightOutlined /></button>
        </div>
      </template>
      <template v-else>
        <RoadbookCover />
        <span class="folio-source">生成风景 · 非实景</span>
      </template>
    </div>
    <div class="folio-copy">
      <p class="folio-edition"><span></span> OPENTRIP &nbsp; / &nbsp; {{ plan.start_date.slice(0,4) }}</p>
      <h1 :class="{long:(plan.cities?.join(' → ') || plan.city).length>7}">{{ plan.cities?.length ? plan.cities.join(' → ') : plan.city }}</h1>
      <div class="folio-meta">
        <span><CalendarOutlined />{{ date(plan.start_date) }}<template v-if="plan.start_date !== plan.end_date"> — {{ date(plan.end_date).slice(plan.end_date.slice(0,4)===plan.start_date.slice(0,4)?5:0) }}</template></span>
        <span><EnvironmentOutlined />{{ stops }} 处景点</span>
      </div>
      <div class="folio-bottom">
        <strong>{{ duration }}旅行路书</strong>
        <button type="button" @click="$emit('download',$event)"><DownloadOutlined />导出图片</button>
      </div>
    </div>
  </header>
</template>
<style scoped>
.folio {display:grid;grid-template-columns:39% 61%;background:#103747;color:#fffdf6;border-radius:22px;overflow:hidden;box-shadow:0 8px 24px #20374712}
.folio-copy {grid-area:1/1;display:flex;flex-direction:column;justify-content:center;padding:clamp(24px,3vw,42px);min-width:0}
.folio .folio-edition {display:flex;align-items:center;gap:10px;color:#edd7a8;font:600 11px/1.4 system-ui;letter-spacing:.18em}
.folio-edition span {width:28px;height:2px;background:currentColor}
.ot .folio h1 {margin:18px 0;color:inherit;font:700 clamp(44px,4.8vw,74px)/1.1 var(--serif);overflow-wrap:anywhere;text-wrap:balance}
.ot .folio h1.long {font-size:clamp(28px,3vw,44px)}
.folio-meta,.folio-meta span,.folio-bottom,.folio-bottom button {display:flex;align-items:center}
.folio-meta {flex-wrap:wrap;gap:8px 18px;color:#e4edf0;font-size:14px;font-variant-numeric:tabular-nums}
.folio-meta span,.folio-bottom button {gap:7px}
.folio-bottom {justify-content:space-between;gap:8px;margin-top:24px;padding-top:16px;border-top:1px solid #ffffff40;flex-wrap:wrap}
.folio-bottom strong {font-size:17px;letter-spacing:.04em}
.folio-bottom button {min-height:44px;padding-inline:14px;border:1px solid #ffffff6b;background:#ffffff10;border-radius:26px;font-size:14px}
.folio-bottom button:hover,.folio-controls button:hover {background:#ffffff30}
.folio-art {position:relative;isolation:isolate;min-height:290px;overflow:hidden;background:#1f4b5c}
.folio-art :deep(.ot-cover-frames) {z-index:0}
.folio-art :deep(.ot-cover-frames::after) {background:linear-gradient(transparent 70%,#071c3266)}
.folio-art :deep(.ot-cover-motion) {width:44px;height:44px;border-radius:50%}
.folio-image {touch-action:pan-y pinch-zoom;position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.folio-source {position:absolute;inset:auto 0 0;padding:44px 18px 14px;background:linear-gradient(transparent,#061a2eaf);color:white;font-size:11px;pointer-events:none}
.folio-source :deep(a) {color:white;display:inline;font-size:11px;pointer-events:auto;text-decoration:underline;text-underline-offset:3px}
.folio-controls {position:absolute;top:14px;right:14px;border-radius:30px;display:flex;align-items:center;background:#071e30b8;font:600 13px system-ui;backdrop-filter:blur(8px)}
.folio-controls button {display:grid;place-items:center;width:44px;height:44px;border:none;background:none;border-radius:50%}
.folio button {color:inherit}
.folio button:focus-visible {outline-color:#fff;outline-offset:-3px}
@media(max-width:900px){.folio {grid-template-columns:45% 55%}}
@media(max-width:700px){
 .folio {display:flex;flex-direction:column;border-radius:18px}
 .folio-art {min-height:0;height:clamp(158px,47vw,250px)}
 .folio-copy {padding:18px 18px 12px;position:relative}
 .folio .folio-edition {font-size:10px}
 .ot .folio h1 {font-size:36px;margin:8px 0 10px}
 .ot .folio h1.long {font-size:26px}
 .folio-meta {font-size:13px;gap:6px 14px}
 .folio-bottom {padding-top:8px;margin-top:14px}
 .folio-bottom strong {font-size:15px}
 .folio-source {padding:25px 14px 9px}
 .folio-controls {top:9px;right:9px}
}
@media(prefers-reduced-motion:no-preference){
 .folio-image {animation:reframe .45s ease-out}
 .folio button {transition:transform .18s,background .18s}
 .folio button:active {transform:scale(.94)}
 @keyframes reframe {from{opacity:.6;transform:scale(1.025)}}
}
</style>
