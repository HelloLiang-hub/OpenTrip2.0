<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { clubApi } from '@/services/club'
const props=defineProps<{providers:Record<string,string>;services:Record<string,string>;tools:Record<string,string>}>()
type Counters={attempts:number;ok:number;failures:number;usage_samples:number;input_tokens:number;output_tokens:number}
type Service={provider:string;service:string}
type Stats={selection:string;period:'day'|'month';timezone:string;tracked_since:number|null;totals:Counters
  services:(Service & Counters)[];options:Service[];daily:({day:string}&Counters)[]
  tool_totals:{action:string;provider?:string;executed:number;skipped:number}[]}

function todayInShanghai() {
  const parts=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date())
  const part=(type:string)=>parts.find(p=>p.type===type)?.value || ''
  return [part('year'),part('month'),part('day')].join('-')
}

const now=todayInShanghai()
const period=ref<'day'|'month'>('day'),day=ref(now),month=ref(now.slice(0,7))
const provider=ref(''),service=ref(''),busy=ref(false),err=ref('')
const result=ref<Stats>()
const dataAsOf=ref('')
const asOf=computed(()=>result.value?.tracked_since ? new Date(result.value.tracked_since*1000)
  .toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}) : '')
const maxCalls=computed(()=>Math.max(1,...(result.value?.daily || []).map(r=>r.attempts)))
const serviceChoices=computed(()=>[...new Set((result.value?.options || []).map(o=>o.service))])
const serviceTitle=(id:string)=>props.services[id] || id
const fmt=(value:number)=>value.toLocaleString('zh-CN')
// 固定以北京时间划日；日期是请求发起日期，不是旅游日期。
async function refresh(){
  if(busy.value) return
  busy.value=true;err.value=''
  const selection=period.value==='day'?day.value:month.value
  if (!selection) {err.value='请先选择日期或月份。';busy.value=false;return}
  try {
    const query=new URLSearchParams({period:period.value,date:selection,provider:provider.value,service:service.value})
    result.value=await clubApi<Stats>('/admin/usage/statistics?'+query)
    dataAsOf.value=result.value.selection
  } catch(e) {
    result.value=undefined
    err.value=(e as Error).message
  } finally {busy.value=false}
}
function changePeriod(p:'day'|'month'){
  if(period.value===p)return
  period.value=p;service.value='';void refresh()
}
function current(){
  day.value=now;month.value=now.slice(0,7);service.value='';void refresh()
}
onMounted(refresh)
</script>

