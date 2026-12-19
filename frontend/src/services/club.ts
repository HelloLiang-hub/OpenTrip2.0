import { reactive } from 'vue'

export type AgentEvent={provider?:string;phase:string;action:string;outcome:string;elapsed_ms:number;day?:number;round?:number;at:number;tool_args?:Record<string,string>|null}
export type ClubUser = {id:string;username:string;role:'user'|'admin';quota:number}
export const club = reactive<{ready:boolean; enabled:boolean; user:ClubUser|null}>({ready:false,enabled:false,user:null})

function clearTripCache() {
  for (const key of ['tripPlan','planId','graphData','tripTaskId','pendingTripTask','openTripTask']) sessionStorage.removeItem(key)
  for(let i=sessionStorage.length-1;i>=0;i--){
    const key=sessionStorage.key(i)
    if(key && /(?:trip|roadbook|plan|graph|task)/i.test(key)) sessionStorage.removeItem(key)
  }
}

export async function clubApi<T>(path:string,method='GET',body?:unknown):Promise<T> {
  const response=await fetch('/api'+path,{method,credentials:'same-origin',cache:'no-store',
    ...(body!==undefined?{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})})
  const data=await response.json().catch(()=>null)
  if(!response.ok){
    if(response.status===401 && club.enabled && !path.startsWith('/auth/')){
      clearTripCache();club.user=null;club.ready=false
      if(location.pathname!=='/login') location.assign('/login')
    }
    throw new Error(typeof data?.detail==='string'?data.detail:'操作没有完成，请检查输入或稍后再试。')
  }
  return data as T
}

let loading:Promise<void>|undefined
export function syncClub():Promise<void> {
  if(loading) return loading
  loading=clubApi<{enabled:boolean;user:ClubUser|null}>('/auth/session').then(s=>{
    if(!s||typeof s.enabled!=='boolean')throw new Error('无法确认登录状态。')
    if(s.enabled){
      const id=s.user?.id || ''
      if(sessionStorage.getItem('opentrip.club-owner')!==id){clearTripCache();sessionStorage.setItem('opentrip.club-owner',id)}
    }
    club.user=s.user;club.enabled=s.enabled;club.ready=true
  }).finally(()=>{loading=undefined})
  return loading
}

export async function signOut(){
  await clubApi('/auth/logout','POST')
  clearTripCache()
  club.user=null
  sessionStorage.removeItem('opentrip.club-owner')
  location.assign('/login')
}
