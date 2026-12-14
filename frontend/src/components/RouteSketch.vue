<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { mapPalette } from '@/content/mapPalette'
import { nearbyMarkers, type NearbyResults } from '@/content/nearbyMarkers'
type XY=[number,number]
// Compensate for SVG scaling on a narrow phone or a resized map.
const sketch = ref<SVGSVGElement>()
const markerScale = ref(1)
let observer: ResizeObserver | undefined
onMounted(() => {
  if (!sketch.value || typeof ResizeObserver === 'undefined') return
  observer = new ResizeObserver(([entry]) => {
    if (!entry) return
    const {width,height} = entry.contentRect
    if (width && height) markerScale.value = Math.min(3, Math.max(1,760/width,420/height))
  })
  observer.observe(sketch.value)
})
onBeforeUnmount(() => observer?.disconnect())
const props=defineProps<{points:{name:string;index:number;xy:XY}[]; paths:{index:number;xy:XY[];mode:string}[]; active:number|null; activeLeg:number|null; note:string; nearby: NearbyResults | null; nearbySelection: string | null}>()
const emit = defineEmits<{ select: [index: number]; 'focus-nearby': [string] }>()
const nearbyPlaces = computed(() => (props.nearby?.items || []).flatMap(item => item.location
  ? [{ ...item, xy: [item.location.longitude, item.location.latitude] as XY }] : []))
const nearbyStyle = computed(() => props.nearby ? nearbyMarkers[props.nearby.kind] : null)
const plotted = computed(() => {
  const groups = new Map<string, { name: string; indices: number[]; xy: XY }>()
  for (const point of props.points) {
    const key = point.xy.join(',')
    const group = groups.get(key)
    if (group) group.indices.push(point.index)
    else groups.set(key, { name: point.name, indices: [point.index], xy: point.xy })
  }
  return [...groups.values()]
})
const pointSelected = (point: (typeof plotted.value)[number]) => props.active !== null && point.indices.includes(props.active)
const selectPoint = (point: (typeof plotted.value)[number]) => emit('select', point.indices[0])
const extent=computed(()=>{
  const xy=[...props.points.map(p=>p.xy),...props.paths.flatMap(p=>p.xy),...nearbyPlaces.value.map(p=>p.xy)]
  if(!xy.length) return null
  const xs=xy.map(p=>p[0]), ys=xy.map(p=>p[1])
  const minX=Math.min(...xs), maxX=Math.max(...xs), minY=Math.min(...ys), maxY=Math.max(...ys)
  return {cx:(minX+maxX)/2,cy:(minY+maxY)/2,scale:Math.min(580/Math.max(maxX-minX,0.001),280/Math.max(maxY-minY,0.001))}
})
function project(xy: XY): XY {
  const e=extent.value
  return e ? [380+(xy[0]-e.cx)*e.scale,210-(xy[1]-e.cy)*e.scale] : [380,210]
}
</script>

