<script setup lang="ts">
import { ref, computed, onUnmounted } from 'vue'
import type { TripPlan } from '@/types'
import { landscapes } from '@/content/landscapes'
import { roadbookIntroUrl, renderRoadbook } from '@/content/roadbookImage'
const props=defineProps<{plan:TripPlan}>()
const introUrl=roadbookIntroUrl(window.location.origin)
const dialog=ref<HTMLDialogElement>()
const showMaps=ref(true)
const days=ref<number[]>([])
const cover=ref(-1)
const everyDay=()=>props.plan.days.map((_,i)=>i)
const all=computed(()=>days.value.length===props.plan.days.length)
function chooseCover(){
  const options=landscapes.map((_,i)=>i).filter(i=>i!==cover.value)
  cover.value=options[Math.floor(Math.random()*options.length)] ?? 0
}
const dayLabel=(ns:number[])=>ns.length>1&&ns.every((n,i)=>!i||n===ns[i-1]!+1)
  ? '第 '+ns[0]+' 至 '+ns[ns.length-1]+' 天' : '第 '+ns.join('、')+' 天'
const busy=ref(false)
const status=ref('')
const failure=ref('')
const applied=ref('')
const preview=ref<{url:string;label:string;name:string;photoCount:number;stopCount:number}[]>([])
const signature=computed(()=>JSON.stringify([showMaps.value,[...days.value].sort((a,b)=>a-b),cover.value]))
const current=ref(0)
let controller:AbortController|undefined
let opener:HTMLElement|null=null
function release(){
  preview.value.forEach(pic=>URL.revokeObjectURL(pic.url));preview.value=[]
}
async function generate(){
  if(busy.value||!days.value.length)return
  controller?.abort()
  const req=new AbortController()
  const config=signature.value
  controller=req
  failure.value=''
  busy.value=true
  try{
    const images=await renderRoadbook(props.plan,introUrl,showMaps.value,s=>{if(!req.signal.aborted)status.value=s},req.signal,days.value,cover.value)
    if(req.signal.aborted)return
    release()
    current.value=0
    const base=(props.plan.city||'OpenTrip').replace(/[\\/:*?"<>|]+/g,'-')
    preview.value=images.map((p,i)=>({url:URL.createObjectURL(p.blob),
      label:dayLabel(p.days),photoCount:p.photoCount,stopCount:p.stopCount,
      name:base+'-OpenTrip旅行路书-'+dayLabel(p.days).replace(/ /g,'')+(images.length>1?'-'+(i+1):'')+'.png'}))
    applied.value=config
  }catch(e){
    if(!req.signal.aborted)failure.value=e instanceof Error?e.message:'暂时无法生成图片。'
  }finally{
    if(!req.signal.aborted){busy.value=false;status.value=''}
  }
}
function open(event?:MouseEvent){
  if(!dialog.value||dialog.value.open)return
  opener=(event?.currentTarget instanceof HTMLElement?event.currentTarget:document.activeElement as HTMLElement|null)
  days.value=everyDay()
  chooseCover()
  dialog.value.showModal()
  void generate()
}
function closed(){
  controller?.abort()
  busy.value=false
  status.value=''
  failure.value=''
  release()
  opener?.focus({preventScroll:true})
}
onUnmounted(()=>{controller?.abort();release()})
defineExpose({open})
</script>

<template>
  <dialog ref="dialog" class="rb-dialog" aria-labelledby="rb-title" @close="closed">
    <div class="rb-frame">
      <header class="rb-head">
        <div><p class="rb-kicker">OPENTRIP / ROADBOOK</p><h2 id="rb-title">导出旅行路书</h2></div>
        <button type="button" class="rb-icon" aria-label="关闭导出预览" @click="dialog?.close()">×</button>
      </header>
      <div class="rb-scroll">
        <form class="rb-options" @submit.prevent="generate">
          <fieldset class="rb-days" :disabled="busy">
            <legend>导出日期</legend>
            <div class="rb-date-grid">
              <button type="button" class="rb-all" :aria-pressed="all" @click="days=everyDay()">全部</button>
              <label v-for="(day,i) in plan.days" :key="i" class="rb-day">
                <input v-model="days" :value="i" type="checkbox">
                <span><b>第 {{ i+1 }} 天</b><small>{{ day.date.slice(5).replace('-', '/') }}</small></span>
              </label>
            </div>
          </fieldset>
          <small v-if="introUrl" class="rb-qr-note">自动附上 OpenTrip 产品介绍二维码</small>
          <div class="rb-row">
            <label><input v-model="showMaps" type="checkbox" :disabled="busy"> 附上每日路线示意图</label>
            <button type="submit" class="rb-secondary" :disabled="busy || !days.length || (applied===signature && !!preview.length)">更新预览</button>
          </div>
          <div class="rb-cover" v-if="landscapes[cover]">
            <small>封面：{{ landscapes[cover]?.name }}</small>
            <button type="button" class="rb-swap" :disabled="busy || !days.length" @click="chooseCover(); generate()">换一张</button>
          </div>
          <p v-if="failure" class="rb-error" role="alert">{{ failure }}</p>
        </form>
        <p v-if="busy" class="rb-status" role="status">{{ status || '正在准备路书…' }}</p>
        <div v-if="preview.length && !busy && applied===signature" class="rb-preview">
          <nav v-if="preview.length>1" aria-label="选择一卷路书">
            <button v-for="(pic,i) in preview" :key="pic.url" type="button" :aria-pressed="current===i" @click="current=i">{{ pic.label }}</button>
          </nav>
          <p v-if="preview[current].photoCount < preview[current].stopCount" class="rb-photo-note">
            已加入 {{ preview[current].photoCount }} 张可导出的景点照片；其余使用卡通路牌。
          </p>
          <img :src="preview[current].url" :alt="plan.city+'旅行路书，'+preview[current].label">
        </div>
      </div>
      <footer class="rb-foot">
        <span v-if="preview.length > 1">第 {{ current+1 }} / {{ preview.length }} 卷</span><span v-else>PNG 长图</span>
        <a v-if="preview.length && !busy && applied===signature" class="rb-download" :href="preview[current].url" :download="preview[current].name">下载路书</a>
        <button v-else class="rb-download" type="button" disabled>下载路书</button>
      </footer>
    </div>
  </dialog>
</template>

<style scoped>
.rb-dialog{padding:0;width:min(610px,calc(100% - 26px));max-width:none;max-height:min(90dvh,850px);border-radius:18px;border:1px solid #c8dbe9;overflow:hidden;color:#173b5b;background:#f7fbfe;box-shadow:0 18px 52px #132f5340}
.rb-dialog::backdrop{background:#122f5152}
.rb-frame{display:grid;grid-template-rows:auto minmax(0,1fr) auto;max-height:min(90dvh,850px)}
.rb-head,.rb-foot{display:flex;align-items:center;justify-content:space-between;padding:10px 18px;background:#edf5fb}
.rb-head h2,.rb-head p,.rb-error{margin:0}
.rb-head h2{font-size:20px;color:#173b5b}
.rb-kicker{font-size:10px;letter-spacing:.13em;color:#306284;font-weight:750}
.rb-icon{width:42px;height:42px;border-radius:8px;cursor:pointer;font-size:25px;color:#315e7f;border:0;background:transparent}
.rb-icon:hover{background:#dbeefa}
.rb-scroll{overflow:auto;overscroll-behavior:contain}
.rb-options{display:grid;gap:6px;padding:12px 18px;border-bottom:1px solid #d3e4ee}
.rb-days{margin:0 0 5px;padding:0;border:0;min-width:0}
.rb-days legend{font-size:13px;font-weight:750;margin-bottom:6px}
.rb-date-grid{display:flex;gap:6px;flex-wrap:wrap;max-height:126px;overflow-y:auto;padding:3px}
.rb-all,.rb-day span{display:flex;align-items:center;justify-content:center;gap:5px;min-height:40px;border:1px solid #cbdeeb;border-radius:8px;padding:0 10px;background:#fff;color:#2d5572;font:inherit;font-size:13px;cursor:pointer}
.rb-day{position:relative}.rb-day input{position:absolute;inset:0;margin:0;width:100%;height:100%;opacity:0;cursor:pointer}
.rb-day input:focus-visible + span{outline:2px solid #397eb5;outline-offset:1px}
.rb-all[aria-pressed=true],.rb-day input:checked + span{background:#e4f1fb;border-color:#81afd0;color:#17496d}
.rb-day small{font-size:11px}
.rb-cover{display:flex;align-items:center;justify-content:space-between}
.rb-swap{border:0;background:none;padding:6px;color:#255b87;font:inherit;font-size:13px;cursor:pointer;min-height:34px}
.rb-swap:disabled{opacity:.5;cursor:default}
.rb-qr-note{display:block;line-height:1.45}
.rb-row{display:flex;gap:6px 12px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.rb-row label{display:flex;align-items:center;gap:6px;min-height:36px;font-size:13px}
.rb-row input{width:16px;height:16px;accent-color:#245d92}
.rb-options small,.rb-foot span,.rb-status{font-size:12px;color:#4b657b}
.rb-status{padding:18px;font-size:14px}
.rb-error{color:#903e29;font-size:13px}
.rb-secondary,.rb-preview nav button{background:#fff;color:#255b87;border:1px solid #c5dbe9;border-radius:8px;padding:6px 10px;font:inherit;font-size:13px;min-height:36px;cursor:pointer}
.rb-secondary:disabled{opacity:.5;cursor:default}
.rb-preview{background:#e1edf4;padding:14px 14px 20px}
.rb-preview nav{display:flex;gap:5px;flex-wrap:wrap;margin-bottom:9px}
.rb-preview nav button[aria-pressed=true]{background:#e1f0fb;border-color:#8abae1}
.rb-photo-note{font-size:12px;color:#35556d;margin:0 0 9px}
.rb-preview img{display:block;width:100%;border-radius:8px;box-shadow:0 3px 14px #23496720}
.rb-foot{padding-bottom:max(10px,env(safe-area-inset-bottom));border-top:1px solid #d3e4ee}
.rb-download{border:1px solid #255d90;color:#fff;background:#255d90;border-radius:8px;padding:8px 13px;font:inherit;font-size:13px;font-weight:700;text-decoration:none}
.rb-download:disabled{background:#dceaf3;color:#557086;border-color:#dceaf3}
:focus-visible{outline:2px solid #397eb5;outline-offset:2px}
@media (max-width:600px){.rb-head,.rb-foot,.rb-options{padding-inline:12px}.rb-preview{padding:10px}.rb-download,.rb-secondary{min-height:44px;display:inline-flex;align-items:center}}
</style>

