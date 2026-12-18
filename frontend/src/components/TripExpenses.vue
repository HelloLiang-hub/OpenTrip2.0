<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { CloseOutlined, DownOutlined } from '@ant-design/icons-vue'
import DepartureDatePicker from '@/components/DepartureDatePicker.vue'
import { clubApi } from '@/services/club'

const categories = {
  transport:'交通', lodging:'住宿', food:'餐饮', tickets:'门票', shopping:'购物', other:'其他',
} as const
type Category = keyof typeof categories
type Expense = { id:string; date:string; category:Category; amount_cents:number; note:string }
type Ledger = { items:Expense[]; total_cents:number }
const props = defineProps<{ planId: string }>()
const state=ref<Ledger>()
const breakdown = computed(() => {
  const ledger = state.value
  if (!ledger || ledger.total_cents <= 0) return []
  const totals = new Map<Category, number>()
  for (const item of ledger.items) totals.set(item.category, (totals.get(item.category) ?? 0) + item.amount_cents)
  return Array.from(totals, ([key, cents]) => ({
    key, label: categories[key], percent: cents * 100 / ledger.total_cents,
  })).sort((a,b) => b.percent - a.percent)
})
const loading=ref(false)
const saving=ref(false)
const open=ref(false)
const editing=ref('')
const removing=ref('')
const notice=ref('')
const error=ref('')
const amount=ref('')
const date=ref('')
const category=ref<Category>('other')
const categoryDialog=ref<HTMLDialogElement>()
const categoryOpen=ref(false)
function openCategory() {
  categoryDialog.value?.showModal()
  categoryOpen.value=!!categoryDialog.value?.open
}
function selectCategory(value: Category) {
  category.value=value
  categoryDialog.value?.close()
}
const note=ref('')
let requestVersion=0

const money=(cents: number) => new Intl.NumberFormat('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2}).format(cents/100)
const path=(id: string) => '/trip/status/'+encodeURIComponent(id)+'/expenses'
const detail=(e: unknown) => e instanceof Error ? e.message : '账单操作未完成，请稍后重试。'
function today() {
  const now=new Date()
  return new Date(now.getTime()-now.getTimezoneOffset()*60_000).toISOString().slice(0,10)
}
function begin(item?: Expense) {
  editing.value=item?.id ?? ''
  date.value=item?.date ?? today()
  amount.value=item ? (item.amount_cents/100).toFixed(2) : ''
  category.value=item?.category ?? 'other'
  note.value=item?.note ?? ''
  removing.value=''; notice.value=''; error.value=''; open.value=true
}
async function load() {
  const id=props.planId, n=++requestVersion
  state.value=undefined; error.value=''; notice.value=''; open.value=false; removing.value=''
  loading.value=Boolean(id); saving.value=false
  if (!id) return
  try {
    const result=await clubApi<Ledger>(path(id))
    if (n===requestVersion) state.value=result
  } catch(e) {
    if (n===requestVersion) error.value=detail(e)
  } finally {
    if (n===requestVersion) loading.value=false
  }
}

// 金额按分提交，避免连续累加小数的误差。
async function submit() {
  if (!props.planId || saving.value) return
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date.value)) { error.value='请选择消费日期。'; return }
  const digits=amount.value.trim().match(/^(\d{1,7})(?:\.(\d{1,2}))?$/)
  const cents=digits ? Number(digits[1])*100+Number((digits[2] ?? '').padEnd(2,'0')) : 0
  if (cents > 99_999_999) { error.value='单笔金额不能超过 999,999.99 元。';return }
  if (!cents) { error.value='请输入大于 0 的金额，最多保留两位小数。';return }
  const suffix=editing.value ? '/'+encodeURIComponent(editing.value) : ''
  const n=requestVersion
  saving.value=true; error.value=''; notice.value=''
  try {
    const result=await clubApi<Ledger>(path(props.planId)+suffix,suffix?'PUT':'POST',{
      date:date.value,category:category.value,amount_cents:cents,note:note.value.trim(),
    })
    if (n===requestVersion) {state.value=result;open.value=false;notice.value=suffix?'账单已更新。':'已记一笔。'}
  } catch(e) {
    if (n===requestVersion) error.value=detail(e)
  } finally {
    if (n===requestVersion) saving.value=false
  }
}
async function remove(id: string) {
  if (saving.value || !state.value || removing.value!==id || !props.planId) return
  const n=requestVersion; saving.value=true;error.value='';notice.value=''
  try {
    const result=await clubApi<Ledger>(path(props.planId)+'/'+encodeURIComponent(id),'DELETE')
    if (n===requestVersion) {state.value=result;removing.value='';notice.value='这笔消费已删除。'}
  } catch(e) {
    if (n===requestVersion) error.value=detail(e)
  } finally {
    if (n===requestVersion) saving.value=false
  }
}
watch(() => props.planId, () => void load(), {immediate:true})
onBeforeUnmount(()=>{requestVersion++})
</script>

