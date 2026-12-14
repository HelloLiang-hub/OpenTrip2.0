<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

const stops = [
  { name: '雪山', title: '雪线步道', time: '08:00', note: '趁晨雾未散，沿山脊看第一束光。', art: 'snow', alt: '晨光落在雪山和山脊步道上', x: 132, y: 124, leg: '' },
  { name: '草原', title: '高原草甸', time: '12:30', note: '下到草甸，在开阔处停一停。', art: 'grass', alt: '阳光下的高原草甸和蜿蜒小径', x: 294, y: 224, leg: 'M132 124 C212 131 219 224 294 224' },
  { name: '海边', title: '海岸岬角', time: '17:30', note: '沿海岸走到岬角，等日光落向海面。', art: 'sea', alt: '傍晚的海岸岬角与拍岸波浪', x: 450, y: 260, leg: 'M294 224 C353 224 365 300 450 260' },
] as const

const active = ref(0)
const root = ref<HTMLElement>()
const entered = ref(false)
let observer: IntersectionObserver | undefined

const number = (index: number) => String(index + 1).padStart(2, '0')
function select(index: number, focusCard = false) {
  active.value = index
  if (!focusCard) return
  const button = document.getElementById('intro-nature-stop-' + index)
  if (!button) return
  button.focus({ preventScroll: true })
  const bounds = button.getBoundingClientRect()
  if (bounds.top < 0 || bounds.bottom > window.innerHeight) {
    button.scrollIntoView({ block: 'center', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })
  }
}

onMounted(() => {
  if (!root.value || !('IntersectionObserver' in window)) {
    entered.value = true
    return
  }
  observer = new IntersectionObserver(([entry]) => {
    if (!entry?.isIntersecting) return
    entered.value = true
    observer?.disconnect()
  }, { rootMargin: '0px 0px -8% 0px' })
  observer.observe(root.value)
})
onUnmounted(() => observer?.disconnect())
</script>

<template>
  <div class="story-shell ot-intro-wrap">
    <header class="story-heading">
      <div>
        <p class="kicker">一日路书</p>
        <h2 id="intro-demo-heading">从雪线走到海岸。</h2>
      </div>
      <p class="counter">一天 · 三站</p>
    </header>

    <div ref="root" class="story" :class="{ 'has-entered': entered }">
      <figure class="map" aria-label="雪山、草原、海边的虚构路线示意">
        <div class="maphead"><b>一日路线</b><span aria-live="polite">{{ stops[active]?.time }} · {{ stops[active]?.title }}</span></div>
        <div class="sheet">
          <img src="/art/intro-nature-map.webp" alt="" width="1200" height="800" loading="lazy" decoding="async">
          <svg class="track" viewBox="0 0 600 400" aria-hidden="true">
            <g v-for="(stop, index) in stops.slice(1)" :key="stop.name">
              <path class="route-shadow" :d="stop.leg"/>
              <path class="route-base" :d="stop.leg"/>
              <path v-if="active === index + 1" class="route-lit" :d="stop.leg" pathLength="1"/>
            </g>
          </svg>
          <button v-for="(stop, index) in stops" :key="stop.name" class="pin" type="button"
            :style="{ left: stop.x / 6 + '%', top: stop.y / 4 + '%' }"
            :aria-pressed="active === index" :aria-label="'地图：' + stop.name" @click="select(index, true)">
            <i aria-hidden="true">{{ number(index) }}</i><span class="pin-label" aria-hidden="true">{{ stop.name }}</span>
          </button>
        </div>
        <figcaption class="mapfoot"><span>第 {{ active + 1 }} 站 · {{ stops[active]?.name }}</span><span>虚构路线 · 非导航</span></figcaption>
      </figure>

      <ol class="route-list" aria-label="一日行程">
        <li v-for="(stop, index) in stops" :key="stop.name" class="stop">
          <button :id="'intro-nature-stop-' + index" type="button" :aria-pressed="active === index" @click="select(index)">
            <span class="stop-text">
              <span class="stop-time"><span aria-hidden="true">{{ number(index) }} / </span><time :datetime="stop.time">{{ stop.time }}</time></span>
              <strong>{{ stop.title }}</strong><span class="stop-note">{{ stop.note }}</span>
            </span>
            <img :src="'/art/intro-nature-' + stop.art + '.webp'" :alt="stop.alt" width="900" height="600" loading="lazy" decoding="async">
          </button>
        </li>
      </ol>
    </div>

    <div class="finish">
      <small>地图和风景均为生成图像 · 非实景</small>
      <RouterLink class="ot-start ot-start-secondary" :to="{ name: 'Landing' }">规划我的旅行</RouterLink>
    </div>
  </div>
</template>

