<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AgentEvent } from '@/services/club'

type Key = 'prepare'|'draft'|'verify'|'repair'|'finish'
type Node = { key:Key; title:string; about:string }
const props=defineProps<{
  events:AgentEvent[]; status:string; describe:(event:AgentEvent)=>string
  outcomeLabel:(event:AgentEvent)=>string; providerLabel:(event:AgentEvent)=>string
}>()
const nodes:Node[]=[
  {key:'prepare',title:'收集资料',about:'整理目的地、天气、攻略与住宿线索。'},
  {key:'draft',title:'生成草稿',about:'根据需求和已查到的资料，生成分天行程。'},
  {key:'verify',title:'核验路线',about:'定位景点、选择住宿并试算通勤，检查时间冲突。'},
  {key:'repair',title:'局部重排',about:'有冲突且仍可调整时，只重排受影响的行程，最多两轮。'},
  {key:'finish',title:'整理结果',about:'整理核验结果，补充路书内容。'},
]
const labels:Record<string,string>={done:'已完成',partial:'部分可用',failed:'失败',cancelled:'已取消',open:'运行中',seen:'有执行记录',skipped:'未执行',unknown:'未记录'}
const selected=ref<Key>('verify')
const showAll=ref(false)
const previewCount=5

// 按节点边界归属内部调用；旧记录只归属有明确阶段的事件。
const replay=computed(()=>{
  const index=new Map(nodes.map(node=>[node.key,{ steps:[] as AgentEvent[], ends:[] as AgentEvent[], starts:0 }]))
  let current:Key|undefined
  for(const event of props.events){
    const key=event.phase as Key
    const explicit=index.get(key)
    if(event.action==='workflow_node' && explicit){
      if(event.outcome==='started'){
        current=key
        explicit.starts++
      }else{
        explicit.ends.push(event)
        if(current===key)current=undefined
      }
    }else if(event.phase!=='edit'){
      (explicit??(current?index.get(current):undefined))?.steps.push(event)
    }
  }
  return index
})
const usedRepair=computed(()=>{
  const {starts,ends,steps}=replay.value.get('repair')!
  return Boolean(starts || ends.length || steps.length)
})
const bypass=computed(()=>{
  const ends=replay.value.get('verify')!.ends
  return !usedRepair.value && ends[ends.length-1]?.outcome==='ok' && replay.value.get('finish')!.starts>0
})
function statusFor(key:Key){
  const {ends,starts,steps}=replay.value.get(key)!
  if(key==='repair' && bypass.value)return 'skipped'
  if(starts>ends.length)return props.status==='processing'?'open':'seen'
  const terminal=ends[ends.length-1]?.outcome
  if(terminal==='failed'||terminal==='cancelled')return terminal
  if(terminal==='ok'){
    if(key==='verify' && steps.some(event=>event.action==='routes' && event.outcome==='partial'))return 'partial'
    return 'done'
  }
  return steps.length?'seen':'unknown'
}
const detail=computed(()=>replay.value.get(selected.value)!)
const visibleSteps=computed(()=>showAll.value?detail.value.steps:detail.value.steps.slice(0,previewCount))
watch(selected,()=>{showAll.value=false})
const detailNode=computed(()=>nodes.find(node=>node.key===selected.value)!)
const hasEvidence=computed(()=>nodes.some(node=>!['unknown','skipped'].includes(statusFor(node.key))))
watch(()=>props.events,()=>{
  if(statusFor(selected.value)==='unknown'){
    selected.value=nodes.find(node=>statusFor(node.key)!=='unknown')?.key??'verify'
  }
},{immediate:true})
function duration(ms:number){
  return ms===240000?'≥ 240 秒':ms>=1000?(ms/1000).toFixed(1)+' 秒':ms+' ms'
}
</script>

