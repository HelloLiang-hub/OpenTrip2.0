<template>
  <div class="ot-city-picker" @focusout="leave">
    <span class="city-entry">
      <SearchOutlined />
      <input :id="inputId" :key="inputVersion" ref="field" :value="draft" role="combobox" autocomplete="off" maxlength="30" required
        placeholder="搜索并选择城市或县" aria-autocomplete="list" :aria-expanded="open && options.length > 0"
        :aria-controls="open && options.length ? listId : undefined"
        :aria-activedescendant="open && options[active] ? optionId(active) : undefined"
        @input="edit" @compositionstart="beginComposition" @compositionend="endComposition"
        @focus="focus" @keydown="key">
    </span>
    <div v-if="open" class="city-results">
      <span v-if="status" class="city-status" role="status">{{ status }}</span>
      <ul v-else :id="listId" role="listbox" aria-label="目的地结果">
        <li v-for="(option, index) in options" :id="optionId(index)" :key="option.adcode"
          role="option" :aria-selected="index === active"
          @pointerdown="beginOption($event, option)" @pointerup="finishOption($event, option)"
          @click="select(option)">
          <strong>{{ option.name }}</strong>
          <small v-if="option.province && option.province !== option.name">{{ option.province }}<template v-if="option.parent"> · {{ option.parent }}</template></small>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { SearchOutlined } from '@ant-design/icons-vue'
import api from '@/services/api'
import type { DestinationCity } from '@/types'

const props = defineProps<{ inputId: string; selected?: DestinationCity }>()
const emit = defineEmits<{ clear: []; select: [city: DestinationCity] }>()
const draft = ref(props.selected?.name ?? '')
const field = ref<HTMLInputElement | null>(null)
const inputVersion = ref(0)
const options = ref<DestinationCity[]>([])
const status = ref('')
const open = ref(false)
const active = ref(-1)
const listId = computed(() => props.inputId + '-options')
const optionId = (index: number) => listId.value + '-' + index
let timer: ReturnType<typeof setTimeout> | undefined
let pending: AbortController | undefined
let composing = false
let committing = false
let acceptsInput = true
let press: { id: number; code: string; x: number; y: number } | undefined
let pressTimeout: ReturnType<typeof setTimeout> | undefined

function stopSearch() {
  clearTimeout(timer)
  pending?.abort()
  pending = undefined
}

function search(text: string) {
  stopSearch()
  active.value = -1
  options.value = []
  open.value = Boolean(text)
  if (!text) return
  status.value = '正在查找目的地…'
  timer = setTimeout(async () => {
    const current = new AbortController()
    pending = current
    try {
      const { data } = await api.get<DestinationCity[]>('/api/map/cities', { params: { q: text }, signal: current.signal })
      if (current.signal.aborted) return
      options.value = Array.isArray(data) ? data : []
      status.value = options.value.length ? '' : '没找到目的地，可试试完整市名或县名'
    } catch {
      if (!current.signal.aborted) status.value = '暂时无法查询目的地，请稍后再试'
    }
  }, 300)
}

// 搜索词只在本组件生效；父表单只持有明确点选的区划对象。
function applyInput(text: string) {
  if (text === draft.value) return
  draft.value = text
  if (props.selected) emit('clear')
  search(text.trim())
}

function edit(event: Event) {
  if (!acceptsInput || committing || event.target !== field.value || composing || (event as InputEvent).isComposing) return
  applyInput(field.value!.value)
}

function beginComposition(event: CompositionEvent) {
  if (!acceptsInput || committing || event.target !== field.value) return
  composing = true
  stopSearch()
  open.value = false
}

function endComposition(event: CompositionEvent) {
  if (!acceptsInput || committing || event.target !== field.value) return
  composing = false
  applyInput(field.value!.value)
}

function focus() {
  acceptsInput = true
}


