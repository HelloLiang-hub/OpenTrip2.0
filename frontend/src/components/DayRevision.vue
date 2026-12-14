<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import PlacePicker from '@/components/PlacePicker.vue'
import { getDayEditCandidates, previewDayEdit, saveDayEdit, type DayEditAction, type DayEditPreview } from '@/services/api'
import type { DayPlan, MapPlace, TripPlanResponse } from '@/types'

const props = defineProps<{ day: DayPlan; dayIndex: number; spotIndex: number; revision: number; planId: string }>()
const active = defineModel<string | null>('active', { required: true })
const emit = defineEmits<{ changed: [TripPlanResponse] }>()
const key = computed(() => `${props.dayIndex}:${props.spotIndex}`)
const isActive = computed(() => active.value === key.value)
const spot = computed(() => props.day.attractions[props.spotIndex])
const busy = ref(false)
const term = ref('')
const error = ref('')
const live = ref('')
const preview = ref<DayEditPreview>()
const choices = ref<MapPlace[]>([])
const mode = ref<'replace' | 'move'>()
const replaceButton = ref<HTMLButtonElement>()
let request = 0

// 只让一个景点显示编辑区；忽略已收起面板发出的旧请求。
function reset() {
  request++
  preview.value = undefined
  choices.value = []
  term.value = ''
  error.value = ''
  live.value = ''
  mode.value = undefined
  busy.value = false
}
watch(isActive, current => { if (!current) reset() })
watch(() => props.revision, reset)

function activate(nextMode: 'replace' | 'move') {
  if (busy.value) return false
  reset()
  active.value = key.value
  mode.value = nextMode
  return true
}

async function run(work: (isCurrent: () => boolean) => Promise<void>) {
  if (busy.value) return
  const id = ++request
  const isCurrent = () => request === id && isActive.value
  busy.value = true
  error.value = ''
  live.value = ''
  try { await work(isCurrent) }
  catch (e) { if (isCurrent()) error.value = e instanceof Error ? e.message : '暂时无法调整，请重试。' }
  finally { if (isCurrent()) busy.value = false }
}

async function close(restoreFocus = true) {
  active.value = null
  if (restoreFocus) {
    await nextTick()
    replaceButton.value?.focus({ preventScroll: true })
  }
}

function startReplace() {
  if (isActive.value && mode.value === 'replace') void close()
  else activate('replace')
}

function suggest() {
  return run(async isCurrent => {
    const items = await getDayEditCandidates(props.planId, props.dayIndex, props.spotIndex)
    if (!isCurrent()) return
    choices.value = items
    if (!items.length) live.value = '暂未找到附近景点，可直接搜索。'
  })
}

function propose(action: DayEditAction, poi_id?: string) {
  if (action !== 'replace' && !activate('move')) return
  return run(async isCurrent => {
    const draft = await previewDayEdit(props.planId, props.dayIndex, {
      index: props.spotIndex, revision: props.revision, action, poi_id,
    })
    if (isCurrent()) preview.value = draft
  })
}

// 保存仍使用预览凭据，后端重算受影响的路线后才更新页面。
function commit() {
  const draft = preview.value
  if (!draft) return
  return run(async () => {
    const result = await saveDayEdit(props.planId, draft.token)
    if (isActive.value) void close(false)
    emit('changed', result)
  })
}
</script>

