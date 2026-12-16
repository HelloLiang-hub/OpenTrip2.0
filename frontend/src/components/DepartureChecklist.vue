<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { clubApi } from '@/services/club'

type TodoGroup = 'essentials' | 'documents' | 'on_the_road'
type Todo = { id: string; group: TodoGroup; title: string; detail: string; checked: boolean }
type Checklist = { source: 'agent' | 'basic'; items: Todo[] }
const props = defineProps<{ planId: string }>()
const state = ref<Checklist>()
const error = ref('')
const loading = ref(false)
const saving = ref('')
const groups: {key: TodoGroup; label: string}[] = [
  { key:'essentials', label:'随身必带' }, { key:'documents', label:'证件与凭证' }, { key:'on_the_road', label:'出行准备' },
]
const sections = computed(() => groups.map(g => ({...g, items: state.value?.items.filter(item=>item.group===g.key) ?? []}))
  .filter(g=>g.items.length))
const done = computed(() => state.value?.items.filter(item => item.checked).length ?? 0)
const hint = (e: unknown) => e instanceof Error ? e.message : '暂时无法读取待办，请稍后再试。'
const path = (id: string) => '/trip/status/'+encodeURIComponent(id)+'/departure-checklist'
let version = 0

async function load() {
  const id = props.planId, seq = ++version
  state.value = undefined
  error.value = ''; saving.value = ''; loading.value = Boolean(id)
  if (!id) return
  try {
    const result = await clubApi<Checklist>(path(id))
    if (seq === version) state.value = result
  } catch (e) {
    if (seq === version) error.value = hint(e)
  } finally {
    if (seq === version) loading.value = false
  }
}

// 仅在服务端保存成功后更新清单；失败时恢复复选框。
async function toggle(todo: Todo, event: Event) {
  const input = event.currentTarget as HTMLInputElement
  const checked = input.checked
  input.checked = todo.checked
  if (saving.value || !props.planId) return
  const seq = version
  saving.value = todo.id; error.value = ''
  try {
    const result = await clubApi<Checklist>(path(props.planId)+'/'+encodeURIComponent(todo.id),'PATCH',{checked})
    if (seq === version) state.value = result
  } catch (e) {
    if (seq === version) error.value = hint(e)
  } finally {
    if (seq === version) saving.value = ''
  }
}

watch(() => props.planId, () => void load(), {immediate:true})
onBeforeUnmount(() => { version++ })
</script>

<template>
  <div class="departure-list">
    <p v-if="!planId" class="aux-note">请从历史行程打开这份路书，再保存勾选进度。</p>
    <p v-else-if="loading" class="aux-note trip-loading" role="status">正在加载出发清单…</p>
    <div v-if="error" class="aux-error" role="alert">{{ error }} <button v-if="!state" class="ot-link" @click="load">重试</button></div>
    <template v-if="state">
      <div class="departure-summary">
        <p>{{ state.source === 'agent' ? '这份清单按本次行程整理。' : '这是一份通用出发清单。' }}</p>
        <strong aria-live="polite">已完成 {{ done }} / {{ state.items.length }} 项</strong>
        <progress :value="done" :max="state.items.length" aria-label="出发清单完成进度"></progress>
      </div>
      <section v-for="section in sections" :key="section.key" class="departure-group">
        <h3>{{ section.label }} <span>{{ section.items.length }} 项</span></h3>
        <ul>
          <li v-for="item in section.items" :key="item.id">
            <label :class="{done:item.checked}">
              <input type="checkbox" :checked="item.checked" :disabled="Boolean(saving)" @change="toggle(item,$event)">
              <span><b>{{ item.title }}</b><small v-if="item.detail">{{ item.detail }}</small></span>
            </label>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
.departure-summary {display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:baseline;gap:6px 12px;padding:13px 15px;background:#ecf6fc;border:0;border-radius:12px}
.departure-summary p {margin:0;color:#365b72;line-height:1.6}
.departure-summary strong {color:#165983;font-size:14px;white-space:nowrap}
.departure-summary progress {grid-column:1/-1;width:100%;height:6px;border:0;border-radius:99px;overflow:hidden;appearance:none;background:#d8e8f1;accent-color:#2877a2}
.departure-summary progress::-webkit-progress-bar {background:#d8e8f1}
.departure-summary progress::-webkit-progress-value {background:#3985a9;border-radius:99px}
.departure-summary progress::-moz-progress-bar {background:#3985a9;border-radius:99px}
.departure-group {margin-top:clamp(16px,2.5vw,24px);}
.departure-group h3 {display:flex;align-items:center;justify-content:space-between;gap:8px;margin:0;padding:8px 0;font-size:16px;color:#183b53}
.departure-group h3 span {font-size:12px;font-weight:500;color:#4d6a7e}
.departure-group ul {list-style:none;margin:0;padding:0;border-top:1px solid #e1ebf0}
.departure-group li + li {border-top:1px solid #e1ebf0}
.departure-group label {display:flex;align-items:flex-start;gap:10px;padding:13px 2px;min-height:44px;cursor:pointer;color:#17364e}
.departure-group label:focus-within {outline:2px solid #4385aa;outline-offset:-2px}
@media(hover:hover){.departure-group label:hover {background:#f1f7fb}}
.departure-group label.done small {color:var(--trip-muted)}
.departure-group label.done b {text-decoration:line-through;color:#526c7a}
.departure-group input {
  appearance:none;display:grid;place-content:center;flex:none;inline-size:22px;block-size:22px;min-height:0;background:white;
  padding:0;margin:1px 0 0;border:1.5px solid #86a4b7;border-radius:50%;cursor:pointer;
}
.departure-group input:checked {background:var(--ocean);border-color:var(--ocean)}
.departure-group input:checked::before {
  content:'';width:10px;height:5px;border:solid white;border-width:0 0 2px 2px;
  transform:translateY(-1px) rotate(-45deg);
}
@media (prefers-reduced-motion:no-preference) {
  .departure-group input {transition:background-color .18s,border-color .18s}
  .departure-group input:checked::before {animation:tick .2s ease-out}
  @keyframes tick {from {transform:rotate(-45deg) scale(.4)}}
}
@media (forced-colors:active) {.departure-group input {appearance:auto}}
.departure-group label span {min-width:0;overflow-wrap:anywhere}
.departure-group b,.departure-group small {display:block}
.departure-group small {margin-top:2px;color:#4c6779;font-size:13px;line-height:1.55}
.aux-note,.aux-error {margin:8px 0;line-height:1.6}
.aux-error {color:#923d2b}
@media(max-width:410px){.departure-summary {grid-template-columns:1fr}}
</style>
