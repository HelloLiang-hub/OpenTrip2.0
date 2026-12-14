<template>
  <dialog ref="panel" id="tt-chat" class="tt-dialog" aria-labelledby="tt-title"
    @click.self="onBackdrop" @close="onClose">
    <div class="tt-shell">
      <header class="tt-head">
        <div class="tt-brandmark" aria-hidden="true">TT<svg viewBox="0 0 40 20" fill="none"><path d="m0 16 10-8 6 4L26 3l14 13" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/></svg></div>
        <div class="tt-headcopy">
          <h2 id="tt-title">TT <span>{{ t('result.chat.title') }}</span></h2>
          <p v-if="tripPlan">{{ tripPlan.city }} <span aria-hidden="true">·</span> {{ t('result.chat.duration', { n: tripPlan.days.length }) }}</p>
        </div>
        <button ref="closeButton" type="button" class="tt-close" :aria-label="t('result.chat.close')" @click="panel?.close()">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>
        </button>
      </header>

      <div ref="thread" class="tt-thread">
        <section v-if="!chatHistory.length && !submitted" class="tt-welcome">
          <h3>{{ t('result.chat.welcome') }}</h3>
          <p>{{ t('result.chat.intro') }}</p>
          <div class="tt-suggestions">
            <button v-for="key in quickQuestions" :key="key" type="button"
              :disabled="!tripPlan || chatLoading" @click="sendChatMessage(t('result.chat.' + key + 'Question'))">
              {{ t('result.chat.' + key + 'Label') }}
              <svg viewBox="0 0 20 20" width="15" height="15" fill="none" aria-hidden="true"><path d="M5 10h9m-4-4 4 4-4 4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </button>
          </div>
        </section>
        <div v-else class="tt-conversation" role="log" :aria-label="t('result.chat.title')">
          <div v-for="(msg, idx) in chatHistory" :key="idx" class="tt-message" :class="msg.role">
            <span v-if="msg.role === 'assistant'" class="tt-mini" aria-hidden="true">TT</span>
            <p class="tt-bubble">{{ msg.content }}</p>
          </div>
          <div v-if="submitted" class="tt-message user"><p class="tt-bubble">{{ submitted }}</p></div>
          <div v-if="chatLoading" class="tt-thinking" role="status">
            <span class="tt-dots" aria-hidden="true"><i></i><i></i><i></i></span>
            {{ t('result.chat.thinking') }}
          </div>
        </div>
      </div>
      <div class="tt-compose">
        <div v-if="error" class="tt-error">
          <span role="status">{{ error }}</span>
          <button type="button" @click="sendChatMessage(submitted, true)">{{ t('result.chat.retry') }}</button>
        </div>
        <form @submit.prevent="sendChatMessage()">
          <textarea ref="input" v-model="chatInput" name="tt-question" rows="1" enterkeyhint="send"
            :aria-label="t('result.chat.placeholder')" :placeholder="t('result.chat.placeholder')"
            :disabled="!tripPlan" @keydown.enter.exact="onEnter"></textarea>
          <button class="tt-send" type="submit" :aria-label="t('result.chat.send')" :title="t('result.chat.send')"
            :disabled="chatLoading || !chatInput.trim() || !tripPlan">
            <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden="true"><path d="M12 19V5m-5 5 5-5 5 5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </button>
        </form>
      </div>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { nextTick, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import axios from 'axios'
import type { ChatMessage, TripChatResponse, TripPlan } from '@/types'
import { club } from '@/services/club'
import { getRuntimeApiBaseUrl } from '@/services/api'

const props = defineProps<{ tripPlan: TripPlan | null; planId?:string }>()
const { t } = useI18n()
const panel = ref<HTMLDialogElement | null>(null)
const closeButton = ref<HTMLButtonElement | null>(null)
const thread = ref<HTMLDivElement | null>(null)
const input = ref<HTMLTextAreaElement | null>(null)
const chatInput = ref('')
const chatHistory = ref<ChatMessage[]>([])
const submitted = ref('')
const error = ref('')
const chatLoading = ref(false)
const quickQuestions = ['quickRoute', 'quickPrice', 'quickMeal']
let opener: HTMLElement | null = null
let controller: AbortController | null = null
let viewport: VisualViewport | null = null

const scrollToLatest = async () => {
  await nextTick()
  if (thread.value) thread.value.scrollTop = thread.value.scrollHeight
}

function syncViewport() {
  if (!viewport || !panel.value) return
  panel.value.style.setProperty('--tt-view-height', viewport.height + 'px')
  panel.value.style.setProperty('--tt-view-offset', Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop) + 'px')
}
function releaseViewport() {
  viewport?.removeEventListener('resize', syncViewport)
  viewport?.removeEventListener('scroll', syncViewport)
  viewport = null
}
function openChatPanel(event?: MouseEvent) {
  if (!panel.value || panel.value.open || !props.tripPlan) return
  opener = event?.currentTarget instanceof HTMLElement ? event.currentTarget : document.activeElement as HTMLElement | null
  viewport = window.visualViewport
  viewport?.addEventListener('resize', syncViewport)
  viewport?.addEventListener('scroll', syncViewport)
  syncViewport()
  panel.value.showModal()
  closeButton.value?.focus({ preventScroll: true })
  void scrollToLatest()
}
function onClose() {
  releaseViewport()
  opener?.focus({ preventScroll: true })
  opener = null
}
function onBackdrop(event: MouseEvent) {
  const bounds = panel.value?.getBoundingClientRect()
  if (bounds && (event.clientX < bounds.left || event.clientX > bounds.right ||
      event.clientY < bounds.top || event.clientY > bounds.bottom)) panel.value?.close()
}
function onEnter(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  void sendChatMessage()
}