<template>
<section class="ot-usage-stats" :aria-busy="busy" aria-labelledby="usage-stat-heading">
  <header class="usage-head">
    <div><h2 id="usage-stat-heading">调用统计</h2><p>按北京时间统计实际发出的外部请求。</p></div>
    <div class="usage-period" aria-label="统计周期">
      <button type="button" :aria-pressed="period==='day'" :disabled="busy" @click="changePeriod('day')">按天</button>
      <button type="button" :aria-pressed="period==='month'" :disabled="busy" @click="changePeriod('month')">按月</button>
    </div>
  </header>
  <form class="usage-filter" @submit.prevent="refresh">
    <label v-if="period==='day'" class="usage-date">日期<input v-model="day" type="date" required :disabled="busy" @change="service=''"></label>
    <label v-else class="usage-date">月份<input v-model="month" type="month" required placeholder="YYYY-MM" :disabled="busy" @change="service=''"></label>
    <label>服务商
      <select v-model="provider" :disabled="busy" @change="service='';refresh()">
        <option value="">全部服务商</option>
        <option v-for="(name,key) in providers" :key="key" :value="key">{{ name }}</option>
      </select>
    </label>
    <label>接口 / 模型
      <select v-model="service" :disabled="busy || !serviceChoices.length">
        <option value="">全部接口 / 模型</option>
        <option v-for="code in serviceChoices" :key="code" :value="code">{{ serviceTitle(code) }}</option>
      </select>
    </label>
    <div class="usage-actions">
      <button type="submit" class="usage-primary" :disabled="busy">{{ busy?'加载中…':'查询' }}</button>
      <button type="button" :disabled="busy" @click="current">{{period==='day'?'今天':'本月'}}</button>
    </div>
  </form>
  <p v-if="err" role="alert" class="usage-error">{{ err }}</p>
  <template v-if="result">
    <p class="usage-period-caption">{{ dataAsOf }} · 北京时间</p>
    <div class="usage-summary">
      <div><span>发起请求</span><strong>{{ fmt(result.totals.attempts) }}</strong></div>
      <div><span>成功响应</span><strong>{{ fmt(result.totals.ok) }}</strong></div>
      <div><span>失败记录</span><strong>{{ fmt(result.totals.failures) }}</strong></div>
      <div><span>已报告 Token（入 / 出）</span><strong v-if="result.totals.usage_samples">{{ fmt(result.totals.input_tokens) }} / {{ fmt(result.totals.output_tokens) }}</strong><strong v-else>—</strong></div>
    </div>
    <section aria-label="服务分项" class="usage-section">
      <h3>服务分项</h3>
      <p v-if="!result.services.length" class="usage-empty">在这个条件下没有新的外部调用记录。</p>
      <div v-else class="usage-scroll"><table>
        <thead><tr><th>服务</th><th>发起</th><th>成功响应</th><th>失败记录</th><th>已报告 Token（入 / 出）</th></tr></thead>
        <tbody><tr v-for="r in result.services" :key="r.provider+'/'+r.service">
          <th scope="row">{{ providers[r.provider] || r.provider }} · {{ serviceTitle(r.service) }}</th>
          <td>{{ fmt(r.attempts) }}</td><td>{{ fmt(r.ok) }}</td><td>{{ fmt(r.failures) }}</td>
          <td>{{ r.usage_samples ? fmt(r.input_tokens)+' / '+fmt(r.output_tokens) : '—' }}</td>
        </tr></tbody>
      </table></div>
    </section>
    <section v-if="result.period==='month' && result.totals.attempts" class="usage-section" aria-label="月内每日调用">
      <h3>月内每日调用</h3>
      <ol class="usage-bars"><li v-for="d in result.daily" :key="d.day">
        <time :datetime="d.day">{{ d.day.slice(5) }}</time>
        <span class="usage-track" aria-hidden="true"><i :style="{width:(d.attempts/maxCalls*100)+'%'}"></i></span>
        <b>{{ fmt(d.attempts) }} 次</b>
      </li></ol>
    </section>
    <section v-if="result.tool_totals.length" class="usage-section" aria-label="Agent 工具汇总">
      <h3>Agent 工具 <small>与外部请求分开计数</small></h3>
      <div class="usage-scroll"><table>
        <thead><tr><th>工具</th><th>厂商</th><th>已执行</th><th>因预算跳过</th></tr></thead>
        <tbody><tr v-for="t in result.tool_totals" :key="t.action">
          <th scope="row">{{ tools[t.action] || t.action }}</th><td>{{ providers[t.provider || ''] || t.provider || '—' }}</td><td>{{ fmt(t.executed) }}</td><td>{{ fmt(t.skipped) }}</td>
        </tr></tbody>
      </table></div>
    </section>
    <p class="usage-foot">外部调用统计自 {{ asOf || '启用时' }} 开始，不回填历史。含重试及规划期间的补查；缓存命中不会重复计入。响应成功后也可能读流失败，两项可能重叠。调用量不等于账单。</p>
  </template>
</section>
</template>

