<script setup lang="ts">
import { defineAsyncComponent, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import OpenTripHeader from '@/components/OpenTripHeader.vue'
import ClubUsageStats from '@/components/ClubUsageStats.vue'
import { clubApi, type AgentEvent } from '@/services/club'
import type { TripPlan } from '@/types'

const ClubWorkflowReplay=defineAsyncComponent(()=>import('@/components/ClubWorkflowReplay.vue'))
const desktopReplay=ref(false)
let replayMedia:MediaQueryList|undefined
// 窄屏或触屏设备不挂载流程图，原有调用记录不受影响。
function syncReplayViewport(){ desktopReplay.value=replayMedia?.matches??false }
onMounted(()=>{
  replayMedia=window.matchMedia('(min-width: 1024px) and (hover: hover) and (pointer: fine)')
  syncReplayViewport()
  replayMedia.addEventListener('change',syncReplayViewport)
})
onUnmounted(()=>replayMedia?.removeEventListener('change',syncReplayViewport))

type Invite={id:string;label:string;created:number;expires:number;max_uses:number;uses:number;revoked:number;code?:string|null;used_by:{username:string;at:number}[]}
type User={id:string;username:string;role:string;active:number;quota:number;used:number}
type Trip={id:string;username:string;city:string;start_date:string;end_date:string;status:string;updated:number}
type UsageFailure={code:string;count:number}
type UsageService={failures?:UsageFailure[];provider:string;service:string;attempts:number;ok:number;usage_samples:number;input_tokens:number;output_tokens:number}
type TripUsage={tracked:boolean;status:string;services:UsageService[];agent_events?:AgentEvent[]}
const argTitles:Record<string,string>={city:'城市',place:'地点',origin:'起点',destination:'终点',kind:'类别',topic:'主题',area:'片区',check_in:'入住日期',check_out:'离店日期',tier:'住宿偏好'}
const argOptions:Record<string,string>={parking:'停车场',food:'餐饮',opening:'开放时间',reservation:'预约',opening_reservation:'开放时间与预约',visit:'游览'}
function renderToolArg(key:string,value:string){return key==='kind'||key==='topic' ? argOptions[value] || value : value}
const phaseTitles:Record<string,string>={prepare:'收集资料',draft:'生成草稿',verify:'核验',repair:'局部重排',finish:'完成',tool:'工具',service:'服务',cache:'缓存',limit:'限速与预算',edit:'局部编辑'}
const actionTitles:Record<string,string>={workflow_node:'节点状态',research:'攻略／天气／住宿',model:'规划模型',draft_format:'草稿格式检查',format_recovery:'草稿格式补救',routes:'路线与地点',patch:'调整方案',result:'最终结果',resolve_location:'景点定位',compare_routes:'路段试算',find_hotels:'住宿候选',search_nearby:'查周边',lookup_guides:'定向搜索',edit_preview:'修改预览',edit_commit:'保存修改',amap:'地图服务',tavily:'搜索服务',hotel_search:'酒店查询',meituan_hotel:'住宿选择'}
const outcomeTitles:Record<string,string>={ok:'成功',partial:'部分可用',complete:'核验完成',budget:'达到上限',hit:'命中，未发外部请求',queued:'已排队',retry:'限流后重试',coalesced:'已合并相同请求',queue_timeout:'排队超时',queue_skipped:'预计排队超过上限，未调用美团',fallback_queue_timeout:'美团排队未能完成，转高德兜底',cancelled:'已取消',started:'已开始',failed:'失败',invalid:'请求无效',unavailable:'无可用结果',accepted:'已采纳',rejected:'未采纳',no_change:'无变化',draft_invalid_json:'模型未返回完整结构',draft_day_count:'行程天数不匹配',draft_day_shape:'单日数据格式不正确',draft_missing_stops:'单日缺少有效景点',draft_tools_at_end:'模型在结束阶段仍请求工具',schedule_conflict:'发现时间冲突',walking_limit:'步行较多',unresolved_place:'地点未定位',missing_route:'无可用交通路线',selected:'已采用美团候选',fallback_no_match:'无匹配分店，改用高德',fallback_timeout:'美团超时，改用高德',fallback_unavailable:'美团暂不可用，改用高德'}
type Audit={username:string;action:string;target:string;recorded:number}
const tabs=[{id:'invites',title:'邀请码'},{id:'users',title:'用户'},{id:'trips',title:'行程'},{id:'statistics',title:'调用统计'},{id:'settings',title:'系统配置'},{id:'audit',title:'操作记录'}] as const
const tab=ref<(typeof tabs)[number]['id']>('invites')
const invites=ref<Invite[]>([]),users=ref<User[]>([]),trips=ref<Trip[]>([]),audit=ref<Audit[]>([])
const invite=ref({label:'',hours:48,max_uses:1}), code=ref('')
const createdInvite=ref(''), inviteCodeInput=ref<HTMLInputElement>()
const inviteCopied=ref<{key:string;text:string}|null>(null)
const shortInviteId=(id:string)=>id.slice(0,8).toUpperCase()
function clearInviteCode(){code.value='';inviteCopied.value=null;createdInvite.value=''}
async function copyInviteCode(value:string,key:string,event:MouseEvent){
  const field=(event.currentTarget as HTMLButtonElement).closest('.invite-copy')?.querySelector('input')
  try{
    if(!navigator.clipboard)throw new Error()
    await navigator.clipboard.writeText(value)
    inviteCopied.value={key,text:'已复制，可发给你的亲友。'}
  }catch{
    field?.focus()
    field?.select()
    inviteCopied.value={key,text:'已选中，请长按或按复制快捷键。'}
  }
}
const filters=ref({user:'',date:'',status:''}),page=ref(1),more=ref(false)
const selected=ref<Trip|null>(null), plan=ref<TripPlan|null>(null)
const usage=ref<TripUsage|null>(null), usageTrip=ref<Trip|null>(null)
const serviceTitles:Record<string,string>={weather:'天气',poi_search:'地点搜索',poi_detail:'地点详情',nearby:'周边搜索',geocode:'地理编码',district:'行政区划',transit:'公交 / 地铁',driving:'驾车路线',walking:'步行路线',cycling:'骑行路线',other:'其他',basic_search:'基础搜索',hotel_search:'酒店查询'}
const providerTitles:Record<string,string>={model:'模型服务',amap:'高德',meituan:'美团',tavily:'Tavily',qweather:'和风天气'}
function eventProvider(event:AgentEvent){
  return event.provider==='opentrip'?'OpenTrip':providerTitles[event.provider || ''] || '—'
}
function eventDescription(event:AgentEvent){
  const service=event.tool_args?.service
  return event.action==='amap' && service ? '地图服务 · '+(serviceTitles[service] || service) : actionTitles[event.action] || event.action
}
function eventOutcome(event:AgentEvent){
  return outcomeTitles[event.outcome] || event.outcome
}
const reasonNames:Record<string,string>={
  meituan_cli_failed:'美团 CLI 执行失败（可能是服务或授权异常）',
  meituan_cli_unavailable:'本地美团 CLI 或凭据不可用',response_too_large:'响应超过可读取大小', 
  timeout:'服务请求超时',network_error:'连接服务失败',cancelled:'请求已取消',
  invalid_response:'响应格式无效',unexpected_response:'服务未返回可识别的结果',
  stream_timeout:'响应读取超时',stream_network_error:'响应传输中断',
  http_400:'请求参数无效',http_401:'鉴权失败',http_402:'余额或额度不足',http_403:'访问被拒绝',
  http_404:'接口或模型未找到',http_408:'服务请求超时',http_422:'服务无法处理请求参数',
  http_429:'限流或额度不足',http_432:'搜索额度不足',http_433:'搜索额度受限',
  amap_10001:'Key 无效',amap_10003:'日调用量超限',amap_10004:'单位时间调用超限',
  amap_10005:'IP 未授权',amap_10006:'域名未授权',amap_10007:'签名校验失败',
  amap_10009:'Key 平台类型不匹配',amap_10010:'IP 调用量超限',
  amap_10045:'账号海外服务日额度超限（也可核对城市参数）'
}
function failureLabel(code:string){
  if(code.startsWith('http_'))return (reasonNames[code] || (+code.slice(5)>=500?'服务端错误':'HTTP 请求失败'))+' · HTTP '+code.slice(5)
  if(code.startsWith('amap_'))return (reasonNames[code] || '高德业务错误')+' · '+code.slice(5)
  return reasonNames[code] || '未知错误'
}
const unlogged=(item:UsageService)=>Math.max(0,item.attempts-item.ok-(item.failures??[]).filter(f=>!f.code.startsWith('stream_')).reduce((n,f)=>n+f.count,0))
const totalCalls=(provider:string)=>usage.value?.services.reduce((total,item)=>total+(item.provider===provider?item.attempts:0),0)??0
const busy=ref(false),error=ref(''),message=ref('')
const settings=ref<Record<string,string>>({}), draft=ref<Record<string,string>>({})
const fields=[
  {key:'openai_base_url',label:'模型服务 HTTPS 地址'},
  {key:'openai_model',label:'模型名称'},
  {key:'openai_api_key',label:'模型 API Key',secret:true},
  {key:'vite_amap_web_key',label:'高德 Web 服务 Key',secret:true},
  {key:'vite_amap_web_js_key',label:'高德浏览器 JS Key'},
  {key:'tavily_api_key',label:'Tavily API Key',secret:true}
]
const stamp=(n:number)=>new Date(n*1000).toLocaleString('zh-CN',{hour12:false})
const state=(s:string)=>({processing:'生成中',completed:'已完成',failed:'未完成'} as Record<string,string>)[s]||s
const inviteState=(v:Invite)=>v.revoked?'已撤销':v.expires*1000<=Date.now()?'已过期':v.uses>=v.max_uses?'已用完':'可使用'
const actions:Record<string,string>={'invite.create':'创建邀请码','invite.revoke':'撤销邀请码','user.disable':'停用账号','user.enable':'恢复账号','user.quota':'调整生成额度','trip.view':'查看行程正文','settings.update':'修改系统配置'}
async function load(){
  if(tab.value==='invites') invites.value=await clubApi<Invite[]>('/admin/invites')
  else if(tab.value==='users') users.value=await clubApi<User[]>('/admin/users')
  else if(tab.value==='audit') audit.value=await clubApi<Audit[]>('/admin/audit')
  else if(tab.value==='trips'){
    const response=await clubApi<{items:Trip[];more:boolean}>('/admin/trips?'+new URLSearchParams({...filters.value,page:String(page.value)}))
    trips.value=response.items;more.value=response.more
    // 过滤或翻页后，避免把旧结果显示在另一条行程下。
    if (!response.items.some(r=>r.id===usageTrip.value?.id)) { usage.value=null;usageTrip.value=null }
    if (!response.items.some(r=>r.id===selected.value?.id)) { plan.value=null;selected.value=null }
  }else if(tab.value==='settings'){
    const response=await clubApi<{data:Record<string,string>}>('/settings')
    settings.value=response.data;draft.value={}
  }
}
async function run(action:()=>Promise<void>){
  if(busy.value)return
  busy.value=true;error.value='';message.value=''
  try{await action()}catch(e){error.value=e instanceof Error?e.message:'操作没有完成。'}finally{busy.value=false}
}
watch(tab,()=>{selected.value=null;plan.value=null;usage.value=null;usageTrip.value=null;clearInviteCode();page.value=1;void run(load)},{immediate:true})
function make(){return run(async()=>{
  const result=await clubApi<{id:string;code:string;record?:Invite}>('/admin/invites','POST',invite.value)
  code.value=result.code;createdInvite.value=result.id;inviteCopied.value=null
  if(result.record) invites.value=[result.record,...invites.value.filter(i=>i.id!==result.id)].slice(0,100)
  else await load()
  invite.value.label=''
  await nextTick()
  inviteCodeInput.value?.focus()
})}
function revoke(i:Invite){return run(async()=>{
  await clubApi('/admin/invites/'+i.id,'DELETE')
  if(createdInvite.value===i.id)clearInviteCode()
  invites.value=invites.value.map(record=>record.id===i.id?{...record,revoked:1}:record)
  await load()
})}
function patch(u:User,payload:{active?:boolean;quota?:number}){return run(async()=>{await clubApi('/admin/users/'+u.id,'PATCH',payload);await load();message.value='已保存。'})}
function closeUsage(row:Trip){
  usage.value=null;usageTrip.value=null
  document.getElementById('trip-usage-toggle-'+row.id)?.focus({preventScroll:true})
}
function closeTrip(row:Trip){
  plan.value=null;selected.value=null
  document.getElementById('trip-body-toggle-'+row.id)?.focus({preventScroll:true})
}
function toggleUsage(row:Trip){return usageTrip.value?.id===row.id ? closeUsage(row) : openUsage(row)}
function toggleTrip(row:Trip){return selected.value?.id===row.id ? closeTrip(row) : openTrip(row)}
function openUsage(row:Trip){return run(async()=>{
  const data=await clubApi<TripUsage>('/admin/trips/'+row.id+'/usage')
  usage.value=data;usageTrip.value=row
  await nextTick()
  document.getElementById('trip-usage-'+row.id)?.focus({preventScroll:true})
})}
function openTrip(row:Trip){return run(async()=>{
  const data=await clubApi<{plan:TripPlan}>('/admin/trips/'+row.id)
  selected.value=row;plan.value=data.plan
  await nextTick()
  document.getElementById('trip-body-'+row.id)?.focus({preventScroll:true})
})}
function save(){return run(async()=>{
  const updates=Object.fromEntries(fields.filter(f=>draft.value[f.key]?.trim()).map(f=>[f.key,draft.value[f.key]!.trim()]))
  if(!Object.keys(updates).length){message.value='没有要更新的设置。';return}
  await clubApi('/settings','PUT',updates);await load();message.value='已保存，新请求将使用更新后的配置。'
})}
function changePage(offset:number){return run(async()=>{page.value=Math.max(1,page.value+offset);usage.value=null;usageTrip.value=null;await load()})}
</script>

<template>
  <div class="ot ot-results"><OpenTripHeader />
    <main class="club-main club-admin">
      <header class="club-adminhead"><p class="club-kicker">OPENTRIP · 亲友版</p><h1>管理后台</h1></header>
      <nav class="club-tabs" aria-label="管理功能">
        <button v-for="item in tabs" :key="item.id" type="button" :aria-pressed="tab===item.id" :disabled="busy" @click="tab=item.id">{{ item.title }}</button>
      </nav>
      <section class="club-sheet" :aria-busy="busy">
        <p v-if="error" role="alert" class="club-error">{{ error }}</p><p v-if="message" role="status">{{ message }}</p>
        <template v-if="tab==='invites'">
          <h2>邀请码</h2>
          <form class="club-form invite-form" @submit.prevent="make">
            <label>备注<input v-model="invite.label" maxlength="80" placeholder="例如：家庭试用"></label>
            <label>有效小时数<input v-model.number="invite.hours" type="number" min="1" max="720" required></label>
            <label>可用次数<input v-model.number="invite.max_uses" type="number" min="1" max="20" required></label>
            <button class="club-primary" type="submit" :disabled="busy">创建邀请码</button>
          </form>
          <div v-if="code" class="club-callout">
            <b id="new-invite-title">邀请码已创建</b>
            <p class="club-note invite-explain">可从这里复制，也可稍后在下方记录中查看。</p>
            <div class="invite-copy">
              <input ref="inviteCodeInput" :value="code" aria-label="刚创建的邀请码明文" readonly @focus="($event.target as HTMLInputElement).select()">
              <button class="club-primary" type="button" @click="copyInviteCode(code,'new',$event)">复制邀请码</button>
            </div>
            <small v-if="inviteCopied?.key==='new'" role="status">{{ inviteCopied.text }}</small>
          </div>
          <section class="invite-records" aria-labelledby="invite-records-heading">
            <header>
              <div><h3 id="invite-records-heading">邀请码记录</h3><p class="club-note">最近 100 条，包含用完、过期和已撤销的记录。新邀请码仅管理员可查看和复制。</p></div>
              <button type="button" class="club-link" :disabled="busy" @click="run(load)">刷新列表</button>
            </header>
            <ul class="club-list"><li v-for="i in invites" :key="i.id" :class="{'invite-new':i.id===createdInvite}">
              <div class="invite-row-data">
                <div class="invite-row-title"><b>{{ i.label || '未命名邀请码' }}</b><span class="invite-state" :class="{'invite-active':inviteState(i)==='可使用'}">{{ inviteState(i) }}</span></div>
                <small>编号 {{ shortInviteId(i.id) }} · 已用 {{ i.uses }}/{{ i.max_uses }} 次</small>
                <small class="invite-times">创建于 {{ stamp(i.created) }}<span> · </span><span>{{ stamp(i.expires) }} 到期</span></small>
                <small v-if="i.used_by.length">已领取：{{ i.used_by.map(u=>u.username).join('、') }}</small>
                <div v-if="i.code" class="invite-copy invite-inline-code">
                  <input :value="i.code" :aria-label="'邀请码 '+shortInviteId(i.id)" readonly @focus="($event.target as HTMLInputElement).select()">
                  <button class="club-link" type="button" @click="copyInviteCode(i.code,i.id,$event)">复制</button>
                </div>
                <small v-else class="club-note">旧记录仅保留过校验值，无法显示原码；需要分享时请创建新码。</small>
                <small v-if="inviteCopied?.key===i.id" role="status">{{ inviteCopied.text }}</small>
              </div>
              <button v-if="!i.revoked&&inviteState(i)==='可使用'" type="button" class="club-link" :disabled="busy" @click="revoke(i)">撤销</button>
            </li></ul>
            <p v-if="!busy&&!invites.length&&!error" class="club-note">还没有邀请码记录。</p>
          </section>
        </template>
        <template v-else-if="tab==='users'">
          <h2>账号与额度</h2>
          <ul class="club-list"><li v-for="u in users" :key="u.id">
            <div><b>{{ u.username }}</b><small>{{ u.role==='admin'?'管理员':'普通用户' }} · {{ u.active?'启用':'已停用' }} · 今天已用 {{ u.used }} 次</small></div>
            <form class="club-inline quota-form" @submit.prevent="patch(u,{quota:u.quota})">
              <label :aria-label="u.username+'每日生成额度'">每日次数<input v-model.number="u.quota" type="number" min="0" max="100" required></label>
              <button class="club-link" type="submit" :disabled="busy">保存额度</button>
              <button v-if="u.role!=='admin'" class="club-link" type="button" :disabled="busy" @click="patch(u,{active:!u.active})">{{ u.active?'停用':'恢复' }}</button>
            </form>
          </li></ul>
        </template>
        <template v-else-if="tab==='trips'">
          <h2>行程</h2>
          <form class="club-form" @submit.prevent="page=1;run(load)">
            <label>用户名<input v-model="filters.user" maxlength="32" placeholder="全部用户"></label>
            <label>出行日期<input v-model="filters.date" type="date"></label>
            <label>状态<select v-model="filters.status"><option value="">全部状态</option><option value="completed">已完成</option><option value="processing">生成中</option><option value="failed">未完成</option></select></label>
            <button type="submit" class="club-primary" :disabled="busy">筛选</button>
          </form>
          <ul class="club-list club-trip-list"><li v-for="r in trips" :key="r.id">
            <div><b>{{ r.city }}</b><small>{{ r.username }} · {{ r.start_date }} 至 {{ r.end_date }} · {{ state(r.status) }}</small></div>
            <div class="club-inline club-trip-actions">
              <button type="button" class="club-link" :id="'trip-usage-toggle-'+r.id" :aria-expanded="usageTrip?.id===r.id" :disabled="busy" @click="toggleUsage(r)">调用明细</button>
              <button v-if="r.status==='completed'" type="button" class="club-link" :id="'trip-body-toggle-'+r.id" :aria-expanded="selected?.id===r.id" :disabled="busy" @click="toggleTrip(r)">只读查看正文</button>
            </div>
            <article v-if="usage && usageTrip && usageTrip.id===r.id" :id="'trip-usage-'+r.id" class="club-trip club-meter" tabindex="-1" aria-label="规划调用明细">
              <div class="club-inline"><h3>{{ usageTrip.city }} · 调用明细</h3><button type="button" class="club-link" @click="closeUsage(r)">关闭明细</button></div>
              <p class="club-note">{{ usageTrip.username }} · {{ state(usage.status) }}</p>
              <ClubWorkflowReplay v-if="desktopReplay" :events="usage.agent_events ?? []" :status="usage.status"
                :describe="eventDescription" :outcome-label="eventOutcome" :provider-label="eventProvider" />
              <p v-if="!usage.tracked">这次是历史规划，未记录调用量。</p>
              <template v-else>
                <div class="club-meter-summary">
                  <span v-for="(title,provider) in providerTitles" :key="provider">{{ title }} <b>{{ totalCalls(provider) }}</b> 次</span>
                </div>
                <p v-if="!usage.services.length" class="club-note">暂未发出外部请求。</p>
                <div v-else class="club-meter-scroll">
                  <table class="club-meter-table">
                    <thead><tr><th scope="col">厂商</th><th scope="col">服务</th><th scope="col">发起</th><th scope="col">成功响应</th><th scope="col">已报告 Token（输入 / 输出）</th><th scope="col">失败原因</th></tr></thead>
                    <tbody><tr v-for="item in usage.services" :key="item.provider+'-'+item.service">
                      <td>{{ providerTitles[item.provider] || item.provider }}</td>
                      <th scope="row">{{ item.provider==='model' ? item.service : (serviceTitles[item.service] || item.service) }}</th>
                      <td>{{ item.attempts }}</td><td>{{ item.ok }}</td>
                      <td v-if="item.provider==='model'">{{ item.usage_samples ? item.input_tokens.toLocaleString()+' / '+item.output_tokens.toLocaleString()+'（'+item.usage_samples+' 次）' : '供应商未返回' }}</td><td v-else>—</td>
                      <td class="club-meter-failures">
                        <ul v-if="item.failures?.length">
                          <li v-for="failure in item.failures" :key="failure.code">{{ failureLabel(failure.code) }} × {{ failure.count }}</li>
                        </ul>
                        <small v-if="unlogged(item)">{{ unlogged(item) }} 次尚无原因记录</small>
                        <span v-else-if="!item.failures?.length">—</span>
                      </td>
                    </tr></tbody>
                  </table>
                </div>
                <section v-if="usage.agent_events?.some(event=>event.action!=='workflow_node')" class="club-agent-trace" aria-label="Agent 执行记录">
                  <h4>Agent 执行记录</h4>
                  <p class="club-note">工具 {{ usage.agent_events.filter(e=>e.phase==='tool').length }} 次 · 缓存命中 {{ usage.agent_events.filter(e=>e.outcome==='hit').length }} 次 · 高德合并 {{ usage.agent_events.filter(e=>e.action==='amap'&&e.outcome==='coalesced').length }} 次 · 高德限流重试 {{ usage.agent_events.filter(e=>e.action==='amap'&&e.outcome==='retry').length }} 次</p>
                  <ol><li v-for="(event,i) in usage.agent_events?.filter(event=>event.action!=='workflow_node')" :key="i">
                    <b>{{ phaseTitles[event.phase] || event.phase }} · {{ actionTitles[event.action] || event.action }}</b>
                    <span class="club-provider-tag">{{ eventProvider(event) }}</span>
                    <span v-if="event.day">第 {{ event.day }} 天</span><span v-if="event.round">第 {{ event.round }} 轮</span>
                    <span>{{ eventOutcome(event) }}</span>
                    <small v-if="event.elapsed_ms">{{ event.elapsed_ms<1000 ? event.elapsed_ms+' ms' : (event.elapsed_ms/1000).toFixed(1)+' 秒' }}</small>
                    <dl v-if="event.tool_args && Object.keys(event.tool_args).length" class="club-tool-args">
                      <div v-for="(value,key) in event.tool_args" :key="key"><dt>{{ argTitles[key] || key }}</dt><dd>{{ renderToolArg(key,value) }}</dd></div>
                    </dl>
                  </li></ol>
                </section>
                <p class="club-note">含失败、重试、兜底和手动补查。成功响应后仍可能在读取时中断。历史请求的失败原因不补记；调用量不等于账单。</p>
                <button v-if="usage.status==='processing'" type="button" class="club-link" :disabled="busy" @click="openUsage(usageTrip)">刷新明细</button>
              </template>
            </article>
            <article v-if="plan && selected && selected.id===r.id" :id="'trip-body-'+r.id" class="club-trip" tabindex="-1" aria-label="行程正文，只读">
              <div class="club-inline"><h3>{{ plan.city }} · {{ selected.username }}</h3><button type="button" class="club-link" @click="closeTrip(r)">关闭正文</button></div>
              <p>{{ plan.start_date }} 至 {{ plan.end_date }}</p><p v-if="plan.overall_suggestions">{{ plan.overall_suggestions }}</p>
              <section v-for="(d,i) in plan.days" :key="i" class="club-day">
                <h4>第 {{ i+1 }} 天 · {{ d.date }} · {{ d.city || plan.city }}</h4>
                <p v-if="d.description">{{ d.description }}</p><p v-if="d.hotel">住宿：{{ d.hotel.name }} {{ d.hotel.address }}</p>
                <p v-if="d.start_anchor || d.end_anchor">{{ d.start_anchor?.name }} → {{ d.end_anchor?.name }}</p>
                <ol><li v-for="(a,j) in d.attractions" :key="j"><b>{{ a.start_time }} {{ a.name }}</b> <span>{{ a.address }}</span><p v-if="a.description">{{ a.description }}</p></li></ol>
                <p v-if="d.meals?.length">餐饮：{{ d.meals.map(m=>m.name).join('、') }}</p>
                <ul v-if="d.route_legs?.length"><li v-for="(r,j) in d.route_legs" :key="j">{{ r.origin }} → {{ r.destination }} · {{ r.status==='verified'?Math.round((r.duration_s||0)/60)+' 分钟':'待核验' }}</li></ul>
              </section>
              <p v-if="plan.budget">预算估算：¥{{ plan.budget.total }}</p>
              <details><summary>查看完整规划数据</summary><pre>{{ JSON.stringify(plan,null,2) }}</pre></details>
            </article>
          </li></ul>
          <p v-if="!busy&&!trips.length" class="club-note">没有符合条件的行程。</p>
          <div v-if="more||page>1" class="club-inline"><button class="club-link" :disabled="busy||page===1" @click="changePage(-1)">上一页</button><span>第 {{ page }} 页</span><button class="club-link" :disabled="busy||!more" @click="changePage(1)">下一页</button></div>
        </template>
        <ClubUsageStats v-else-if="tab==='statistics'" :providers="providerTitles" :services="serviceTitles" :tools="actionTitles" />
        <template v-else-if="tab==='settings'">
          <h2>系统配置</h2><p class="club-note">留空保留原值。服务端密钥不回显；高德浏览器 JS Key 用于加载底图。</p>
          <p v-if="!busy && !error && !settings.tavily_api_key" class="club-callout" role="status">未配置 Tavily，亲友暂不能生成行程。填好下方的 Tavily API Key 后保存即可。</p>
          <form class="club-settings" @submit.prevent="save">
            <label v-for="field in fields" :key="field.key">{{ field.label }}<input v-model="draft[field.key]" :type="field.secret?'password':'text'" :placeholder="settings[field.key] || '未配置'" :autocomplete="field.secret?'new-password':'off'" maxlength="1024"></label>
            <button class="club-primary" type="submit" :disabled="busy">保存配置</button>
          </form>
        </template>
        <template v-else>
          <h2>操作记录</h2>
          <ul class="club-list"><li v-for="(a,i) in audit" :key="i"><div><b>{{ actions[a.action] || a.action }}</b><small>{{ a.username }} · {{ stamp(a.recorded) }}<template v-if="a.target"> · {{ a.target }}</template></small></div></li></ul>
          <p v-if="!busy&&!audit.length" class="club-note">还没有管理操作。</p>
        </template>
      </section>
    </main>
  </div>
</template>

<style scoped>
.club-provider-tag{white-space:nowrap;background:#edf5fa;border:1px solid #d7e6f2;border-radius:5px;padding:0 5px;color:#315775}

.club-tool-args{display:flex;flex-wrap:wrap;gap:5px 10px;flex:0 0 100%;margin:2px 0 0;padding:5px 8px;background:#eaf3fb;border-radius:6px}
.club-tool-args>div{display:flex;align-items:baseline;gap:4px;min-width:0}
.club-tool-args dt{font-size:.72rem;color:#4c6980}
.club-tool-args dd{margin:0;font-size:.81rem;overflow-wrap:anywhere}

.club-agent-trace{margin:18px 0;padding:12px;border:1px solid #dbe8f0;border-radius:10px;background:#f4f9fe}.club-agent-trace ol{margin:10px 0 0;padding:0;list-style:none}.club-agent-trace li{display:flex;flex-wrap:wrap;gap:4px 12px;padding:7px 0;border-bottom:1px solid #e0ebf3;font-size:.88rem}.club-agent-trace li:last-child{border-bottom:0}
.club-trip-list>li{display:grid;grid-template-columns:minmax(0,1fr) auto;min-width:0}
.club-trip-list>li>article{grid-column:1/-1;min-width:0;margin:0;overflow-wrap:anywhere}
.club-trip-list>li article :is(ol,ul)>li{justify-content:flex-start;align-items:baseline;flex-wrap:wrap}
.club-trip-actions{flex-wrap:wrap;justify-content:flex-end;gap:6px 14px}
.club-meter-summary{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.club-meter-summary span{display:inline-flex;align-items:baseline;gap:6px;padding:6px 12px;background:#e9f3fb;border:1px solid #d2e5f3;border-radius:8px}
.club-meter-summary b{font-variant-numeric:tabular-nums}
.club-meter-scroll{overflow:auto;margin:12px 0}
.club-meter-table{width:100%;min-width:570px;border-collapse:collapse;text-align:left;font-size:.9rem}
.club-meter-table th,.club-meter-table td{padding:10px 9px;border-bottom:1px solid #dbe8f0;vertical-align:top}
.club-meter-table thead th{background:#eff5fa}
.club-meter-table tbody th{font-weight:550;overflow-wrap:anywhere}
.club-meter-table td{font-variant-numeric:tabular-nums}
.club-meter-failures{min-width:135px}
.club-meter-failures ul{margin:0;padding:0;list-style:none}
.club-meter-failures li+li{margin-top:4px}

.invite-records{margin-top:21px}
.invite-records header{display:flex;align-items:center;justify-content:space-between;gap:10px}
.invite-records h3{margin:0 0 2px}
.invite-records p,.invite-explain{margin:4px 0}
.invite-records .club-list>li{padding:11px 10px}
.invite-records .invite-new{background:#edfaf5;border-radius:8px}
.invite-copy,.invite-row-title{display:flex;align-items:center;gap:8px}
.invite-copy input{margin:0;min-width:0}
.invite-copy button{white-space:nowrap}
.invite-inline-code{max-width:440px;margin-top:5px}
.invite-inline-code input{font-family:ui-monospace,monospace;font-size:13px;letter-spacing:.45px}
.invite-row-data{min-width:0}
.invite-row-title{flex-wrap:wrap}
.invite-state{border-radius:12px;padding:2px 7px;background:#eaf0f4;color:#476173;font-size:11px;white-space:nowrap}
.invite-active{background:#def4ea;color:#1d5b48}
@media(max-width:440px){.invite-records header{align-items:flex-start}.invite-copy button{padding-inline:8px}}
@media (max-width: 690px) {
  .club-admin {margin: 16px auto 48px; padding-inline: 14px; font-variant-numeric: tabular-nums}
  .club-adminhead {display: flex; align-items: center; justify-content: space-between; padding-inline: 4px}
  .club-adminhead h1 {margin: 0; font-size: 25px; line-height: 1.4}
  .club-adminhead .club-kicker {order: 1; margin: 0; font-size: 11px; letter-spacing: .06em}
  .club-tabs {
    display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 2px;
    padding: 4px; background: #e9eff3; border-radius: 14px; margin: 14px 0;
  }
  .club-admin button {min-height: 44px; padding-inline: 10px; border-radius: 10px; font-size: 14px}
  .club-tabs button {border: 0; background: transparent; color: #466178; font-weight: 500; padding-inline: 2px}
  .club-tabs button[aria-pressed=true] {
    background: white; color: var(--ocean); font-weight: 700; box-shadow: 0 2px 5px #20456514;
  }
  .club-admin button:active:not(:disabled) {opacity: .76}
  .club-sheet {padding: clamp(14px,4vw,20px); border: 0; background: white; box-shadow: 0 3px 14px #183e5c0d}
  .club-sheet h2 {font-size: 19px; margin-bottom: 16px}
  .club-sheet h3 {font-size: 17px}
  .club-sheet :is(b,small,.club-note) {overflow-wrap: anywhere}
  .club-sheet :is(small,.club-note) {font-size: 13px; line-height: 1.6}
  .club-sheet :is(input,select) {
    height: 44px; border-color: #c7d8e4; background: #f8fbfd;
    border-radius: 10px; font-weight: 400; padding-inline: 9px;
  }
  .club-sheet input::placeholder {color: #536e84}
  .club-sheet .club-primary {background: var(--ocean); border: 0; font-size: 15px}
  .club-form {grid-template-columns: repeat(2,minmax(0,1fr)); gap: 14px 10px}
  .invite-form > :is(label:first-child,button) {grid-column: 1/-1}
  .invite-records {margin-top: 22px; border-top: 1px solid var(--rule); padding-top: 12px}
  .invite-records header {display: grid; grid-template-columns: 1fr auto; align-items: center; gap: 0}
  .invite-records header > div {display: contents}
  .invite-records header .club-note {grid-area: 2/1/3/-1; margin: 0}
  .invite-records header button {padding-inline: 6px; white-space: nowrap}
  .club-list {margin: 4px 0 0}
  .club-sheet .club-list > li {display: grid; grid-template-columns: minmax(0,1fr); gap: 10px; padding: 16px 0}
  .club-list > li:last-child {border-bottom: 0; padding-bottom: 0}
  .club-list b {font-size: 16px; line-height: 1.6}
  .club-list small {margin-top: 3px}
  .invite-row-title {justify-content: space-between}
  .invite-times span:first-child {display: none}
  .invite-times span:last-child {display: block}
  .invite-state {font-size: 12px; padding-inline: 9px}
  .invite-copy {margin-top: 10px}
  .invite-copy .club-link,.quota-form button[type=submit],.club-trip-actions button {
    background: #eaf4fb; color: #135e91; font-weight: 600;
  }
  .invite-records li > button {justify-self: end; color: #994339}
  .quota-form {display: grid; grid-template-columns: minmax(0,1fr) auto 54px; gap: 6px}
  .quota-form label {grid-template-columns: auto minmax(0,72px); max-width: none; align-items: center; justify-content: start; font-size: 13px}
  .quota-form input {text-align: center; padding-inline: 2px}
  .quota-form button {padding-inline: 6px}
  .club-trip-actions {justify-content: start; gap: 8px}
  .club-trip-actions button {flex: 1; padding-inline: 4px}
  .club-meter-table thead th {white-space: nowrap}
  .club-settings {gap: 16px; margin-bottom: 0}
}
@media (max-width: 370px) {
  .club-form:not(.invite-form) {grid-template-columns: minmax(0,1fr)}
  .quota-form label {grid-template-columns: 1fr; gap: 3px}
  .quota-form {align-items: end}
}
</style>