async function sendChatMessage(question = chatInput.value, isRetry = false) {
  const text = question.trim()
  if (!text || chatLoading.value || !props.tripPlan) return
  const moveFocus = !!panel.value?.open && !isRetry && document.activeElement !== input.value
  if (!isRetry && chatInput.value.trim() === text) chatInput.value = ''
  const request = new AbortController()
  controller = request
  submitted.value = text
  error.value = ''
  chatLoading.value = true
  if (moveFocus && window.matchMedia('(pointer: fine)').matches) input.value?.focus({ preventScroll: true })
  else if (moveFocus || isRetry) closeButton.value?.focus({ preventScroll: true })
  void scrollToLatest()

  try {
    const res = await axios.post<TripChatResponse>(getRuntimeApiBaseUrl() + '/api/chat/ask', {
      message: text,
      ...(club.enabled ? {plan_id:props.planId} : {trip_plan:props.tripPlan}),
      history: club.enabled?chatHistory.value.slice(-24):chatHistory.value,
    }, { signal: request.signal, timeout: 130000 })
    if (request.signal.aborted) return
    if (res.data.success && typeof res.data.reply === 'string' && res.data.reply.trim()) {
      chatHistory.value.push({ role: 'user', content: text }, { role: 'assistant', content: res.data.reply })
      submitted.value = ''
    } else {
      error.value = t('result.chat.replyFallback')
    }
  } catch (err) {
    if (!request.signal.aborted) error.value = t(axios.isAxiosError(err) && !err.response
      ? 'result.chat.networkError' : 'result.chat.replyFallback')
  } finally {
    if (!request.signal.aborted) {
      controller = null
      chatLoading.value = false
      void scrollToLatest()
    }
  }
}
onUnmounted(() => { releaseViewport(); controller?.abort() })
defineExpose({ openChatPanel })
</script>

