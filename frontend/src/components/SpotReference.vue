<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'

const props = defineProps<{ storageKey: string; place: string }>()
const saved = ref('')
const draft = ref('')
const editing = ref(false)
const error = ref('')
const status = ref('')
const input = ref<HTMLInputElement>()
const editButton = ref<HTMLButtonElement>()
const domains = new Set(['www.xiaohongshu.com', 'xiaohongshu.com', 'www.xhslink.com', 'xhslink.com'])

function noteLink(text: string) {
  for (const candidate of text.match(/https:\/\/[^\s<>"'，。！；、）】]+/gi) || []) {
    if (candidate.length > 2048) continue
    try {
      const url = new URL(candidate.replace(/[),.!;]+$/, ''))
      if (url.protocol !== 'https:' || !domains.has(url.hostname) || url.username || url.password || url.port) continue
      const short = url.hostname.endsWith('xhslink.com')
      if (short ? !/^\/(?:[a-z0-9_-]+\/)*[a-z0-9_-]+\/?$/i.test(url.pathname)
        : !/^\/(?:(?:explore|discovery\/item)\/[a-f0-9]{24}|user\/profile\/[a-f0-9]{24}\/[a-f0-9]{24})\/?$/i.test(url.pathname)) continue
      url.hash = ''
      return url.href
    } catch { /* Ignore text that is not a valid URL. */ }
  }
  return ''
}

const key = () => 'opentrip:spot-note:v1:' + props.storageKey
watch(() => props.storageKey, () => {
  try { saved.value = noteLink(localStorage.getItem(key()) || '') }
  catch { saved.value = '' }
  editing.value = false
  error.value = status.value = ''
}, { immediate: true })

async function openEditor() {
  editing.value = true
  draft.value = saved.value
  error.value = status.value = ''
  await nextTick()
  input.value?.focus()
}
async function closeEditor() {
  editing.value = false
  error.value = ''
  await nextTick()
  editButton.value?.focus()
}
function save() {
  const url = noteLink(draft.value)
  if (!url) { error.value = '请粘贴一条小红书笔记链接，或包含链接的分享文字。'; return }
  try {
    localStorage.setItem(key(), url)
    saved.value = url
    status.value = '已保存到此浏览器。'
    void closeEditor()
  } catch { error.value = '此浏览器未允许保存，链接没有保存。' }
}
function remove() {
  try {
    localStorage.removeItem(key())
    saved.value = ''
    status.value = '参考链接已移除。'
    void closeEditor()
  } catch { error.value = '链接没有移除，请重试。' }
}
</script>

<template>
  <div class="ot-reference" :aria-label="place + '的小红书参考'">
    <div v-if="!editing" class="ot-reference-actions">
      <a v-if="saved" :href="saved" target="_blank" rel="noopener noreferrer" :aria-label="'打开' + place + '的小红书参考（新标签页）'">小红书参考 <span aria-hidden="true">↗</span></a>
      <button ref="editButton" type="button" :aria-label="(saved ? '更换' : '添加') + place + '的小红书参考'" @click="openEditor">{{ saved ? '更换' : '＋ 小红书参考' }}</button>
    </div>
    <form v-else class="ot-reference-editor" @submit.prevent="save" @keydown.esc.prevent="closeEditor">
      <label>小红书参考
        <input ref="input" v-model="draft" :aria-label="place + '的笔记链接'" autocomplete="off" spellcheck="false" maxlength="3000" placeholder="粘贴笔记链接或分享文字" :aria-invalid="!!error">
      </label>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="ot-reference-actions">
        <button type="submit">保存</button><button type="button" @click="closeEditor">取消</button>
        <button v-if="saved" type="button" @click="remove">移除</button>
      </div>
    </form>
    <small v-if="status" role="status">{{ status }}</small>
  </div>
</template>

<style scoped>
.ot-reference{margin-top:10px;color:#375674}
.ot-reference-actions{display:flex;flex-wrap:wrap;gap:5px 10px;align-items:center}
.ot-reference-actions :is(button,a){display:inline-flex;align-items:center;gap:5px;min-height:34px;padding:3px 10px;border:1px solid #cfdeeb;border-radius:8px;background:#f2f7fc;color:#204f7b;font-size:13px;text-decoration:none}
.ot-reference-actions :is(button,a):hover{background:#e5f0fa}
.ot-reference-editor{max-width:100%;padding:10px;background:#f5f9fc;border:1px solid #d4e2ee;border-radius:10px}
.ot-reference-editor label{display:grid;gap:5px;font-size:13px}
.ot-reference-editor input{width:100%;min-width:0;padding:7px 9px;border:1px solid #adc5db;border-radius:6px;background:white;color:#163755;font-size:14px}
.ot-reference-editor .ot-reference-actions{margin-top:7px}
.ot-reference-editor [role=alert]{color:#8c3326;font-size:12px;margin-top:4px}
.ot-reference [role=status]{font-size:12px}
@media(max-width:690px){.ot-reference-actions :is(button,a){min-height:44px}}
</style>
