<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { clubApi } from '@/services/club'

type TodoGroup = 'essentials' | 'documents' | 'on_the_road'
type Todo = { id: string; group: TodoGroup; title: string; detail: string; checked: boolean }
type Checklist = { source: 'agent' | 'basic'; items: Todo[] }
const props = defineProps<{ planId: string }>()
const state = ref<Checklist>()
const error = ref('')
const loading = ref(false)
const saving = ref('')
const editMode = ref(false)
type TodoDraft = Pick<Todo, 'title' | 'detail' | 'group'>
const draft = ref<(TodoDraft & {id: string}) | null>(null)
const removing = ref('')
const titleInput = ref<HTMLInputElement>()
const notice = ref('')
const groups: {key: TodoGroup; label: string}[] = [
  { key:'essentials', label:'随身必带' }, { key:'documents', label:'证件与凭证' }, { key:'on_the_road', label:'出行准备' },
]
const sections = computed(() => groups.map(g => ({...g, items: state.value?.items.filter(item=>item.group===g.key) ?? []}))
  .filter(g=>g.items.length))
const done = computed(() => state.value?.items.filter(item => item.checked).length ?? 0)
const hint = (e: unknown) => e instanceof Error ? e.message : '待办操作未完成，请稍后再试。'
const path = (id: string) => '/trip/status/'+encodeURIComponent(id)+'/departure-checklist'
let version = 0

