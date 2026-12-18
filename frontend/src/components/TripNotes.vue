<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { updateTripText } from '@/services/api'

const props=defineProps<{planId:string; notes:string}>()
const emit=defineEmits<{saved:[text:string]}>()
const active=ref(false)
const saving=ref(false)
const draft=ref('')
const original=ref('')
const error=ref('')
const editor=ref<HTMLTextAreaElement>()
const trigger=ref<HTMLButtonElement>()

async function begin() {
  original.value=props.notes
  draft.value=props.notes
  error.value=''
  active.value=true
  await nextTick()
  editor.value?.focus()
}
async function close() {
  active.value=false
  await nextTick()
  trigger.value?.focus({preventScroll:true})
}
// 只保存旅行备注，不重跑规划，也不覆盖别的页面刚保存的内容。
async function save() {
  if (!props.planId || saving.value) return
  error.value=''
  if (draft.value === original.value) { await close(); return }
  saving.value=true
  try {
    await updateTripText(props.planId,0,{notes:{before:original.value,text:draft.value},spots:[]})
    emit('saved',draft.value)
    await close()
  } catch (e) {
    error.value=e instanceof Error ? e.message : '暂时无法保存，草稿已保留。'
  } finally {
    saving.value=false
  }
}
</script>

<template>
  <section class="ot-check ot-trip-notes" aria-labelledby="travel-notes-title">
    <header class="travel-notes-heading">
      <h3 id="travel-notes-title">旅行备注</h3>
      <button v-if="planId && !active" ref="trigger" class="ot-link" type="button" @click="begin">
        {{ notes ? '编辑备注' : '添加备注' }}
      </button>
    </header>
    <p v-if="!active && notes">{{ notes }}</p>
    <form v-if="active" class="travel-notes-editor" @submit.prevent="save">
      <textarea ref="editor" v-model="draft" aria-label="旅行备注内容" rows="4"
        :maxlength="Math.max(6000,original.length)" :disabled="saving" />
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="travel-notes-actions">
        <button class="ot-link" type="button" :disabled="saving" @click="close">取消</button>
        <button class="ot-primary" type="submit" :disabled="saving">{{ saving ? '正在保存…' : '保存备注' }}</button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.travel-notes-heading,.travel-notes-editor{width:100%;min-width:0}
.travel-notes-heading,.travel-notes-actions{display:flex;align-items:center;justify-content:space-between;gap:8px}
.travel-notes-actions{justify-content:flex-end;flex-wrap:wrap;margin-top:8px}
.travel-notes-heading button,.travel-notes-actions button{min-height:44px;min-width:44px}
.travel-notes-editor textarea{box-sizing:border-box;width:100%;min-width:0;resize:vertical;padding:9px 10px;font-size:16px;line-height:1.6;color:#19354f;border:1px solid #c8dce8;border-radius:8px;background:#fcfeff}
.travel-notes-editor [role=alert]{color:#923d2b}
</style>
