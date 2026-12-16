import qr from 'ant-design-vue/es/qrcode/qrcodegen'
import type { Attraction, DayPlan, Location, TripPlan } from '@/types'
import { spotPhotoChoices } from '@/content/spotPhotoChoices'
import { landscapes } from '@/content/landscapes'
import { routeModeText } from '@/content/routeModeText'

type Ctx = CanvasRenderingContext2D
type XY = [number, number]
type Art = {photo: HTMLImageElement; credit: string}
type Chapter = {day: DayPlan; index: number; photos: (Art | undefined)[]}
export type RoadbookPage = {blob: Blob; days: number[]; photoCount: number; stopCount: number}
const W = 840
const ink = '#183a54', shade = '#476479', blue = '#236492', edge = '#c7dce7', paper = '#e5f1f6'
const fonts = '"PingFang SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif'
const font = (c: Ctx, n: number, weight = 500) => {c.font = weight+' '+n+'px '+fonts}
const pad = (n: number) => String(n).padStart(2,'0')
function wrap(c: Ctx, value: string, width: number, cap: number) {
  const lines: string[] = []
  let line = ''
  const push = () => {lines.push(line);line=''}
  for (const ch of String(value || '').trim()) {
    if (ch === '\n') push()
    else {
      if (line && c.measureText(line+ch).width > width) push()
      line += ch
    }
    if (lines.length >= cap) {
      const i = cap-1
      while(c.measureText(lines[i]+'…').width > width && lines[i]) lines[i]=lines[i].slice(0,-1)
      lines[i]+='…'
      return lines
    }
  }
  if (line) push()
  return lines
}
function text(c: Ctx, value: string, x: number, y: number, size: number, width: number, max = 1, color = ink, bold = 500) {
  font(c,size,bold)
  c.fillStyle=color
  const lines=wrap(c,value,width,max)
  lines.forEach((s,i)=>c.fillText(s,x,y+i*Math.ceil(size*1.42)))
  return lines.length*Math.ceil(size*1.42)
}
function box(c:Ctx,x:number,y:number,w:number,h:number,fill:string,stroke?:string,r=16) {
  c.beginPath();c.roundRect(x,y,w,h,r);c.fillStyle=fill;c.fill()
  if(stroke){c.strokeStyle=stroke;c.lineWidth=1;c.stroke()}
}
function crop(c:Ctx,img:HTMLImageElement,x:number,y:number,w:number,h:number,r=0) {
  const z=Math.max(w/img.naturalWidth,h/img.naturalHeight)
  c.save()
  c.beginPath();c.roundRect(x,y,w,h,r);c.clip()
  c.drawImage(img,x+(w-img.naturalWidth*z)/2,y+(h-img.naturalHeight*z)/2,img.naturalWidth*z,img.naturalHeight*z)
  c.restore()
}
function readImage(url: string, max=3200): Promise<HTMLImageElement | undefined> {
  if(!url)return Promise.resolve(undefined)
  return new Promise(resolve=>{
    const img=new Image()
    const send=(ok:boolean)=>{clearTimeout(timer);img.onload=img.onerror=null;resolve(ok?img:undefined)}
    const timer=window.setTimeout(()=>send(false),max)
    img.crossOrigin='anonymous';img.referrerPolicy='no-referrer'
    img.onload=()=>send(true);img.onerror=()=>send(false);img.src=url
  })
}
// The online overview can display provider images. PNGs only embed photos licensed for reuse.
export async function spotArt(spot:Attraction,city:string):Promise<Art|undefined> {
  for(const choice of spotPhotoChoices(spot,city)){
    const asset=choice.credit
    if(choice.kind!=='licensed'||!asset)continue
    const photo=await readImage(choice.url)
    if(!photo)continue
    const licensePath={'CC0 1.0':'publicdomain/zero/1.0','CC BY-SA 4.0':'licenses/by-sa/4.0','CC BY 2.0':'licenses/by/2.0'}[asset.license]
    return {photo,credit:asset.title+' · '+asset.author+' · Wikimedia Commons · '+asset.license+' · creativecommons.org/'+licensePath+'/（裁切）'}
  }
}
function introFromPublicOrigin(raw: string) {
  try {
    const u = new URL(raw.trim())
    const host = u.hostname.replace(/\.$/, '')
    if (u.protocol !== 'https:' || u.username || u.password || !host.includes('.')
      || /\.(local|localhost|internal|lan|test|invalid|home|home\.arpa|corp)$/i.test(host)) return ''
    if (/^\d+(?:\.\d+){3}$/.test(host)) {
      const [a, b, c] = host.split('.').map(Number)
      if (a === 0 || a === 10 || a === 127 || a >= 224 ||
        (a === 100 && b >= 64 && b <= 127) || (a === 169 && b === 254) ||
        (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) ||
        (a === 192 && b === 0 && (c === 0 || c === 2)) ||
        (a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100))) ||
        (a === 203 && b === 0 && c === 113)) return ''
    }
    const intro = new URL('/intro', u.origin).href
    return intro.length <= 220 ? intro : ''
  } catch { return '' }
}
export function roadbookIntroUrl(origin: string, configured = import.meta.env.VITE_OPENTRIP_PUBLIC_ORIGIN || '') {
  return introFromPublicOrigin(configured) || introFromPublicOrigin(origin)
}
function contour(c:Ctx,x:number,y:number,w:number,h:number) {
  c.save();c.translate(x,y);c.scale(w/200,h/130)
  for(let i=0;i<6;i++){
    c.beginPath();c.moveTo(0,91+i*6)
    c.bezierCurveTo(49,89+i*5,59,40+i*5,101,53+i*4)
    c.bezierCurveTo(143,65+i*4,167,11+i*5,200,20+i*4)
    c.lineWidth=1;c.strokeStyle=i%2?'#dbeaf0':'#cbdfe9';c.stroke()
  }
  c.restore()
}
const rowHeight=235
const turnX=(i:number)=>i%2?612:228
function road(c:Ctx, y:number,count:number){
  const bends:XY[]=[[420,y+3],...Array.from({length:count},(_,i):XY=>[turnX(i),y+120+i*rowHeight]),[420,y+count*rowHeight-2]]
  const path=()=>{
    c.beginPath();c.moveTo(...bends[0]!)
    for(let i=1;i<bends.length;i++){
      const [x0,y0]=bends[i-1]!,[x1,y1]=bends[i]!,dy=y1-y0
      c.bezierCurveTo(x0,y0+.76*dy,x1,y1-.76*dy,x1,y1)
    }
  }
  c.save();c.lineCap='round'
  path();c.strokeStyle='#a9c9db';c.lineWidth=20;c.stroke()
  path();c.strokeStyle='#fcfcf4';c.lineWidth=16;c.stroke()
  path();c.strokeStyle='#487a9a';c.lineWidth=2;c.setLineDash([8,8]);c.stroke()
  c.restore()
}
const stickerSizes=[[176,112],[166,119],[184,102],[168,109]] as const
const stickerAngles=[-.069,.058,-.043,.075] as const
function sticker(c:Ctx,art:Art|undefined,x:number,y:number,i:number){
  const [w,h]=stickerSizes[i%4]!
  const angle=stickerAngles[i%4]!
  c.save();c.translate(x,y);c.rotate(angle)
  if(art){
    c.save();c.shadowColor='#174a6440';c.shadowBlur=16;c.shadowOffsetY=6
    box(c,-w/2-8,-h/2-8,w+16,h+20,'#fffcf0',undefined,5)
    c.restore()
    crop(c,art.photo,-w/2,-h/2,w,h,3)
    c.save();c.translate(4,-h/2-8);c.rotate(.12)
    box(c,-26,-7,52,14,'#edcd81e0',undefined,2);c.restore()
  }else{
    c.lineWidth=9;c.strokeStyle='#fefbf1';c.lineCap='round'
    c.beginPath();c.moveTo(0,-42);c.lineTo(0,51);c.stroke()
    c.lineWidth=4;c.strokeStyle='#396a83';c.stroke()
    c.beginPath();c.moveTo(-53,-30);c.lineTo(38,-30);c.lineTo(57,-13);c.lineTo(38,4);c.lineTo(-53,4);c.closePath()
    c.fillStyle='#f6d783';c.fill();c.lineWidth=5;c.strokeStyle='#fffdf4';c.stroke()
    c.beginPath();c.moveTo(48,12);c.lineTo(-32,12);c.lineTo(-48,27);c.lineTo(-32,42);c.lineTo(48,42);c.closePath()
    c.fillStyle='#80b8cf';c.fill();c.stroke()
    text(c,'→',-15,-7,24,34,1,'#243c4b',800);text(c,'←',-13,34,21,34,1,'#173d53',800)
    c.beginPath();c.ellipse(0,59,30,4,0,0,Math.PI*2);c.fillStyle='#a3c4d1';c.fill()
  }
  c.restore()
  return art ? Math.ceil(Math.cos(angle)*(w/2+8)+Math.abs(Math.sin(angle))*(h/2+12)) : 61
}
type Stop={name:string;point?:XY;kind?:'起点'|'终点'}
function locate(p?:Location|null):XY|undefined {
  if(p && Number.isFinite(p.longitude) && Number.isFinite(p.latitude) &&
    Math.abs(p.longitude)<=180 && Math.abs(p.latitude)<=90 && (p.longitude!==0 || p.latitude!==0))return [p.longitude,p.latitude]
}
function dayMap(day:DayPlan) {
  const stops:Stop[]=day.attractions.map(a=>({name:a.name,point:a.location_verified?locate(a.location):undefined}))
  if(day.custom_anchors) {
    if(day.start_anchor)stops.unshift({name:day.start_anchor.name,kind:'起点',point:locate(day.start_anchor.location)})
    if(day.end_anchor)stops.push({name:day.end_anchor.name,kind:'终点',point:locate(day.end_anchor.location)})
  } else if(day.hotel){
    if(!day.is_transfer_day)stops.unshift({name:day.hotel.name,kind:'起点',point:locate(day.hotel.location)})
    stops.push({name:day.hotel.name,kind:'终点',point:locate(day.hotel.location)})
  }
  const legs=(day.route_legs || []).filter(r=>r.status==='verified'&&r.path?.length>1
    && r.path.every(p=>Number.isFinite(p[0])&&Number.isFinite(p[1])&&Math.abs(p[0])<=180&&Math.abs(p[1])<=90))
  return {stops,legs}
}
const mapModes = {
  walking: {label:'步行', color:'#207c67', dash:[4,6]},
  transit: {label:'公交 / 地铁', color:'#306da2', dash:[]},
  driving: {label:'驾车 / 打车', color:'#9b5731', dash:[]},
}
const stopCountForMap=(day:DayPlan)=>day.attractions.length+(day.custom_anchors
  ? Number(!!day.start_anchor)+Number(!!day.end_anchor)
  : day.hotel ? Number(!day.is_transfer_day)+1 : 0)