<style scoped>
.story-shell {--panel:#102733;--ink:#eff6fb;--muted:#b7ccd8;--line:#a7d2e633;--route:#a8e4ff;color:var(--ink)}
.story-shell > :is(.story-heading,.story,.finish) {width:100%}
.story-heading {display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:end;gap:12px;margin-bottom:4px}
.story-heading .kicker {color:var(--route);font-size:13px;letter-spacing:.13em;font-weight:630}
.story-shell .story-heading h2 {font:750 clamp(32px,5vw,62px)/1.12 var(--serif);margin:8px 0 0;color:var(--ink)}
.story-heading .counter {color:var(--muted);font-size:13px;padding-bottom:5px;white-space:nowrap}
.story {display:grid;grid-template-columns:minmax(0,1.46fr) minmax(0,1fr);gap:clamp(18px,3vw,38px);align-items:start}
.story-shell button:focus-visible {outline:2px solid var(--route);outline-offset:2px}
.map {position:relative;min-width:0;margin:0;background:var(--panel);border:1px solid var(--line);border-radius:15px;overflow:hidden;box-shadow:0 14px 30px #020b123b}
.maphead,.mapfoot {display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 13px;min-width:0;font-size:12px;color:var(--muted)}
.maphead b,.mapfoot span:first-child {color:var(--ink);font-weight:650}
.sheet {position:relative;width:100%;aspect-ratio:3/2;background:#163342;overflow:hidden;isolation:isolate}
.sheet::after {content:"";position:absolute;inset:0;background:linear-gradient(150deg,#08182508,#081d3028 55%,#07203854);pointer-events:none}
.sheet img,.track {position:absolute;inset:0;width:100%;height:100%;display:block}
.sheet img {object-fit:cover}.track {z-index:1;pointer-events:none}
.track path {fill:none;stroke-linecap:round;vector-effect:non-scaling-stroke}
.route-shadow {stroke:#102835;stroke-width:5;opacity:.8}
.route-base {stroke:#f2faff;stroke-width:2;stroke-dasharray:3 5}
.route-lit {stroke:var(--route);stroke-width:3.5;animation:trace .62s cubic-bezier(.2,.65,.25,1) both}
@keyframes trace {from{stroke-dasharray:1;stroke-dashoffset:1}to{stroke-dasharray:1;stroke-dashoffset:0}}
.pin {width:44px;height:44px;position:absolute;transform:translate(-50%,-50%);z-index:2;border:0;background:none;color:white;display:grid;place-items:center;padding:0}
.pin i {display:grid;place-items:center;width:26px;height:26px;border:1px solid #c8e6edba;border-radius:50%;background:#163640;box-shadow:0 0 0 3px #11354470;font-size:11px;font-weight:740;font-style:normal}
.pin-label {pointer-events:none;position:absolute;top:calc(100% - 5px);left:50%;transform:translateX(-50%);font-size:12px;font-weight:650;white-space:nowrap;border-radius:4px;background:#0d2637e8;padding:2px 6px}
.pin[aria-pressed=true] i,.pin:hover i {color:#0c2435;background:#c6eeff;border-color:#edfbff;box-shadow:0 0 0 4px #0a2a3d70}
.route-list {display:grid;gap:10px;list-style:none;padding:0;margin:0;min-width:0}
.stop {min-width:0}
.stop button {text-align:left;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.88fr);align-items:center;gap:12px;width:100%;min-height:110px;padding:9px 9px 9px 14px;border:1px solid var(--line);border-radius:11px;background:#cceaff08;color:var(--ink);cursor:pointer}
.stop button:hover,.stop button[aria-pressed=true] {border-color:#a3d9f67a;background:#95cef51a}
.stop-text {display:grid;gap:4px;min-width:0}
.stop-time {font-size:12px;font-variant-numeric:tabular-nums;color:var(--route);letter-spacing:.05em}
.stop button strong {font-size:clamp(16px,2vw,21px);font-weight:690}
.stop-note {color:var(--muted);font-size:13px;line-height:1.45}
.stop img {display:block;width:100%;height:auto;aspect-ratio:3/2;object-fit:cover;border-radius:7px}
.finish {border-top:1px solid var(--line);padding:22px 0 4px;display:flex;align-items:center;justify-content:space-between;gap:12px}
.finish small {font-size:12px;color:var(--muted)}
.finish a {min-height:44px;white-space:nowrap}
@media(max-width:760px) {
  .story {grid-template-columns:minmax(0,1fr);gap:15px}
  .stop button {grid-template-columns:minmax(0,1fr) minmax(0,.78fr)}
  .stop img {max-height:130px}
  .finish {flex-wrap:wrap}
}
@media(max-width:360px) {
  .story-heading {grid-template-columns:minmax(0,1fr)}
  .story-heading .counter {padding-bottom:0}
  .stop button {padding-left:10px;gap:9px}
}
@media(prefers-reduced-motion:no-preference) {
  .story.has-entered > .map,.story.has-entered > .route-list {animation:story-panel-in .52s cubic-bezier(.23,.75,.24,1) backwards}
  .story.has-entered > .route-list {animation-delay:.06s}
  @keyframes story-panel-in {from{opacity:.7;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}
}
@media(prefers-reduced-motion:reduce) {.route-lit {animation:none}}
</style>