<template>
  <div class="trip-expenses">
    <p v-if="!planId" class="expense-note">请从历史行程打开这份路书，再记录消费。</p>
    <p v-else-if="loading" class="expense-note trip-loading" role="status">正在加载账单…</p>
    <div v-if="!open && error" role="alert" class="expense-error">{{ error }} <button v-if="!state" type="button" class="ot-link" @click="load">重试</button></div>
    <p v-if="notice" role="status" class="expense-note">{{ notice }}</p>
    <template v-if="state">
      <div class="expense-summary">
        <div><span>已记实际支出 · {{ state.items.length }} 笔</span><strong>¥{{ money(state.total_cents) }}</strong></div>
        <button v-if="!open" class="ot-primary" type="button" :disabled="saving" @click="begin()">记一笔</button>
      </div>
      <section v-if="!open && breakdown.length" class="expense-chart" aria-label="分类支出占比">
        <div class="expense-bar" aria-hidden="true">
          <span v-for="part in breakdown" :key="part.key" :data-type="part.key" :style="{flexGrow:part.percent}" />
        </div>
        <ul>
          <li v-for="part in breakdown" :key="part.key" :data-type="part.key">
            {{ part.label }} {{ part.percent < 0.05 ? '<0.1' : Number(part.percent.toFixed(1)) }}%
          </li>
        </ul>
      </section>
      <form v-if="open" class="expense-form" @submit.prevent="submit">
        <h3>{{ editing ? '编辑消费' : '新增消费' }}</h3>
        <fieldset :disabled="saving">
          <DepartureDatePicker v-model="date" class="expense-date" input-id="expense-date" label="日期" :disabled="saving" />
          <div class="expense-category">
            <label id="expense-category-label" for="expense-category">分类</label>
            <button id="expense-category" type="button" class="expense-category-control"
              aria-haspopup="dialog" :aria-expanded="categoryOpen" aria-controls="expense-categories"
              aria-labelledby="expense-category-label expense-category-value" @click="openCategory">
              <span id="expense-category-value">{{ categories[category] }}</span><DownOutlined aria-hidden="true" />
            </button>
          </div>
          <label>金额（元）<input v-model="amount" inputmode="decimal" required maxlength="10" placeholder="0.00"></label>
          <label class="expense-note-field">备注（选填）<input v-model="note" maxlength="120" placeholder="例如：机场到酒店"></label>
        </fieldset>
        <dialog id="expense-categories" ref="categoryDialog" aria-labelledby="expense-categories-title"
          @close="categoryOpen=false" @click.self="categoryDialog?.close()">
          <section class="expense-category-panel">
            <header><h3 id="expense-categories-title">选择分类</h3>
              <button type="button" aria-label="关闭分类" @click="categoryDialog?.close()"><CloseOutlined /></button>
            </header>
            <div class="expense-category-options">
              <button v-for="(label,key) in categories" :key="key" type="button"
                :aria-pressed="category === key" @click="selectCategory(key)">{{ label }}</button>
            </div>
          </section>
        </dialog>
        <p v-if="error" class="expense-error" role="alert">{{ error }}</p>
        <div class="expense-actions">
          <button type="button" class="ot-link" :disabled="saving" @click="open=false;error=''">取消</button>
          <button type="submit" class="ot-primary" :disabled="saving">{{ saving ? '正在保存…' : '保存账单' }}</button>
        </div>
      </form>
      <div v-if="!state.items.length && !open" class="expense-empty"><p>还没有消费记录。</p><small>这里不会自动带入预估费用。</small></div>
      <ul v-else-if="state.items.length" class="expense-list" aria-label="消费明细">
        <li v-for="item in state.items" :key="item.id">
          <div class="expense-copy">
            <b>{{ item.note || categories[item.category] }}</b>
            <span>{{ item.date }} · {{ categories[item.category] }}</span>
          </div>
          <strong>¥{{ money(item.amount_cents) }}</strong>
          <div class="expense-row-actions">
            <template v-if="removing === item.id">
              <button type="button" class="ot-link" :disabled="saving" @click="removing=''">取消</button>
              <button type="button" class="ot-link expense-error" :disabled="saving" @click="remove(item.id)">确认删除</button>
            </template>
            <template v-else>
              <button type="button" class="ot-link" :disabled="saving || open" @click="begin(item)">编辑</button>
              <button type="button" class="ot-link" :disabled="saving || open" @click="removing=item.id">删除</button>
            </template>
          </div>
        </li>
      </ul>
    </template>
  </div>
</template>