<style scoped>
.tt-dialog {
  --tt-ink:#173b5b;
  --tt-muted:#506c84;
  --tt-edge:#d4e3ef;
  --tt-accent:#245d92;
  --tt-limit:var(--tt-view-height, 100dvh);
  position:fixed;
  inset:auto max(24px, env(safe-area-inset-right)) max(24px, env(safe-area-inset-bottom)) auto;
  margin:0;
  padding:0;
  width:min(416px, calc(100vw - 48px));
  height:min(554px, calc(var(--tt-limit) - 48px));
  max-width:none;
  max-height:none;
  border:1px solid #d3e4ef;
  border-radius:21px;
  color:var(--tt-ink);
  background:#f7fbfe;
  background:rgba(248,252,255,.97);
  -webkit-backdrop-filter:blur(18px);
  backdrop-filter:blur(18px);
  box-shadow:0 18px 60px #173b5b28, 0 2px 8px #173b5b12;
  overflow:hidden;
}
.tt-dialog[open] { animation:tt-open .19s ease-out both }
.tt-dialog::backdrop { background:#13355026 }
.tt-dialog button, .tt-dialog textarea {font:inherit}
.tt-dialog button:focus-visible {outline:2px solid var(--tt-accent);outline-offset:2px}
.tt-shell {height:100%;display:grid;grid-template-rows:auto minmax(0,1fr) auto}
.tt-head {
  display:flex;gap:12px;align-items:center;padding:14px 16px;
  border-bottom:1px solid var(--tt-edge);background:#eef6fbe3;
}
.tt-brandmark {
  position:relative;isolation:isolate;overflow:hidden;flex:none;display:grid;place-items:center;
  width:42px;height:42px;border-radius:12px;border:1px solid #286391;
  background:#225a88;color:#fff;font-size:16px;font-weight:800;letter-spacing:.04em;
}
.tt-brandmark svg {position:absolute;inset:auto 0 0;width:100%;color:#bce7ff70;z-index:-1}
.tt-headcopy {min-width:0}
.tt-head h2,.tt-head p,.tt-welcome h3,.tt-welcome p {margin:0}
.tt-head h2 {font-size:17px;font-weight:780;line-height:1.25;color:var(--tt-ink)}
.tt-head h2 span {margin-inline-start:4px;font-size:13px;font-weight:560;color:var(--tt-muted)}
.tt-head p {margin-top:3px;font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--tt-muted)}
.tt-close,.tt-send {display:grid;place-items:center;flex:none;border-radius:9px;cursor:pointer}
.tt-close {margin-inline-start:auto;width:40px;height:40px;background:transparent;border:1px solid transparent;color:var(--tt-muted)}
.tt-thread {min-height:0;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;padding:20px 17px}
.tt-welcome {padding:10px 2px}
.tt-welcome h3 {color:var(--tt-ink);font-weight:740;line-height:1.3;font-size:clamp(22px, 4.6vw, 27px);letter-spacing:-.025em}
.tt-welcome p {margin-top:8px;color:var(--tt-muted);line-height:1.55;font-size:13px}
.tt-suggestions {display:grid;gap:7px;margin-top:20px}
.tt-suggestions button {
  display:flex;align-items:center;justify-content:space-between;gap:8px;text-align:start;
  min-height:43px;padding:7px 12px;background:#fff9;border:1px solid var(--tt-edge);
  border-radius:9px;font-size:13px;font-weight:620;color:var(--tt-accent);cursor:pointer;
}
.tt-suggestions svg {flex:none}
.tt-conversation {display:flex;flex-direction:column;gap:12px}
.tt-message {align-self:flex-start;display:flex;align-items:flex-start;gap:7px;max-width:95%}
.tt-message.user {align-self:flex-end}
.tt-mini {flex:none;display:grid;place-items:center;width:25px;height:25px;border-radius:8px;background:#e4f1fc;color:#255e8f;font-size:10px;font-weight:780}
.tt-bubble {
  margin:0;min-width:0;padding:9px 12px;border-radius:4px 13px 13px;
  background:#fff;border:1px solid #e0ebf3;color:var(--tt-ink);
  white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px;line-height:1.65;
}
.tt-message.user .tt-bubble {border-radius:13px 4px 13px 13px;background:#e4f1fc;border-color:#d2e6f7}
.tt-thinking {display:flex;align-items:center;gap:7px;color:var(--tt-muted);font-size:12px}
.tt-dots {display:flex;align-items:center;gap:3px}
.tt-dots i {width:4px;height:4px;background:#3d78a9;border-radius:50%;animation:tt-think 1.25s ease-in-out infinite}
.tt-dots i:nth-child(2) {animation-delay:.15s}
.tt-dots i:nth-child(3) {animation-delay:.3s}
.tt-compose {padding:11px 14px 13px;background:#f1f7fc;border-top:1px solid var(--tt-edge)}
.tt-compose form {
  display:flex;align-items:flex-end;gap:8px;padding:5px 5px 5px 10px;
  border:1px solid #cddfeb;border-radius:12px;background:#fff;
}
.tt-compose form:focus-within {border-color:#75a0c7;box-shadow:0 0 0 2px #dcecf9}
.tt-compose textarea {
  flex:1;min-width:0;min-height:40px;max-height:96px;padding:8px 0;border:0;outline:none;
  background:transparent;resize:none;font-size:16px;line-height:1.5;color:var(--tt-ink);
  field-sizing:content;
}
.tt-compose textarea::placeholder {color:#597087}
.tt-send {width:40px;height:40px;border:1px solid var(--tt-accent);background:var(--tt-accent);color:white}
.tt-send:disabled {background:#e9f2f8;border-color:#e9f2f8;color:#526e85;cursor:default}
.tt-error {display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;font-size:12px;color:#755025}
.tt-error button {padding:0 5px;min-height:30px;background:none;border:0;border-radius:5px;color:var(--tt-accent);font-weight:700;white-space:nowrap;cursor:pointer}
@media (hover:hover) {
  .tt-suggestions button:hover:not(:disabled),.tt-close:hover {background:#e5f1fa;border-color:#c6def1}
  .tt-send:hover:not(:disabled) {background:#194c79}
  .tt-dialog button:not(:disabled) {transition:background-color .15s,border-color .15s,transform .15s}
  .tt-dialog button:not(:disabled):active {transform:translateY(1px)}
}
@media (max-width:700px) {
  .tt-dialog {
    inset:auto 0 var(--tt-view-offset, 0px);
    width:auto;height:min(608px, 84dvh, calc(var(--tt-limit) - 12px));border-radius:22px 22px 0 0;border-bottom:0;
  }
  .tt-head {padding:12px max(14px,env(safe-area-inset-right)) 12px max(14px, env(safe-area-inset-left))}
  .tt-thread {padding:16px max(15px,env(safe-area-inset-right)) 16px max(15px,env(safe-area-inset-left))}
  .tt-close,.tt-send {width:44px;height:44px}
  .tt-suggestions button,.tt-error button {min-height:44px}
  .tt-compose {padding:9px max(12px,env(safe-area-inset-right)) max(11px,env(safe-area-inset-bottom)) max(12px,env(safe-area-inset-left))}
  .tt-bubble {font-size:14px}
}
@keyframes tt-open {from {opacity:.5;transform:translateY(7px)} to {opacity:1;transform:none}}
@keyframes tt-think {0%,65%,100% {opacity:.48} 35% {opacity:1}}
@media(prefers-reduced-motion:reduce) {
  .tt-dialog[open],.tt-dots i {animation:none}
  .tt-dialog button {transition:none!important}
}
</style>

<style>
html:has(.tt-dialog[open]) {overflow:hidden}
</style>