<template>
  <section class="replay" aria-label="Agent 流程回放">
    <header class="replay-top">
      <div><h4>Agent 流程回放</h4><p>选择节点，查看这次规划的执行记录。</p></div>
      <span>运行快照</span>
    </header>
    <div class="replay-grid">
      <nav class="replay-flow" aria-label="规划流程">
        <p class="replay-kicker">执行路径</p>
        <div v-for="(node,i) in nodes" :key="node.key" class="replay-step"
             :class="{'replay-branch':node.key==='repair','replay-branch-used':node.key==='repair'&&usedRepair}"
             :data-state="statusFor(node.key)">
          <template v-if="node.key==='repair'">
            <span class="flow-line" :class="{'flow-line-active':bypass}" aria-hidden="true"></span>
            <p class="branch-label">{{ bypass?'本次直接整理结果':'有冲突时重排' }}</p>
          </template>
          <button :class="{'is-optional':node.key==='repair'}" class="replay-node" type="button"
                  :aria-pressed="selected===node.key" @click="selected=node.key">
            <span class="flow-index" aria-hidden="true">{{ ['01','02','03','↳','04'][i] }}</span>
            <b>{{ node.title }}</b>
            <span class="replay-status" :data-state="statusFor(node.key)">{{ labels[statusFor(node.key)] }}</span>
          </button>
        </div>
        <p v-if="!hasEvidence" class="replay-muted">这次没有节点记录，只展示流程设计。</p>
      </nav>
      <section class="replay-inspector" aria-label="所选节点明细">
        <p class="replay-kicker">节点详情</p>
        <div class="inspector-head">
          <h5>{{ detailNode.title }}</h5>
          <span class="replay-status" :data-state="statusFor(selected)">{{ labels[statusFor(selected)] }}</span>
        </div>
        <p class="inspector-description">{{ detailNode.about }}</p>
        <div v-if="detail.ends.length" class="replay-runs" aria-label="节点耗时" role="list">
          <div v-for="(event,i) in detail.ends" :key="i" role="listitem">
            <span>{{ detail.ends.length>1?'第 '+(i+1)+' 次':'节点耗时' }}</span>
            <strong>{{ duration(event.elapsed_ms) }}</strong>
            <small v-if="event.outcome!=='ok'">{{ outcomeLabel(event) }}</small>
          </div>
        </div>
        <p v-else class="replay-muted">{{ statusFor(selected)==='skipped'?'本次直接进入整理结果。':'没有完整的节点耗时记录。' }}</p>
        <div v-if="detail.steps.length" class="replay-calls" :class="{'replay-calls-expanded':showAll}" :tabindex="showAll?0:undefined" aria-label="节点调用列表">
          <table>
            <thead><tr><th scope="col">调用</th><th scope="col">结果</th><th scope="col">耗时</th></tr></thead>
            <tbody><tr v-for="(event,i) in visibleSteps" :key="i">
              <td><b>{{ describe(event) }}</b><small>{{ [providerLabel(event), event.day?'第 '+event.day+' 天':'', event.round?'第 '+event.round+' 轮':''].filter(Boolean).join(' · ') }}</small></td>
              <td>{{ outcomeLabel(event) }}</td>
              <td>{{ event.elapsed_ms>0?duration(event.elapsed_ms):'—' }}</td>
            </tr></tbody>
          </table>
        </div>
        <p v-else class="replay-muted">没有该节点的调用明细。</p>
        <button v-if="detail.steps.length>previewCount" class="replay-more" type="button" :aria-expanded="showAll"
                @click="showAll=!showAll">{{ showAll?'收起调用记录':'查看全部 '+detail.steps.length+' 条记录' }}</button>
      </section>
    </div>
  </section>
</template>