<style scoped>
.expense-summary {display:flex;align-items:center;justify-content:space-between;gap:10px 18px;flex-wrap:wrap;padding-block:4px 12px}
.expense-summary > div {min-width:0}
.expense-summary span {display:block;color:#426479;font-size:13px}
.expense-summary strong {display:block;color:#163f5a;font-size:clamp(28px,8vw,36px);line-height:1.2;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.expense-form {margin-top:14px;border:1px solid #dbe8ef;border-radius:12px;padding:clamp(11px,2.2vw,17px);background:#f8fbfd}
.expense-form h3 {margin:0 0 8px;color:#23445b}
.expense-form fieldset {border:0;margin:0;padding:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;min-inline-size:0}
.expense-form label {display:flex;flex-direction:column;min-inline-size:0;gap:3px;color:#294e65;font-size:13px}
.expense-form input,.expense-category-control {box-sizing:border-box;height:44px;width:100%;min-width:0;font-size:16px;color:#17364e;background:#fcfeff;border:1px solid #c8dce8;border-radius:8px;padding:5px 8px}
.expense-date,.expense-category {min-width:0;display:grid;gap:3px;--trip-field-height:44px}
.expense-date :deep(label) {color:#294e65;font-size:13px}
.expense-category-control {display:flex;align-items:center;justify-content:space-between;gap:8px;text-align:left;cursor:pointer}
.expense-category-control .anticon {flex:none;color:#396689}
#expense-categories {
  box-sizing:border-box;width:min(340px,calc(100% - 24px));max-height:calc(100% - 24px);max-height:calc(100dvh - 24px);
  margin:auto;padding:0;overflow:auto;border:1px solid #cadae8;border-radius:16px;background:#fff;color:#19354f;
}
#expense-categories::backdrop {background:#142e4966}
.expense-category-panel {padding:14px}
.expense-category-panel header {display:flex;align-items:center;justify-content:space-between;margin-bottom:8px}
.expense-category-panel header h3 {margin:0}
.expense-category-panel button {min-height:44px;min-width:44px;border:1px solid #d3e2ed;border-radius:8px;background:#f8fbfd;color:#23445b;font-size:16px;cursor:pointer}
.expense-category-options {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.expense-category-options button[aria-pressed=true] {background:#eaf4fc;border-color:#7eaec9;font-weight:650}
.expense-note-field {grid-column:1/-1}
.expense-actions,.expense-row-actions {display:flex;justify-content:flex-end;align-items:center;gap:5px 12px;flex-wrap:wrap}
.expense-actions {margin-top:10px}
.expense-list {list-style:none;padding:0;margin:14px 0 0;border-top:1px solid var(--rule)}
.expense-list li {display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:4px 14px;align-items:center;padding:8px 0}
.expense-list li + li {border-top:1px solid var(--rule)}
.expense-copy {min-width:0;overflow-wrap:anywhere;color:#17364e}
.expense-copy span {display:block;color:#4c6779;font-size:12px}
.expense-list li > strong {font-variant-numeric:tabular-nums;color:#123d5a}
.expense-row-actions {gap:4px}
.expense-actions button,.expense-row-actions button,.expense-summary button {min-height:38px;padding-inline:12px;font-size:13px}
.expense-row-actions button {min-width:44px;padding-inline:7px}
.expense-note,.expense-error {margin:8px 0;line-height:1.6}
.expense-error {color:#923d2b}
.expense-empty {margin-top:14px;padding:20px 14px;text-align:center;border:1px dashed #c9dce8;border-radius:12px;background:#f8fbfd;color:#2d5169}
.expense-empty p {margin:0 0 4px;font-weight:650;font-size:14px}
.expense-empty small {color:#4d6a7e}
@media(max-width:600px){
 .expense-list li {grid-template-columns:minmax(0,1fr) auto;column-gap:8px}
 .expense-row-actions {grid-column:1/-1;margin-top:-6px}
 .expense-form fieldset {grid-template-columns:repeat(2,minmax(0,1fr))}
 .expense-form .expense-date {grid-column:1/-1}
 .expense-actions button,.expense-row-actions button,.expense-summary button {min-height:44px}
}
.expense-chart {font-size:13px; color:var(--trip-copy); font-variant-numeric:tabular-nums}
.expense-chart [data-type] {--category:#77889d}
.expense-chart [data-type=lodging] {--category:#176ba1}
.expense-chart [data-type=food] {--category:#d98848}
.expense-chart [data-type=transport] {--category:#469b90}
.expense-chart [data-type=tickets] {--category:#8a79ac}
.expense-chart [data-type=shopping] {--category:#bb6680}
.expense-bar {display:flex;gap:2px;height:8px;border-radius:5px;overflow:hidden}
.expense-bar span,.expense-chart li::before {background:var(--category)}
.expense-chart ul {display:flex;flex-wrap:wrap;gap:6px 16px;padding:0;margin:12px 0}
.expense-chart li {display:flex;align-items:center;gap:6px}
.expense-chart li::before {content:'';width:8px;height:8px;border-radius:50%}
@media(max-width:520px){.expense-chart ul {display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}}
.expense-summary .ot-primary {background:var(--ocean);border:0;border-radius:12px;box-shadow:none;min-height:44px}
</style>