async function load() {
  const id = props.planId, seq = ++version
  state.value = undefined
  error.value = ''; saving.value = ''; loading.value = Boolean(id)
  editMode.value = false; draft.value = null; removing.value = ''; notice.value = ''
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
  if (saving.value || editMode.value || !props.planId) return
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

function toggleEditMode() {
  if (saving.value) return
  editMode.value = !editMode.value
  draft.value = null
  removing.value = ''
  notice.value = ''
  error.value = ''
}

// 模式切换不改动条目；新增或编辑时才打开单项表单。
async function begin(item?: Todo) {
  if (saving.value) return
  draft.value = item ? {id: item.id, title: item.title, detail: item.detail, group: item.group}
    : {id: '', title: '', detail: '', group: 'essentials'}
  removing.value = ''; notice.value = ''; error.value = ''
  await nextTick()
  titleInput.value?.focus()
}

async function persistItem(method: 'POST' | 'PUT' | 'DELETE', itemId: string, content?: TodoDraft) {
  if (!props.planId || saving.value) return
  const seq = version
  const url = path(props.planId) + (itemId ? '/' + encodeURIComponent(itemId) : '')
  saving.value = 'edit'; error.value = ''; notice.value = ''
  try {
    const result = await clubApi<Checklist>(url, method, content)
    if (seq !== version) return
    state.value = result
    draft.value = null
    removing.value = ''
    notice.value = method === 'POST' ? '已添加待办。' : method === 'PUT' ? '已更新待办。' : '已删除待办。'
  } catch (e) {
    if (seq === version) error.value = hint(e)
  } finally {
    if (seq === version) saving.value = ''
  }
}

function saveItem() {
  const row = draft.value
  if (!row) return
  const title = row.title.trim()
  if (!title) { error.value = '请输入待办名称。'; titleInput.value?.focus(); return }
  void persistItem(row.id ? 'PUT' : 'POST', row.id, {title, detail: row.detail.trim(), group: row.group})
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
        <progress :value="done" :max="Math.max(1,state.items.length)" aria-label="出发清单完成进度"></progress>
      </div>
      <div class="departure-toolbar">
        <button v-if="editMode" type="button" class="ot-link departure-add" :disabled="Boolean(saving)" @click="begin()">＋ 新增待办</button>
        <button type="button" class="ot-link" :disabled="Boolean(saving)" @click="toggleEditMode">{{ editMode ? '完成编辑' : '编辑待办' }}</button>
      </div>
      <p v-if="notice" class="aux-note" role="status">{{ notice }}</p>
      <form v-if="editMode && draft" class="todo-editor" @submit.prevent="saveItem">
        <h3>{{ draft.id ? '修改待办' : '新增待办' }}</h3>
        <fieldset :disabled="Boolean(saving)" class="todo-editor-fields">
          <label>名称<input ref="titleInput" v-model="draft.title" type="text" maxlength="60" required placeholder="例如：带上备用雨伞"></label>
          <label>说明（选填）<textarea v-model="draft.detail" rows="2" maxlength="180" /></label>
          <fieldset class="todo-groups">
            <legend>分类</legend>
            <div>
              <label v-for="group in groups" :key="group.key">
                <input v-model="draft.group" type="radio" name="departure-group" :value="group.key">
                <span>{{ group.label }}</span>
              </label>
            </div>
          </fieldset>
        </fieldset>
        <div class="todo-editor-actions">
          <button type="button" class="ot-link" :disabled="Boolean(saving)" @click="draft=null; error=''">取消</button>
          <button type="submit" class="ot-primary" :disabled="Boolean(saving)">{{ saving ? '保存中…' : '保存待办' }}</button>
        </div>
      </form>
      <p v-if="!state.items.length" class="departure-empty">还没有待办。</p>
      <section v-for="section in sections" :key="section.key" class="departure-group">
        <h3>{{ section.label }} <span>{{ section.items.length }} 项</span></h3>
        <ul>
          <li v-for="item in section.items" :key="item.id">
            <div v-if="editMode" class="todo-edit-row">
              <div class="todo-copy" :class="{done:item.checked}">
                <b>{{ item.title }}</b><small v-if="item.detail">{{ item.detail }}</small>
              </div>
              <div v-if="removing === item.id" class="todo-row-actions">
                <button type="button" class="ot-link" :disabled="Boolean(saving)" @click="removing=''">取消</button>
                <button type="button" class="ot-link aux-error" :disabled="Boolean(saving)" @click="persistItem('DELETE',item.id)">确认删除</button>
              </div>
              <div v-else class="todo-row-actions">
                <button type="button" class="ot-link" :aria-label="'修改 ' + item.title" :disabled="Boolean(saving)" @click="begin(item)">修改</button>
                <button type="button" class="ot-link aux-error" :aria-label="'删除 ' + item.title" :disabled="Boolean(saving)"
                  @click="removing=item.id; draft=null; error=''">删除</button>
              </div>
            </div>
            <label v-else :class="{done:item.checked}">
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

.departure-toolbar {display:flex;justify-content:flex-end;align-items:center;gap:8px;margin-top:5px}
.departure-toolbar .departure-add {margin-inline-end:auto}
.departure-toolbar button,.todo-editor-actions button,.todo-row-actions button {min-height:44px;min-width:44px;font-size:14px}
.departure-empty {margin:12px 0;padding:14px;border:1px dashed #d4e4ee;border-radius:10px;text-align:center;color:#436479}
.todo-editor {min-width:0;background:#f7fbfd;border:1px solid #d7e7ef;border-radius:12px;padding:12px}
.todo-editor h3 {margin:0 0 8px;color:#183b53;font-size:16px}
.todo-editor-fields,.todo-groups {min-width:0;margin:0;padding:0;border:0}
.todo-editor-fields {display:grid;gap:8px}
.todo-editor-fields>label {display:grid;gap:3px;min-width:0}
.todo-editor-fields>label,.todo-groups legend {font-size:13px;color:#294e65}
.todo-editor-fields input[type=text],.todo-editor-fields textarea {
  box-sizing:border-box;display:block;width:100%;min-width:0;min-height:44px;padding:7px 8px;
  background:#fff;border:1px solid #c8dce8;border-radius:8px;color:#183b53;font:inherit;font-size:16px;
}
.todo-editor-fields textarea {resize:vertical}
.todo-groups>div {display:flex;flex-wrap:wrap;gap:6px}
.todo-groups label {position:relative;min-width:0;cursor:pointer}
.todo-groups input[type=radio] {position:absolute;opacity:0;pointer-events:none}
.todo-groups span {
  display:grid;place-items:center;min-height:44px;padding:0 8px;border:1px solid #c8dce8;border-radius:8px;
  font-size:13px;color:#23445b;background:white;
}
.todo-groups input:checked+span {border-color:#84aec6;background:#e9f4fc;font-weight:650}
.todo-groups input:focus-visible+span {outline:2px solid #4385aa;outline-offset:2px}
.todo-editor-actions,.todo-row-actions {display:flex;align-items:center;justify-content:flex-end;gap:5px 8px;flex-wrap:wrap}
.todo-editor-actions {margin-top:9px}
.todo-edit-row {display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:3px 8px;padding:6px 2px}
.todo-copy {min-width:0;overflow-wrap:anywhere;color:#17364e}
.todo-copy.done b {text-decoration:line-through;color:#526c7a}
.todo-row-actions button {padding:0 5px}
.todo-row-actions .aux-error {margin:0;color:#923d2b}
@media(max-width:360px){
  .todo-edit-row {grid-template-columns:minmax(0,1fr)}
  .todo-row-actions {justify-content:flex-start}
}
</style>