function releaseOption(event?: PointerEvent) {
  if (!press || (event && event.pointerId !== press.id)) return
  press = undefined
  clearTimeout(pressTimeout)
  window.removeEventListener('pointerup', releaseOption)
  window.removeEventListener('pointercancel', releaseOption)
  if (!committing && document.activeElement !== field.value) discardUnselected()
}

function beginOption(event: PointerEvent, city: DestinationCity) {
  if (!event.isPrimary || event.button !== 0) return
  event.preventDefault()
  press = { id: event.pointerId, code: city.adcode, x: event.clientX, y: event.clientY }
  clearTimeout(pressTimeout)
  // 手机上输入框可能先失焦，等这次点按结束再判断有没有选中。
  window.addEventListener('pointerup', releaseOption)
  window.addEventListener('pointercancel', releaseOption)
  pressTimeout = setTimeout(() => releaseOption(), 1500)
}

function finishOption(event: PointerEvent, city: DestinationCity) {
  if (press?.id !== event.pointerId || press.code !== city.adcode) return
  if (Math.hypot(event.clientX - press.x, event.clientY - press.y) <= 12) select(city)
}

function select(city: DestinationCity, keyboard = false) {
  if (!open.value || committing) return
  committing = true
  releaseOption()
  stopSearch()
  open.value = false
  options.value = []
  composing = false
  draft.value = city.name
  // 立即回显，并替换旧输入控件：残留的输入法事件不能覆盖已选名称。
  if (field.value) field.value.value = city.name
  inputVersion.value++
  emit('select', city)
  void nextTick(() => {
    committing = false
    if (keyboard) field.value?.focus()
  })
}

function discardUnselected() {
  stopSearch()
  open.value = false
  options.value = []
  composing = false
  if (!props.selected && !committing) {
    draft.value = ''
    // 点击提交触发的原生必填校验，应立即看到空值。
    if (field.value) field.value.value = ''
  }
}

function leave(event: FocusEvent) {
  if ((event.currentTarget as HTMLElement).contains(event.relatedTarget as Node | null)) return
  acceptsInput = false
  if (!press) discardUnselected()
}

function key(event: KeyboardEvent) {
  if (composing || event.isComposing || event.keyCode === 229) return
  if (event.key === 'Escape' && open.value) { event.preventDefault(); discardUnselected() }
  if (event.key === 'Enter' && !props.selected) {
    event.preventDefault()
    if (open.value && options.value[active.value]) select(options.value[active.value], true)
    else { discardUnselected(); field.value?.reportValidity() }
  }
  if (!open.value || !options.value.length || !['ArrowDown', 'ArrowUp'].includes(event.key)) return
  event.preventDefault()
  const step = event.key === 'ArrowDown' ? 1 : -1
  active.value = active.value < 0 && step < 0 ? options.value.length - 1
    : (active.value + step + options.value.length) % options.value.length
  document.getElementById(optionId(active.value))?.scrollIntoView({ block: 'nearest' })
}
onBeforeUnmount(() => { stopSearch(); releaseOption() })
</script>

<style scoped>
.ot-city-picker { position: relative; min-width: 0; width: 100%; }
.city-entry { display: flex; align-items: center; gap: .5rem; width: 100%; }
.city-entry > input { min-width: 0; width: 100%; }
.city-results { position: absolute; z-index: 12; top: calc(100% + 5px); width: min(21rem, 78vw); max-width: calc(100vw - 48px); background: #fff; color: #17354d; border: 1px solid #c8dce9; border-radius: 12px; box-shadow: 0 10px 26px #16324b26; padding: 4px; }
.city-results ul { list-style: none; padding: 0; margin: 0; max-height: 15rem; overflow: auto; touch-action: pan-y; }
.city-results li, .city-status { display: flex; gap: .5rem; align-items: center; padding: .65rem .75rem; border-radius: 8px; }
.city-results li { cursor: pointer; min-height: 40px; }
.city-results li:hover, .city-results li[aria-selected="true"] { background: #eaf5fb; }
.city-results small { color: #4d6576; }
</style>