<template>
  <div v-if="spot" class="spot-adjust">
    <div class="spot-adjust-actions" role="group" :aria-label="spot.name + '的调整操作'">
      <button ref="replaceButton" type="button" :disabled="busy || spot.locked"
        :aria-expanded="isActive && mode === 'replace'" @click="startReplace">换一个</button>
      <button type="button" :disabled="busy || spotIndex < 1 || spot.locked || day.attractions[spotIndex-1]?.locked || !!day.attractions[spotIndex-1]?.dining"
        @click="propose('up')">上移</button>
      <button type="button" :disabled="busy || spotIndex >= day.attractions.length-1 || spot.locked || day.attractions[spotIndex+1]?.locked || !!day.attractions[spotIndex+1]?.dining"
        @click="propose('down')">下移</button>
      <small v-if="spot.locked">已锁定</small>
    </div>
    <div v-if="isActive" class="spot-adjust-panel">
      <template v-if="mode === 'replace' && !preview">
        <PlacePicker :input-id="`agent-replacement-${dayIndex}-${spotIndex}`" label="搜索替代景点" :city="day.map_city || day.city || ''"
          :disabled="busy" v-model="term" @select="place => propose('replace', place.id)" />
        <div class="spot-adjust-actions">
          <button type="button" :disabled="busy" @click="suggest">看看附近景点</button>
          <button type="button" :disabled="busy" @click="close()">取消</button>
        </div>
        <div v-if="choices.length" class="spot-adjust-choices">
          <button v-for="place in choices" :key="place.id" type="button" :disabled="busy" @click="propose('replace', place.id)">{{ place.name }}</button>
        </div>
      </template>
      <div v-if="preview" aria-live="polite">
        <b>调整预览</b>
        <p>{{ preview.after.join(' → ') }}</p>
        <p v-if="preview.minutes_change !== null && preview.minutes_change !== 0">
          预计在途时间{{ preview.minutes_change > 0 ? '增加' : '减少' }} {{ Math.abs(preview.minutes_change) }} 分钟。
        </p>
        <p v-for="issue in preview.day.planning_issues" :key="issue">{{ issue }}</p>
        <div class="spot-adjust-actions">
          <button type="button" class="spot-adjust-save" :disabled="busy" @click="commit">确认保存</button>
          <button type="button" :disabled="busy" @click="close()">取消</button>
        </div>
      </div>
      <p v-if="busy || live" role="status">{{ busy ? '正在处理…' : live }}</p>
      <p v-if="error" class="spot-adjust-error" role="alert">{{ error }}</p>
      <button v-if="!busy && !preview && mode === 'move'" type="button" class="spot-adjust-dismiss" @click="close()">关闭</button>
    </div>
  </div>
</template>

<style scoped>
.spot-adjust { min-width: 0; margin: 0 0 6px; color: #244961; }
.spot-adjust-actions,.spot-adjust-choices { display: flex; align-items: center; flex-wrap: wrap; column-gap: 5px; }
.spot-adjust-actions { padding-inline: 6px; }
.spot-adjust-actions > button,.spot-adjust-choices > button,.spot-adjust-dismiss {
  appearance: none; border: 0; border-radius: 7px; background: none; color: #215b80;
  min-height: 36px; padding: 0 8px; font-family: inherit; line-height: 1.25; font-size: 13px; font-weight: 600; cursor: pointer;
}
.spot-adjust-actions > button:not(:disabled):is(:hover,:focus-visible),.spot-adjust-choices > button:not(:disabled):is(:hover,:focus-visible) { background: #e8f4fb; }
.spot-adjust-actions > button:disabled { color: #687e8e; opacity: .62; cursor: default; }
.spot-adjust-actions small { font-size: 12px; color: #557186; margin-inline-start: 4px; }
.spot-adjust-panel {
  padding: 12px; border: 1px solid #d7e6ef; border-radius: 12px;
  background: #f7fbfe; font-size: 13px; overflow-wrap: anywhere;
}
.spot-adjust-panel p { margin: 6px 0; line-height: 1.55; }
.spot-adjust-panel .spot-adjust-actions { padding-inline: 0; margin-top: 2px; }
.spot-adjust-panel .spot-adjust-save { background: #e1f1fa; }
.spot-adjust-error { color: #9a3422; }
@media (max-width: 760px) {
  .spot-adjust :is(.spot-adjust-actions,.spot-adjust-choices) > button { min-height: 44px; }
}
</style>

