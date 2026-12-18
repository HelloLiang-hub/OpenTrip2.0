<template>
  <div ref="picker" class="ot-place-picker" @focusout="leave" @keydown.esc.stop="close">
    <label v-if="label || hotel" :for="inputId">{{ label || '已订酒店' }} <span v-if="hotel && !label">选填</span></label>
    <input :id="inputId" ref="input" :value="modelValue" :placeholder="hotel ? '输入酒店名称' : '输入地点名称'"
      :aria-label="hotel || label ? undefined : '搜索新的地图定位'" :aria-describedby="hotel && !label ? inputId + '-hint' : undefined"
      autocomplete="off" maxlength="160" :disabled="disabled" @input="onInput" @focus="open = true"
      @keydown.down.prevent="firstResult" @keydown.enter.prevent="openedItems[0] && select(openedItems[0])">
    <div v-if="showPanel" class="ot-place-results">
      <p v-if="busy" role="status">正在查找…</p>
      <p v-else-if="error || !items.length" role="status">{{ error || '没有找到匹配地点' }}</p>
      <ul v-else :aria-label="hotel ? '酒店候选' : '地点候选'">
        <li v-for="item in items" :key="item.id"><button type="button" :disabled="disabled"
            @pointerdown="beginTap($event, item)" @pointerup="finishTap($event, item)"
            @click="select(item)"><strong>{{ item.name }}</strong><small v-if="item.address">{{ item.address }}</small><small v-if="arrival && item.stay_candidate">住宿</small><small v-if="hotel && item.rating" class="ot-hotel-rating">高德评分 {{ item.rating }}</small><small v-if="hotel && item.avg_spend_cny && item.avg_spend_cny > 0" class="ot-hotel-spend">高德人均消费参考 ¥{{ item.avg_spend_cny.toLocaleString('zh-CN') }}</small></button></li>
      </ul>
    </div>
    <small v-if="hotel && !label" :id="inputId + '-hint'" class="ot-form-hint">
      {{ selectedId ? '已确认酒店位置' : modelValue.trim() ? '也可直接使用输入的酒店名' : '留空将推荐住宿' }}
    </small>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { suggestMapPlaces } from '@/services/api'
import type { MapPlace } from '@/types'

const props = defineProps<{ inputId: string; city: string; label?: string; hotel?: boolean; arrival?: boolean; cityAdcode?: string; selectedId?: string; disabled?: boolean; initialOpen?: boolean; modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [string]; select: [MapPlace] }>()
const input = ref<HTMLInputElement>()
const picker = ref<HTMLElement>()
const items = ref<MapPlace[]>([])
const busy = ref(false)
const error = ref('')
const open = ref(!!props.initialOpen)
let tap: { pointer: number; item: string; x: number; y: number } | undefined
let tapTimeout: ReturnType<typeof setTimeout> | undefined
const query = computed(() => props.modelValue.trim().slice(0, 80))
const showPanel = computed(() => open.value && !props.selectedId && !!props.city.trim() && query.value.length >= 2)
const openedItems = computed(() => showPanel.value && !busy.value ? items.value : [])

watch([query, () => props.city, showPanel, () => props.cityAdcode], ([term, city, show], _, cleanup) => {
  items.value = []
  busy.value = show
  error.value = ''
  if (!show) return
  let current = true
  const controller = new AbortController()
  const timer = window.setTimeout(async () => {
    try {
      const found = await suggestMapPlaces(city.trim(), term, !!props.hotel, controller.signal, props.arrival, props.cityAdcode)
      if (current) items.value = found
    } catch (e) {
      if (current) error.value = (e as Error).message
    } finally {
      if (current) busy.value = false
    }
  }, 400)
  cleanup(() => { current = false; window.clearTimeout(timer); controller.abort() })
}, { immediate: true })

function onInput(event: Event) {
  open.value = true
  emit('update:modelValue', (event.target as HTMLInputElement).value)
}
function close() { open.value = false }
function leave(event: FocusEvent) {
  if (!tap && !picker.value?.contains(event.relatedTarget as Node | null)) close()
}

// 移动 Safari 可能先触发失焦，再派发候选项的点击；等待点按结束。
function beginTap(event: PointerEvent, item: MapPlace) {
  if (!event.isPrimary || event.button !== 0 || props.disabled) return
  tap = { pointer: event.pointerId, item: item.id, x: event.clientX, y: event.clientY }
  clearTimeout(tapTimeout)
  window.addEventListener('pointerup', waitForTapClick)
  window.addEventListener('pointercancel', endTap)
  tapTimeout = setTimeout(() => endTap(), 1500)
}

function endTap(event?: PointerEvent) {
  if (!tap || (event && tap.pointer !== event.pointerId)) return
  tap = undefined
  clearTimeout(tapTimeout)
  window.removeEventListener('pointerup', waitForTapClick)
  window.removeEventListener('pointercancel', endTap)
  if (!picker.value?.contains(document.activeElement)) close()
}

// 等 click 再选中，避免先移除候选后，手机把合成点击落到下方的按钮。
function waitForTapClick(event: PointerEvent) {
  if (tap?.pointer !== event.pointerId) return
  clearTimeout(tapTimeout)
  tapTimeout = setTimeout(() => endTap(event), 400)
}

function finishTap(event: PointerEvent, item: MapPlace) {
  if (tap?.pointer !== event.pointerId || tap.item !== item.id) return
  // 滑动候选列表不是选择。
  if (Math.hypot(event.clientX - tap.x, event.clientY - tap.y) > 12) {
    close()
    endTap(event)
  }
}
function firstResult() {
  open.value = true
  input.value?.parentElement?.querySelector<HTMLButtonElement>('li button:not(:disabled)')?.focus()
}
function select(place: MapPlace) {
  if (props.disabled || !open.value || !openedItems.value.some(item => item.id === place.id)) return
  close()
  endTap()
  // 不把焦点抢回搜索框，避免键盘重新弹出及页面跳动。
  if (document.activeElement === input.value) input.value?.blur()
  emit('select', place)
}
onBeforeUnmount(() => endTap())
</script>
