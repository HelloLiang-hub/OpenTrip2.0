<template>
  <div class="ot-city-picker" @focusout="leave">
    <span class="city-entry">
      <SearchOutlined />
      <input :id="inputId" :value="city" role="combobox" autocomplete="off" maxlength="30" required
        placeholder="搜索并选择国内城市" aria-autocomplete="list" :aria-expanded="open && options.length > 0"
        :aria-controls="open && options.length ? listId : undefined"
        :aria-activedescendant="open && options[active] ? optionId(active) : undefined"
        @input="edit" @focus="focus" @keydown="key">
    </span>
    <div v-if="open" class="city-results">
      <span v-if="status" class="city-status" role="status">{{ status }}</span>
      <ul v-else :id="listId" role="listbox" aria-label="城市结果">
        <li v-for="(option, index) in options" :id="optionId(index)" :key="option.adcode"
          role="option" :aria-selected="index === active" @pointerdown.prevent
          @click="select(option)">
          <strong>{{ option.name }}</strong>
          <small v-if="option.province && option.province !== option.name">{{ option.province }}<template v-if="option.parent"> · {{ option.parent }}</template></small>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { SearchOutlined } from '@ant-design/icons-vue'
import api from '@/services/api'
import type { DestinationCity } from '@/types'

const props = defineProps<{ inputId: string; city: string; adcode?: string }>()
const emit = defineEmits<{ 'change-text': [text: string]; select: [city: DestinationCity] }>()
const options = ref<DestinationCity[]>([])
const status = ref('')
const open = ref(false)
const active = ref(-1)
const listId = computed(() => props.inputId + '-options')
const optionId = (index: number) => listId.value + '-' + index
let timer: ReturnType<typeof setTimeout> | undefined
let pending: AbortController | undefined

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
  status.value = '正在查找城市…'
  timer = setTimeout(async () => {
    const current = new AbortController()
    pending = current
    try {
      const { data } = await api.get<DestinationCity[]>('/api/map/cities', { params: { q: text }, signal: current.signal })
      if (current.signal.aborted) return
      options.value = Array.isArray(data) ? data : []
      status.value = options.value.length ? '' : '没找到城市，可试试完整市名'
    } catch {
      if (!current.signal.aborted) status.value = '暂时无法查询城市，请稍后再试'
    }
  }, 300)
}

function edit(event: Event) {
  const text = (event.target as HTMLInputElement).value
  emit('change-text', text)
  search(text.trim())
}

function focus() {
  if (props.city.trim() && !props.adcode) search(props.city.trim())
}

function select(city: DestinationCity) {
  stopSearch()
  open.value = false
  emit('select', city)
}

function leave(event: FocusEvent) {
  if (!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node | null)) {
    stopSearch()
    open.value = false
  }
}

function key(event: KeyboardEvent) {
  if (event.isComposing) return
  if (event.key === 'Escape' && open.value) { event.preventDefault(); stopSearch(); open.value = false }
  if (event.key === 'Enter' && !props.adcode) {
    event.preventDefault()
    if (open.value && options.value[active.value]) select(options.value[active.value])
  }
  if (!open.value || !options.value.length || !['ArrowDown', 'ArrowUp'].includes(event.key)) return
  event.preventDefault()
  const step = event.key === 'ArrowDown' ? 1 : -1
  active.value = active.value < 0 && step < 0 ? options.value.length - 1
    : (active.value + step + options.value.length) % options.value.length
  document.getElementById(optionId(active.value))?.scrollIntoView({ block: 'nearest' })
}
onBeforeUnmount(stopSearch)
</script>

<style scoped>
.ot-city-picker { position: relative; min-width: 0; width: 100%; }
.city-entry { display: flex; align-items: center; gap: .5rem; width: 100%; }
.city-entry > input { min-width: 0; width: 100%; }
.city-results { position: absolute; z-index: 12; top: calc(100% + 5px); width: min(21rem, 78vw); max-width: calc(100vw - 48px); background: #fff; color: #17354d; border: 1px solid #c8dce9; border-radius: 12px; box-shadow: 0 10px 26px #16324b26; padding: 4px; }
.city-results ul { list-style: none; padding: 0; margin: 0; max-height: 15rem; overflow: auto; }
.city-results li, .city-status { display: flex; gap: .5rem; align-items: center; padding: .65rem .75rem; border-radius: 8px; }
.city-results li { cursor: pointer; min-height: 40px; }
.city-results li:hover, .city-results li[aria-selected="true"] { background: #eaf5fb; }
.city-results small { color: #4d6576; }
</style>