<style scoped>
.replay{margin:.35rem 0 .7rem;border:1px solid #d7e4ef;border-radius:16px;overflow:hidden;background:#fff;color:#18384f;min-width:0}
.replay-top{display:flex;align-items:center;justify-content:space-between;gap:.8rem;padding:.9rem 1.15rem;border-bottom:1px solid #e2eaf2;background:#fbfdff}
.replay-top h4,.replay-top p,.replay-kicker,.replay-muted,.branch-label,.inspector-head h5,.inspector-description{margin:0}
.replay-top h4{font-size:1.04rem;letter-spacing:.015em}
.replay-top p,.replay-top>span,.replay-muted,.branch-label,.inspector-description{font-size:.8rem;color:#4f697d;line-height:1.5}
.replay-top>span{border:1px solid #dbe6ef;border-radius:999px;padding:.16rem .55rem;white-space:nowrap}
.replay-grid{display:grid;grid-template-columns:minmax(216px, .77fr) minmax(0, 1.48fr)}
.replay-flow,.replay-inspector{display:flex;flex-direction:column;min-width:0;padding:1rem 1.1rem}
.replay-flow{background:#f6faff;border-right:1px solid #e0eaf3}
.replay-kicker{font-size:.76rem;font-weight:650;color:#4a657e;margin-bottom:.6rem}
.replay-step{min-width:0;position:relative}
.replay-step+.replay-step{padding-top:.6rem}
.replay-step+.replay-step::before,.flow-line{content:'';position:absolute;top:0;height:.63rem;left:1.2rem;border-left:2px solid #c8dcec;pointer-events:none}
.replay-step[data-state=done]::before,.replay-step[data-state=partial]::before,.flow-line-active{border-color:#81afd0}
.replay-node{width:100%;display:grid;grid-template-columns:1.5rem 1fr auto;align-items:center;gap:.42rem;min-height:42px;padding:.33rem .42rem;border:1px solid transparent;border-radius:8px;background:transparent;color:inherit;text-align:left;cursor:pointer}
.replay-node:hover{background:#eaf3fc}
.replay-node[aria-pressed=true]{border-color:#9abfdd;background:#e7f2fc}
.replay-node:focus-visible,.replay-calls:focus-visible{outline:2px solid #2071ad;outline-offset:2px}
.replay-node b{font-size:.87rem;min-width:0}
.flow-index{width:1.45rem;height:1.45rem;border-radius:50%;display:grid;place-items:center;background:#e2edf7;color:#365d7b;font-size:.65rem;font-weight:650;font-variant-numeric:tabular-nums}
.replay-status{justify-self:start;padding:.1rem .42rem;border-radius:999px;background:#edf1f5;color:#455d6f;font-size:.73rem;line-height:1.45;white-space:nowrap}
.replay-status[data-state=done]{background:#e5f4ec;color:#166045}
.replay-status[data-state=partial],.replay-status[data-state=open]{background:#fbefd8;color:#75500f}
.replay-status[data-state=failed],.replay-status[data-state=cancelled]{background:#fbeaec;color:#9c303a}
.replay-branch{padding-left:1.95rem}
.replay-branch::before{display:none}
.replay-branch .flow-line{height:100%;border-left-style:dashed}
.replay-branch .flow-line-active{border-left-style:solid}
.branch-label{margin:0 0 .15rem .32rem;position:relative}
.branch-label::before{content:'';position:absolute;left:-1.04rem;top:.7em;width:.8rem;border-top:1px dashed #9fbcd3}
.replay-branch-used .branch-label::before{border-top-style:solid;border-color:#5e94be}
.replay-branch .is-optional{border:1px dashed #cbdbe9;min-height:38px}
.replay-branch-used .is-optional{border:1px solid #a9c8e0}
.replay-node.is-optional[aria-pressed=true]{border-style:solid;border-color:#9abfdd}
.replay-flow>.replay-muted{margin:.65rem 0 0}
.inspector-head{display:flex;align-items:center;gap:.65rem}
.inspector-head h5{font-size:1.08rem;font-weight:700}
.inspector-description{margin:.3rem 0 .65rem}
.replay-runs{display:flex;flex-wrap:wrap;gap:.45rem 1.15rem;padding:.45rem 0 .65rem;margin-bottom:.35rem;border-bottom:1px solid #e6edf4}
.replay-runs>div{display:flex;align-items:baseline;flex-wrap:wrap;gap:.4rem}
.replay-runs span,.replay-runs small,.replay-calls small{font-size:.74rem;color:#4f697d}
.replay-runs strong{font-size:1rem;font-variant-numeric:tabular-nums}
.replay-calls{margin-top:.32rem;min-width:0}
.replay-calls-expanded{max-height:330px;overflow:auto;scrollbar-width:thin}
.replay-more{align-self:flex-start;padding:.4rem 0 0;font-size:.8rem;border:0;background:transparent;color:#205e8d;cursor:pointer}
.replay-more:hover{text-decoration:underline}
.replay-calls table{width:100%;table-layout:fixed;border-collapse:collapse;text-align:left;font-size:.8rem}
.replay-calls th,.replay-calls td{padding:.39rem .38rem;overflow-wrap:anywhere}
.replay-calls th{color:#45627a;font-size:.74rem;background:#f5f8fb;position:sticky;top:0;z-index:1}
.replay-calls th:first-child{width:43%}
.replay-calls th:last-child{width:20%}
.replay-calls td{border-bottom:1px solid #eaf0f5;vertical-align:top}
.replay-calls td:last-child,.replay-calls th:last-child{text-align:right;font-variant-numeric:tabular-nums}
.replay-calls td b,.replay-calls td small{display:block}
.replay-calls td small{margin-top:.12rem}
.replay-inspector>.replay-muted+.replay-muted{margin-top:.32rem}
</style>