<style scoped>
.ot-usage-stats{color:#193850;min-width:0}
.usage-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:14px;flex-wrap:wrap}
.usage-head h2,.usage-section h3{margin:0 0 6px}.usage-head p,.usage-foot,.usage-period-caption{font-size:.84rem;color:#4a677e;margin:0}
.usage-period,.usage-actions{display:flex;gap:6px;align-items:end;flex-wrap:wrap}
.usage-period button,.usage-actions button{font:inherit;min-height:38px;padding:6px 12px;border:1px solid #c5d9eb;border-radius:8px;background:#f7fbff;color:#20496a;cursor:pointer}
.usage-period button[aria-pressed=true],.usage-actions .usage-primary{background:#225c91;color:#fff;border-color:#225c91}
.usage-filter{display:grid;grid-template-columns:minmax(120px,1fr) repeat(2,minmax(125px,1fr)) auto;gap:8px;margin:0 0 14px;align-items:end}
.usage-filter label{display:grid;grid-template-columns:minmax(0,1fr);gap:5px;min-width:0;font-size:.84rem;font-weight:600}
.usage-filter input,.usage-filter select{font:inherit;font-size:1rem;box-sizing:border-box;width:100%;min-width:0;max-width:100%;min-height:38px;padding:5px 8px;border:1px solid #c5d9eb;border-radius:8px;background:#fbfdff;color:inherit}
.usage-summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:12px 0 18px}
.usage-summary div{display:grid;gap:6px;padding:11px;border-radius:10px;border:1px solid #dce8f1;background:#f0f7fc}
.usage-summary span{font-size:.78rem;color:#3d617d}.usage-summary strong{font-size:1.14rem;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.usage-section{margin:18px 0}.usage-section small{font-size:.78rem;font-weight:400;color:#4a677e}
.usage-scroll{overflow:auto}.usage-scroll table{width:100%;min-width:450px;border-collapse:collapse;text-align:left;font-size:.88rem}
.usage-scroll td,.usage-scroll th{padding:8px;border-bottom:1px solid #dbe8f1}.usage-scroll th{font-weight:650}
.usage-scroll td{font-variant-numeric:tabular-nums}.usage-scroll thead{background:#edf5fb}
.usage-bars{list-style:none;padding:0;margin:10px 0;display:grid;gap:5px}
.usage-bars li{display:grid;grid-template-columns:45px minmax(0,1fr) 64px;align-items:center;gap:10px;font-size:.82rem}
.usage-track{height:7px;background:#e9f1f7;border-radius:6px;overflow:hidden}.usage-track i{height:100%;display:block;background:#619dcc}
.usage-error{color:#a32e2c}.usage-empty{font-size:.88rem;color:#4a677e}
@media (max-width: 690px) {
  .usage-head {display: grid; grid-template-columns: 1fr auto; align-items: center; gap: 4px}
  .usage-head > div:first-child {display: contents}
  .usage-head h2 {font-size: 19px; margin: 0}
  .usage-head p {grid-area: 2/1/3/-1; font-size: 13px}
  .usage-filter {grid-template-columns: repeat(2,minmax(0,1fr)); gap: 12px 8px}
  .usage-filter :is(input,select),.usage-actions button,.usage-period button {
    min-height: 44px; border-radius: 10px; padding-inline: 6px; font-weight: 400;
  }
  /* 手机原生日期控件会按内容撑宽，单独一行，避免遮住服务商。 */
  .usage-date,.usage-actions {grid-column: 1/-1; min-width: 0}
  .usage-date input {display: block; text-align: start}
  .usage-date input::-webkit-date-and-time-value {min-width: 0; margin: 0; text-align: start}
  .usage-actions,.usage-period {flex-wrap: nowrap}
  .usage-actions button {flex: 1; white-space: nowrap}
  .usage-period button {padding-inline: 12px; border: 0; font-size: 14px}
  .usage-period button[aria-pressed=true],.usage-actions .usage-primary {background: var(--ocean)}
  .usage-summary {grid-template-columns: repeat(3,minmax(0,1fr)); gap: 0; background: #eff6fb; border-radius: 12px; padding: 12px}
  .usage-summary div {background: none; border: 0; padding: 0; min-width: 0}
  .usage-summary div:last-child {grid-column: 1/-1; border-top: 1px solid #d6e5ee; border-radius: 0; margin-top: 12px; padding-top: 10px}
  .usage-summary strong {font-size: 17px}
  .usage-scroll thead th {white-space: nowrap}
  .usage-scroll th:first-child {position: sticky; left: 0; background: #f3f8fc; min-width: 100px; max-width: 120px; overflow-wrap: anywhere}
}
@media (max-width: 370px) {
  .usage-filter {grid-template-columns: minmax(0,1fr)}
}
</style>