const routeCardHeight=(day:DayPlan)=>416+Math.max(1,Math.ceil(stopCountForMap(day)/2))*31

/** 用已保存的真实路线绘制可读的示意图；缺少路径时不拿直线补齐。 */
function drawMap(c:Ctx,d:Chapter,y:number) {
  const {stops,legs}=dayMap(d.day)
  const coords=[...stops.flatMap(s=>s.point?[s.point]:[]),...legs.flatMap(l=>l.path)]
  const positioned=stops.filter(s=>s.point).length
  const x=48,w=744,mapX=x+24,mapW=w-48,mapY=y+104,h=248, height=routeCardHeight(d.day)
  box(c,x,y,w,height-19,'#fff',edge,22)
  box(c,mapX,y+21,82,26,'#e5f0f7',undefined,7)
  text(c,'DAY '+pad(d.index+1),mapX+11,y+40,15,65,1,blue,760)
  text(c,d.day.city || '当日行程',mapX,y+76,25,370,1,ink,760)
  c.save();c.textAlign='right'
  text(c,d.day.date,x+w-24,y+41,16,160,1,shade,650)
  text(c,legs.length?legs.length+' 段路线 · '+positioned+'/'+stops.length+' 站已定位'
      : positioned?positioned+'/'+stops.length+' 站已定位 · 暂无路线'
      : '暂无可用坐标',x+w-24,y+76,15,287,1,shade)
  c.restore()

  const wash=c.createLinearGradient(mapX,mapY,mapX+mapW,mapY+h)
  wash.addColorStop(0,'#f2f8fa');wash.addColorStop(1,'#e6f0f3')
  c.save()
  c.beginPath();c.roundRect(mapX,mapY,mapW,h,13);c.clip()
  c.fillStyle=wash;c.fillRect(mapX,mapY,mapW,h)
  // 使用点阵而非仿造街道，城市与地名只取当前行程。
  c.fillStyle='#bacfd9'
  for(let u=mapX+14;u<mapX+mapW;u+=21)for(let v=mapY+14;v<mapY+h;v+=21)c.fillRect(u,v,1.5,1.5)
  if(coords.length){
    let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity
    for(const [lng,lat] of coords){minX=Math.min(minX,lng);maxX=Math.max(maxX,lng);minY=Math.min(minY,lat);maxY=Math.max(maxY,lat)}
    const lonScale=Math.max(.1,Math.cos((minY+maxY)*Math.PI/360))
    const zoom=Math.min((mapW-137)/Math.max(.00015,(maxX-minX)*lonScale),(h-100)/Math.max(.00015,maxY-minY))
    const px=(p:XY):XY=>[mapX+mapW/2+(p[0]-(minX+maxX)/2)*zoom*lonScale,mapY+h/2-(p[1]-(minY+maxY)/2)*zoom]
    for(const l of legs){
      const mode=mapModes[l.mode]
      if(!mode)continue
      c.beginPath();l.path.forEach((p,i)=>{const [a,b]=px(p);if(i)c.lineTo(a,b);else c.moveTo(a,b)})
      c.lineJoin='round';c.lineCap='round';c.strokeStyle='#fff';c.lineWidth=10;c.stroke()
      c.strokeStyle=mode.color;c.lineWidth=5;c.setLineDash(mode.dash);c.stroke();c.setLineDash([])
    }
    const groups:{x:number;y:number;labels:number[]}[]=[]
    stops.forEach((stop,i)=>{
      if(!stop.point)return
      const [a,b]=px(stop.point)
      const g=groups.find(s=>Math.hypot(s.x-a,s.y-b)<47)
      if(g)g.labels.push(i+1);else groups.push({x:a,y:b,labels:[i+1]})
    })
    for(const g of groups){
      const first=g.labels[0]!
      const tag=g.labels.length>3?first+'+'+(g.labels.length-1):g.labels.join('·')
      font(c,15,760)
      const width=Math.max(27,c.measureText(tag).width+14)
      const center=Math.min(mapX+mapW-width/2-10,Math.max(mapX+width/2+10,g.x))
      const terminal=g.labels.length===1?stops[first-1]?.kind:undefined
      box(c,center-width/2,g.y-13,width,26,terminal==='起点'?'#226b5a':terminal==='终点'?'#885339':'#204965','#fff',13)
      c.fillStyle='#fff';c.textAlign='center';c.fillText(tag,center,g.y+5);c.textAlign='start'
    }
    box(c,mapX+mapW-56,mapY+13,42,24,'#ffffff',undefined,8)
    text(c,'↑ N',mapX+mapW-48,mapY+30,14,34,1,blue,700)
  }else{
    text(c,'暂无可绘制的路线',mapX+24,mapY+117,25,mapW-48,1,ink,700)
    text(c,'下方仍按行程顺序列出站点。',mapX+24,mapY+150,17,mapW-48,1,shade)
  }
  c.restore()
  if(legs.length){
    let lx=mapX
    const active=new Set(legs.map(l=>l.mode))
    for(const [mode,item] of Object.entries(mapModes)){
      if(!active.has(mode as keyof typeof mapModes))continue
      c.save();c.beginPath();c.moveTo(lx+2,y+374);c.lineTo(lx+27,y+374)
      c.lineWidth=4;c.lineCap='round';c.strokeStyle=item.color;c.setLineDash(item.dash);c.stroke();c.restore()
      text(c,item.label,lx+34,y+379,15,100,1,shade,650);lx+=123
    }
  } else text(c,positioned?'仅标出已定位站点，未绘制连线。':'未定位站点无坐标，不显示在图中。',mapX,y+379,15,mapW,1,shade)
  c.save();c.textAlign='right'
  text(c,'路线示意 · 非导航底图',x+w-24,y+379,13,185,1,shade)
  c.restore()
  const tile=(mapW-18)/2
  if(!stops.length)text(c,'这一天没有安排站点。',mapX,y+413,15,mapW,1,shade)
  stops.forEach((stop,i)=>{
    const sx=mapX+(i%2)*(tile+18),sy=y+395+Math.floor(i/2)*31
    const tag=stop.kind?stop.kind+' · ':''
    box(c,sx,sy,tile,26,i%4<2?'#f2f7fa':'#fff',undefined,7)
    text(c,pad(i+1),sx+8,sy+18,14,28,1,stop.point?blue:shade,760)
    text(c,tag+stop.name,sx+36,sy+18,15,tile-(stop.point?44:112),1,ink,600)
    if(!stop.point)text(c,'未定位',sx+tile-63,sy+18,13,56,1,shade)
  })
  return y+height
}
function endpoint(c:Ctx,y:number,label:'起点'|'终点',name:string,join:boolean){
  const fill=label==='起点'?'#236e62':'#8b4e36'
  font(c,19,700)
  const w=Math.min(650,Math.ceil(c.measureText(label+' · '+name).width+34))
  if(join){
    const pinY=label==='起点'?y+47:y-12
    c.beginPath();c.moveTo(W/2,label==='起点'?y+36:y);c.lineTo(W/2,pinY)
    c.strokeStyle='#a9c9db';c.lineWidth=2;c.stroke()
    c.beginPath();c.arc(W/2,pinY,8,0,Math.PI*2);c.fillStyle=fill;c.fill()
    c.strokeStyle='#fffdf4';c.lineWidth=2;c.stroke()
  }
  box(c,(W-w)/2,y,w,36,'#fbfcf6','#bed4dd',18)
  c.save();c.textAlign='center'
  text(c,label+' · '+name,W/2,y+24,19,w-26,1,fill,700)
  c.restore()
}
function drawDay(c:Ctx,{day,index,photos}:Chapter,y:number) {
  const head=y
  const start=day.custom_anchors?day.start_anchor?.name:!day.is_transfer_day?day.hotel?.name:undefined
  const end=day.custom_anchors?day.end_anchor?.name:day.hotel?.name
  contour(c,603,y-18,194,114)
  box(c,48,y,108,39,'#275a7c',undefined,6)
  text(c,'DAY '+pad(index+1),61,y+26,19,90,1,'#fffdf4',800)
  text(c,day.date,172,y+26,20,230,1,blue,700)
  if(day.city)text(c,day.city,48,y+80,31,700,1,ink,770)
  const first=day.attractions[0]?.name, last=day.attractions.at(-1)?.name
  const hasStops=day.attractions.length>0
  endpoint(c,head+97,'起点',start||first||'未设置',hasStops)
  y=head+141
  if(!day.attractions.length)text(c,'当天未安排景点',48,y+28,22,740,1,shade)
  else road(c,y,day.attractions.length)
  for(const [i,spot] of day.attractions.entries()){
    const mid=y+120+i*rowHeight, x=turnX(i), leftTurn=i%2===0
    const art=photos[i]
    const stickerX=leftTurn?(art?368:403):(art?472:437)
    const stickerHalf=sticker(c,art,stickerX,mid,i)
    c.beginPath();c.arc(x,mid,21,0,Math.PI*2);c.fillStyle='#fefcf1';c.fill()
    c.beginPath();c.arc(x,mid,15,0,Math.PI*2);c.fillStyle='#a74427';c.fill()
    c.textAlign='center';text(c,String(i+1),x,mid+6,17,26,1,'#fff',780);c.textAlign='start'
    const tx=stickerX+(leftTurn?1:-1)*(stickerHalf+16)
    const tw=leftTurn?792-tx:tx-48
    const prev=day.attractions[i-1]?.name||start
    const leg=prev?day.route_legs?.find(l=>l.origin===prev&&l.destination===spot.name):undefined
    const mode=leg?.status==='verified'?routeModeText(leg)+(leg.duration_s?' · '+Math.ceil(leg.duration_s/60)+' 分钟':'')
      :prev&&day.transportation?day.transportation+' · 待核验':''
    const fields=[
      {value:spot.start_time||'时间待定',size:21,max:1,color:blue,weight:750},
      {value:spot.name,size:28,max:2,color:ink,weight:770},
      {value:spot.address,size:19,max:2,color:shade,weight:500},
      {value:mode,size:18,max:1,color:blue,weight:690},
    ].filter(field=>field.value).map(field=>{
      font(c,field.size,field.weight)
      return {...field,lines:wrap(c,field.value,tw,field.max),step:Math.ceil(field.size*1.35)}
    })
    const total=fields.reduce((sum,f)=>sum+f.lines.length*f.step+2,0)
    let ty=mid-total/2
    c.save();c.textAlign=leftTurn?'left':'right'
    for(const field of fields){
      font(c,field.size,field.weight);c.fillStyle=field.color
      for(const ln of field.lines){c.fillText(ln,tx,ty+field.size*.88);ty+=field.step}
      ty+=2
    }
    c.restore()
  }
  y+=Math.max(68,day.attractions.length*rowHeight)
  const home=end&&last?day.route_legs?.find(l=>l.origin===last&&l.destination===end&&l.status==='verified'):undefined
  endpoint(c,y+10,'终点',end||last||'未设置',hasStops)
  if(home){
    c.save();c.textAlign='center'
    text(c,routeModeText(home)+(home.duration_s?' · '+Math.ceil(home.duration_s/60)+' 分钟':''),W/2,y+67,16,700,1,blue,650)
    c.restore()
  }
  return y+100
}
const dayHeight=(ch:Chapter)=>241+Math.max(68,ch.day.attractions.length*rowHeight)
function drawQr(c:Ctx,url:string,y:number){
  if(!url)return
  const code=qr.QrCode.encodeText(url,qr.QrCode.Ecc.MEDIUM)
  const scale=Math.floor(158/(code.size+8)), side=(code.size+8)*scale
  const x=758-side, top=y+20
  c.fillStyle='#fff';c.fillRect(x,top,side,side)
  c.fillStyle='#142f44'
  for(let j=0;j<code.size;j++)for(let i=0;i<code.size;i++)if(code.getModule(i,j))c.fillRect(x+(i+4)*scale,top+(j+4)*scale,scale,scale)
}
function png(canvas: HTMLCanvasElement) {
  return new Promise<Blob>((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(new Error('图片生成失败，请重试。')),'image/png'))
}
export async function renderRoadbook(plan:TripPlan,url:string,includeMaps:boolean,progress:(line:string)=>void,signal:AbortSignal,selectedDays:number[],coverIndex:number):Promise<RoadbookPage[]> {
  const canvas=document.createElement('canvas')
  canvas.width=W
  const ctx=canvas.getContext('2d')
  if(!ctx)throw new Error('当前浏览器不支持图片导出。')
  const [hero,scenic,wordmark]=await Promise.all([
    readImage(landscapes[coverIndex]?.src || landscapes[0].src),
    readImage(landscapes[1].src),
    readImage('/art/opentrip-wordmark-light.svg'),
  ])
  const footerHeight=url ? 210 : 154
  const chapters:Chapter[]=[]
  const pages:RoadbookPage[]=[]
  const selected=new Set(selectedDays)
  for(const [index,day] of plan.days.entries())if(selected.has(index))chapters.push({day,index,photos:[]})
  if(!chapters.length)throw new Error('至少选择一天。')
  for(const chapter of chapters){
    if(signal.aborted)return []
    progress('正在整理第 '+(chapter.index+1)+' 天的景点配图…')
    for(let i=0;i<chapter.day.attractions.length;i+=5){
      const chunk=chapter.day.attractions.slice(i,i+5)
      chapter.photos.push(...await Promise.all(chunk.map(a=>spotArt(a,chapter.day.city||plan.city))))
    }
  }
  const chunks:Chapter[][]=[]
  let group:Chapter[]=[], available=11500
  for(const chapter of chapters){
    const cost=dayHeight(chapter)+(includeMaps?routeCardHeight(chapter.day):0)
    if(group.length && (cost>available || group.length>=5)){chunks.push(group);group=[];available=11500}
    group.push(chapter);available-=cost
  }
  if(group.length || !chunks.length)chunks.push(group)
  for(const [part,chunk] of chunks.entries()){
    if(signal.aborted)return []
    progress('正在绘制路书 '+(part+1)+' / '+chunks.length+'…')
    const cities=[...new Set(chunk.map(ch=>ch.day.city || plan.city).filter(Boolean))]
    const title=cities.join(' → ') || plan.city
    const top=392
    const credits=[...new Set(chunk.flatMap(ch=>ch.photos.flatMap(art=>art?[art.credit]:[])))]
    const creditHeight=credits.reduce((n,credit)=>{
      font(ctx,14);return n+wrap(ctx,credit,730,4).length*20+4
    },0)
    const mapHeight=includeMaps&&chunk.length?148+chunk.reduce((n,ch)=>n+routeCardHeight(ch.day),0):0
    const height=top+chunk.reduce((n,ch)=>n+dayHeight(ch),0)+mapHeight+footerHeight+(credits.length?64+creditHeight:0)
    if(height>15700)throw new Error('当天景点太多，超出单张图片限制。')
    canvas.height=height
    ctx.fillStyle=paper;ctx.fillRect(0,0,W,height)
    ctx.fillStyle='#83afc344'
    for(let yy=362;yy<height;yy+=25)for(let xx=22;xx<W;xx+=25)ctx.fillRect(xx,yy,2,2)
    ctx.fillStyle='#133b59';ctx.fillRect(14,0,W-14,345)
    if(hero)crop(ctx,hero,14,0,W-14,345)
    const g=ctx.createLinearGradient(14,0,W,0)
    g.addColorStop(0,'#0c2943');g.addColorStop(.6,'#153550aa');g.addColorStop(1,'#15355029')
    ctx.fillStyle=g;ctx.fillRect(14,0,W-14,345)
    text(ctx,'OPENTRIP   /   旅行路书',48,55,20,700,1,'#e2f1fc',740)
    ctx.fillStyle='#8fbedc';ctx.fillRect(48,76,44,3)
    const headerHeight=text(ctx,title || '旅行路书',48,133,53,735,2,'#fff',760)
    const dayNos=chunk.map(ch=>ch.index+1)
    const dates=chunk.map(ch=>ch.day.date)
    const consecutive=dayNos.every((n,i)=>i===0||n===dayNos[i-1]!+1)
    const heading=consecutive&&dates.length>1?dates[0]+' 至 '+dates[dates.length-1]:dates.length===1?dates[0]!:dates.map(d=>d.slice(5)).join('  /  ')
    text(ctx,heading,50,149+headerHeight,21,720,1,'#e2f1fc',660)
    text(ctx,chunk.length+' 天 · '+chunk.reduce((n,ch)=>n+ch.day.attractions.length,0)+' 站'+(chunks.length>1?'   /   第 '+(part+1)+' 卷':''),50,188+headerHeight,19,720,1,'#e2f1fc')
    let y=top
    for(const d of chunk)y=drawDay(ctx,d,y)
    if(includeMaps&&chunk.length){
      box(ctx,48,y+8,744,112,'#164461',undefined,17)
      if(scenic)crop(ctx,scenic,420,y+8,372,112,17)
      text(ctx,'02   /   ROUTE ATLAS',72,y+47,15,320,1,'#d5eaf8',730)
      text(ctx,'每日路线图册',72,y+91,31,330,1,'#fff',770)
      y+=148
      for(const ch of chunk)y=drawMap(ctx,ch,y)
    }
    if(credits.length){
      text(ctx,'景点照片来源',48,y+25,16,730,1,ink,740)
      let line=y+49
      for(const credit of credits)line+=text(ctx,credit,48,line,14,730,4,shade)+4
      y+=64+creditHeight
    }
    ctx.fillStyle='#143e59';ctx.fillRect(14,y,W-14,height-y)
    const centerY=y+footerHeight/2
    text(ctx,'旅程未完，下一站见。',48,centerY-(url?39:10),34,510,1,'#fff',760)
    if(wordmark)ctx.drawImage(wordmark,48,centerY+(url?-23:10),131,32)
    else text(ctx,'OpenTrip 旅行路书',50,centerY+(url?1:35),17,495,1,'#dfedf5')
    if(url){
      text(ctx,'扫码查看 OpenTrip 产品介绍',50,y+145,16,515,1,'#dfedf5')
      text(ctx,new URL(url).host,50,y+174,15,515,1,'#a9cbdf')
      drawQr(ctx,url,y)
    }
    pages.push({blob:await png(canvas),days:dayNos,photoCount:chunk.reduce((n,ch)=>n+ch.photos.filter(Boolean).length,0),stopCount:chunk.reduce((n,ch)=>n+ch.day.attractions.length,0)})
  }
  canvas.width=canvas.height=1
  return pages
}

