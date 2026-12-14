<script setup lang="ts">
import { onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { landscapes as scenicFrames } from '@/content/landscapes'
import OpenTripHeader from '@/components/OpenTripHeader.vue'
import IntroRouteStory from '@/components/IntroRouteStory.vue'
const landscapes = [
  scenicFrames[0],
  { key: 'beacon', name: '海岸灯塔', src: '/art/intro-beacon.jpg', small: '/art/intro-beacon-phone.jpg' },
  ...scenicFrames.slice(1),
]
const scene = ref(0)
const previousScene = ref(-1)
const hero = ref<HTMLElement>()
const paused = ref(false)
const visible = ref(false)
const tabVisible = ref(false)
const loaded = reactive(new Set<number>())
const sceneInterval = 9000
let observer: IntersectionObserver | undefined
let motion: MediaQueryList | undefined
let timer: number | undefined
let requestedScene: number | undefined

function scheduleScene() {
  window.clearTimeout(timer)
  if (!visible.value || !tabVisible.value || paused.value || requestedScene !== undefined) return
  timer = window.setTimeout(() => {
    // Never fade to an unfinished image, even on a slow connection.
    for (let index = 1; index < landscapes.length; index++) {
      const next = (scene.value + index) % landscapes.length
      if (loaded.has(next)) {
        showScene(next)
        return
      }
    }
    scheduleScene()
  }, sceneInterval)
}

function showScene(index: number) {
  requestedScene = undefined
  if (scene.value !== index) {
    previousScene.value = scene.value
    scene.value = index
  }
  scheduleScene()
}

function chooseScene(index: number) {
  if (loaded.has(index) || index === scene.value) showScene(index)
  else {
    window.clearTimeout(timer)
    requestedScene = index
  }
}

function sceneReady(index: number) {
  loaded.add(index)
  if (requestedScene === index) showScene(index)
}

function sceneUnavailable(index: number) {
  loaded.delete(index)
  if (requestedScene === index) {
    requestedScene = undefined
    scheduleScene()
  }
}

function pauseForKeyboard(event: FocusEvent) {
  if (event.target instanceof HTMLElement && event.target.matches(':focus-visible')) paused.value = true
}
const updateVisibility = () => { tabVisible.value = !document.hidden }
const updateMotion = () => { if (motion?.matches) paused.value = true }

watch([visible, tabVisible, paused], scheduleScene)
onMounted(() => {
  updateVisibility()
  document.addEventListener('visibilitychange', updateVisibility)
  motion = window.matchMedia('(prefers-reduced-motion: reduce)')
  updateMotion()
  motion.addEventListener?.('change', updateMotion)
  if ('IntersectionObserver' in window && hero.value) {
    observer = new IntersectionObserver(([entry]) => { visible.value = entry.intersectionRatio >= .25 }, { threshold: .25 })
    observer.observe(hero.value)
  } else visible.value = true
})
onUnmounted(() => {
  window.clearTimeout(timer)
  observer?.disconnect()
  document.removeEventListener('visibilitychange', updateVisibility)
  motion?.removeEventListener?.('change', updateMotion)
})
</script>

<template>
  <div class="ot ot-intro">
    <a class="ot-intro-skip" href="#intro-main">跳到主要内容</a>
    <OpenTripHeader over-scenery />
    <main id="intro-main" tabindex="-1" class="ot-intro-main">
      <section ref="hero" class="ot-intro-hero ot-land-hero hero" aria-labelledby="intro-title" data-enter>
        <div v-for="(item, i) in landscapes" :key="item.key" class="ot-land-picture"
          :class="{ 'is-current': scene === i, 'was-current': previousScene === i }"
          :data-scene="item.key" aria-hidden="true">
          <picture>
            <source media="(max-width: 780px) and (orientation: portrait)" :srcset="item.small">
            <img :src="item.src" alt="" :fetchpriority="i === 0 ? 'high' : 'low'" decoding="async"
              width="1536" height="1024" @load="sceneReady(i)" @error="sceneUnavailable(i)">
          </picture>
          <div class="scenic-depth">
            <svg class="scenic-wordmark" viewBox="0 0 1000 255" aria-hidden="true" focusable="false">
              <defs>
                <linearGradient :id="`edge-${item.key}`" x2="0" y2="1">
                  <stop stop-color="white"/>
                  <stop offset=".7" stop-color="white" stop-opacity=".92"/>
                  <stop offset="1" stop-color="white" stop-opacity=".55"/>
                </linearGradient>
                <linearGradient :id="`light-${item.key}`" x2="0" y2="1">
                  <stop stop-color="white" stop-opacity=".46"/>
                  <stop offset=".82" stop-color="white" stop-opacity="0"/>
                </linearGradient>
              </defs>
              <text x="500" y="192" text-anchor="middle" textLength="970" lengthAdjust="spacingAndGlyphs"
                :fill="`url(#light-${item.key})`" :stroke="`url(#edge-${item.key})`" stroke-width="2.8">OpenTrip</text>
            </svg>
          </div>
        </div>
        <div class="ot-intro-wrap ot-intro-hero-copy wrap">
          <h1 id="intro-title">把想去的地方，串成一趟旅行。</h1>
          <div class="intro-links">
            <RouterLink class="ot-start" :to="{ name: 'Landing' }">开始规划 <span aria-hidden="true">↗</span></RouterLink>
            <a href="#day-example">看示例 <span aria-hidden="true">↓</span></a>
          </div>
        </div>
        <div class="ot-scene-browser">
          <div class="ot-scene-controls" aria-label="封面风景" role="group">
            <button v-for="(item,i) in landscapes" :key="item.key" class="ot-scene-choice" type="button" :aria-pressed="scene === i"
              @focus="pauseForKeyboard" @click="chooseScene(i)" :aria-label="item.name" :title="item.name"><img :src="item.small" alt=""><span>{{ item.name }}</span></button>
            <button class="ot-scene-playback" type="button"
              :aria-label="paused ? '播放背景轮播' : '暂停背景轮播'"
              :title="paused ? '播放背景轮播' : '暂停背景轮播'" @click="paused = !paused">
              <svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor" aria-hidden="true">
                <path v-if="paused" d="M5 3.2v9.6a.7.7 0 0 0 1.1.6l6.8-4.8a.7.7 0 0 0 0-1.2L6.1 2.6a.7.7 0 0 0-1.1.6Z"/>
                <rect v-else x="4.5" y="3" width="2.4" height="10" rx="1.1"/>
                <rect v-if="!paused" x="9.1" y="3" width="2.4" height="10" rx="1.1"/>
              </svg>
            </button>
          </div>
          <small>生成风景 · 非实景</small>
        </div>
      </section>
      <section id="day-example" class="ot-intro-demo" aria-labelledby="intro-demo-heading">
        <IntroRouteStory />
      </section>
    </main>
  </div>
</template>

<style src="./intro.css"></style>
