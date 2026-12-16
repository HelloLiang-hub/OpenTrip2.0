<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { DownOutlined } from '@ant-design/icons-vue'

const props = defineProps<{ text: string; place: string }>()
const textId = useId()
const measure = ref<HTMLElement>()
const expandable = ref(false)
const expanded = ref(false)
let observer: ResizeObserver | undefined

// 按实际字体和卡片宽度判断是否超出一行，不用固定字数截断中文。
function checkOverflow() {
  const node = measure.value
  if (!node?.clientWidth) return
  expandable.value = node.scrollWidth > node.clientWidth
  if (!expandable.value) expanded.value = false
}

onMounted(() => {
  checkOverflow()
  if (measure.value && typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(checkOverflow)
    observer.observe(measure.value)
  }
  void document.fonts?.ready.then(checkOverflow)
})
watch(() => props.text, async () => {
  expanded.value = false
  await nextTick()
  checkOverflow()
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <div class="spot-guide" :class="{ 'can-expand': expandable, 'is-expanded': expanded }">
    <p ref="measure" class="ot-saved-description guide-measure" aria-hidden="true">{{ text }}</p>
    <p :id="textId" class="ot-saved-description guide-text" :class="{ 'guide-clamped': !expanded }">{{ text }}</p>
    <button v-if="expandable" type="button" class="guide-toggle" :aria-controls="textId" :aria-expanded="expanded"
      :aria-label="(expanded ? '收起攻略：' : '展开攻略：') + place" @click="expanded = !expanded">
      <span class="guide-icon"><DownOutlined aria-hidden="true" /></span>
    </button>
  </div>
</template>

<style scoped>
.spot-guide {position:relative;display:grid;grid-template-columns:minmax(0,1fr);align-items:start;min-width:0}
.spot-guide.can-expand {grid-template-columns:minmax(0,1fr) auto;column-gap:4px;align-items:center}
.spot-guide.is-expanded {align-items:start}
.spot-guide .guide-text,.spot-guide .guide-measure {margin:0;min-width:0;max-width:none}
.spot-guide .guide-clamped,.spot-guide .guide-measure {white-space:nowrap;overflow:hidden}
.guide-clamped {text-overflow:ellipsis}
.guide-measure {position:absolute;inset-inline:0;top:0;height:0;visibility:hidden;pointer-events:none}
.spot-guide .guide-toggle {display:grid;place-items:center end;min-width:44px;min-height:40px;padding:0;border:0;background:none;color:var(--ocean,#216195);cursor:pointer}
.guide-icon {width:25px;height:25px;display:grid;place-items:center;border-radius:50%;background:#e9f4fb;font-size:11px}
.guide-toggle:hover .guide-icon,.guide-toggle:focus-visible .guide-icon {background:#d9ecf8}
.guide-toggle[aria-expanded=true] .guide-icon {transform:rotate(180deg)}
@media (max-width:690px) {
  .spot-guide .guide-toggle {min-height:44px}
}
</style>