<template>
  <div class="ot-route-sketch">
    <svg ref="sketch" viewBox="0 0 760 420" preserveAspectRatio="xMidYMid meet" :aria-hidden="!extent" :aria-label="extent ? '仅根据已核验坐标绘制的路线示意' : undefined">
      <defs>
        <pattern id="ot-sketch-blocks" width="74" height="58" patternTransform="rotate(9)" patternUnits="userSpaceOnUse">
          <rect width="74" height="58" fill="#f0f0e7"/><path d="M0 0h74M0 0v58" stroke="#fffef9" stroke-width="8"/><path d="M36 0v58M0 27h74" stroke="#f9faf3" stroke-width="3"/>
        </pattern>
      </defs>
      <rect width="760" height="420" fill="url(#ot-sketch-blocks)"/>
      <path d="M-20 342Q163 343 260 388t282 40l80 26H-20Z" fill="#dce9da" opacity=".74"/>
      <path d="M-12 64Q153 80 245 104T543 79t240-43" fill="none" stroke="#b7d5e9" stroke-width="18" opacity=".7"/>
      <path d="M-30 286L800 184M333 -20L243 460" fill="none" stroke="#fffef8" stroke-width="9"/>
      <g v-for="path in paths" :key="'path-'+path.index">
        <polyline v-if="active === null || activeLeg === path.index" :points="path.xy.map(v=>project(v).join(',')).join(' ')" fill="none" stroke="white" :stroke-width="activeLeg === path.index ? 12 : 8" stroke-linecap="round" stroke-linejoin="round"/>
        <polyline :points="path.xy.map(v=>project(v).join(',')).join(' ')" fill="none"
          :stroke="activeLeg === path.index ? mapPalette.focusedRoute : active === null ? mapPalette.route : mapPalette.mutedRoute"
          :stroke-width="activeLeg === path.index ? 7 : 4" :opacity="active === 0 ? 0 : active !== null && activeLeg !== path.index ? .3 : 1"
          stroke-linejoin="round" stroke-linecap="round"/>
      </g>
      <template v-for="path in paths" :key="'tracer-'+path.index">
        <circle v-if="activeLeg === path.index" class="ot-sketch-tracer" r="6" fill="#4b9dd8" stroke="white" stroke-width="3" opacity="0">
          <animate attributeName="opacity" values="1;1;0" keyTimes="0;0.9;1" dur="1700ms" />
          <animateMotion :path="'M'+path.xy.map(v=>project(v).join(' ')).join(' L')" dur="1700ms" />
        </circle>
      </template>
      <template v-if="nearbyStyle">
        <g v-for="place in nearbyPlaces" :key="'nearby-'+place.id" :transform="'translate('+project(place.xy).join(' ')+')'"
          class="ot-sketch-nearby" role="button" tabindex="0" :aria-label="nearbyStyle.label + '：' + place.name"
          :aria-pressed="nearbySelection === place.id" @click="emit('focus-nearby', place.id)"
          @keydown.enter.prevent="emit('focus-nearby', place.id)" @keydown.space.prevent="emit('focus-nearby', place.id)">
          <title>{{ place.name }}</title>
          <circle :r="nearbySelection === place.id ? 13 : 10" :fill="nearbyStyle.fill" :stroke="nearbyStyle.ink" stroke-width="1.5"/>
          <path :d="nearbyStyle.path" transform="translate(-7 -7) scale(.58)" fill="none" :stroke="nearbyStyle.ink" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
        </g>
      </template>
      <g v-for="(p,j) in plotted" :key="'point-'+j" :transform="'translate('+project(p.xy).join(' ')+') scale('+markerScale+')'" role="button" tabindex="0" :aria-label="p.name" :aria-pressed="pointSelected(p)" @click="selectPoint(p)" @keydown.enter.prevent="selectPoint(p)" @keydown.space.prevent="selectPoint(p)">
        <title>{{ p.name }}</title><circle r="22" fill="transparent"/><circle v-if="pointSelected(p)" class="ot-sketch-ring" r="22" :fill="mapPalette.halo" opacity=".42"/><circle :r="pointSelected(p) ? 17 : p.indices.length > 1 ? 16 : 13" :fill="pointSelected(p) ? mapPalette.focusedPin : p.indices.length > 1 ? mapPalette.hotel : mapPalette.pin" :stroke="pointSelected(p) ? mapPalette.focusedEdge : mapPalette.pinEdge" stroke-width="2"/>
        <text text-anchor="middle" y="4" :fill="pointSelected(p) ? 'white' : mapPalette.pinInk"  :font-size="pointSelected(p) ? 14 : 12" font-weight="800">{{ p.indices.map(i => i + 1).join('/') }}</text>
      </g>
    </svg>
    <p v-if="extent" class="ot-sketch-note">已核验坐标示意 · 不是底图，不用于导航</p>
    <div v-else class="ot-sketch-empty"><strong>暂未载入底图</strong><p>{{ note }}</p></div>
  </div>
</template>

<style scoped>
.ot-sketch-nearby {cursor:pointer}
.ot-sketch-nearby:focus-visible circle {stroke-width:3}
.ot-sketch-ring{animation:sketch-ring-in 550ms ease-out;transform-box:fill-box;transform-origin:center}
@keyframes sketch-ring-in{from{transform:scale(.6)}to{transform:scale(1)}}
@media(prefers-reduced-motion:reduce){.ot-sketch-tracer{display:none}.ot-sketch-ring{animation:none}}
</style>
