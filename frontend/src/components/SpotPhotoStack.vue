<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import PhotoCredit from '@/components/PhotoCredit.vue'
import type { SpotPhotoChoice } from '@/content/spotPhotoChoices'

const props = defineProps<{ items: SpotPhotoChoice[]; place: string; approximate?: boolean }>()
const emit = defineEmits<{ unavailable: [url: string] }>()
const active = ref('')
const shown = computed(() => props.items.findIndex(item => item.url === active.value))
watch(() => props.items, items => {
  if (!items.some(item => item.url === active.value)) active.value = items[0]?.url || ''
}, { immediate: true })
const current = computed(() => props.items[shown.value])
const stacked = computed(() => props.items.length > 1)
const layer = (i: number) => (i - Math.max(0, shown.value) + props.items.length) % props.items.length
function change(step: number) {
  if (!stacked.value) return
  const i = (Math.max(0, shown.value) + step + props.items.length) % props.items.length
  active.value = props.items[i]?.url || ''
}
let touch: { id: number; x: number; y: number } | undefined
function begin(event: PointerEvent) {
  if (!stacked.value || !event.isPrimary || event.pointerType === 'mouse' || (event.target as Element).closest('button')) return
  touch = { id: event.pointerId, x: event.clientX, y: event.clientY }
}
function end(event: PointerEvent) {
  if (!touch || touch.id !== event.pointerId) return
  const dx = event.clientX - touch.x, dy = event.clientY - touch.y
  touch = undefined
  if (Math.abs(dx) >= 36 && Math.abs(dx) > Math.abs(dy) * 1.25) change(dx < 0 ? 1 : -1)
}
</script>

<template>
  <figure v-if="current" class="ot-spot-photo spot-photo" :aria-label="place+'照片'">
    <div class="spot-deck" :class="{'is-stacked':stacked}" @pointerdown="begin" @pointerup="end" @pointercancel="touch=undefined"
      @keydown.left.prevent="change(-1)" @keydown.right.prevent="change(1)">
      <div v-for="(photo,i) in items" :key="photo.url" class="spot-layer" :data-layer="layer(i)" :aria-hidden="photo.url!==active">
        <img class="ot-x-spotArt" :src="photo.url" :alt="photo.credit?.title || place" loading="lazy" decoding="async"
          draggable="false" referrerpolicy="no-referrer" @error="emit('unavailable',photo.url)">
      </div>
      <template v-if="stacked">
        <span class="spot-count" aria-live="polite" aria-atomic="true" :aria-label="'第 '+(shown+1)+' 张，共 '+items.length+' 张'">{{ shown+1 }} / {{ items.length }}</span>
        <button type="button" class="spot-next" :aria-label="place+'：下一张照片'" @click="change(1)">
          <svg viewBox="0 0 20 20" width="17" height="17" fill="none" aria-hidden="true"><path d="m8 5 5 5-5 5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </button>
      </template>
    </div>
    <figcaption v-if="current.credit"><PhotoCredit :photo="current.credit" /></figcaption>
    <figcaption v-else-if="current.kind==='amap'">{{ approximate ? '候选地点配图 · 高德地图' : '景点照片 · 高德地图' }}</figcaption>
    <figcaption v-else>行程来源配图 · 未独立核对地点</figcaption>
  </figure>
</template>

<style scoped>
.ot .spot-photo{overflow:visible;min-width:0}
.spot-deck{display:grid;position:relative;isolation:isolate;touch-action:pan-y pinch-zoom;min-width:0}
.spot-deck.is-stacked{padding:3px 11px 7px 0}
.spot-layer{grid-area:1/1;min-width:0;align-self:start;transition:transform .24s ease-out;pointer-events:none;border-radius:9px;background:#dfeaf0}
.spot-layer[data-layer="0"]{z-index:3;transform:translate(0,0)}
.spot-layer[data-layer="1"]{z-index:2;transform:translate(5px,3px) rotate(2deg);outline:1px solid #ffffffc9}
.spot-layer[data-layer="2"]{z-index:1;transform:translate(9px,6px) rotate(3deg);outline:1px solid #ffffffc9}
.spot-deck.is-stacked .spot-layer{box-shadow:0 3px 9px #2d49662e}
.ot .ot-x-spot .spot-layer img{display:block;width:100%;border-radius:9px;aspect-ratio:8/5;object-fit:cover}
.spot-count,.spot-next{position:absolute;z-index:4;color:#fff;background:#173550ce;border:1px solid #ffffff80}
.spot-count{left:7px;bottom:14px;border-radius:999px;padding:1px 7px;font:700 11px/1.65 system-ui;font-variant-numeric:tabular-nums;pointer-events:none}
.spot-next{right:16px;top:50%;transform:translateY(-50%);display:grid;place-items:center;width:37px;height:37px;border-radius:50%;cursor:pointer;padding:0}
.spot-next:hover{background:#245d8e}
.spot-next:focus-visible{outline:2px solid #fff;outline-offset:2px}
@media(max-width:680px){.spot-next{width:44px;height:44px}}
@media(prefers-reduced-motion:reduce){.spot-layer{transition:none}}
</style>
