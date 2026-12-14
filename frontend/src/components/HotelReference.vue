<script setup lang="ts">
import { onMounted, ref } from 'vue'
import MeituanBookingLink from '@/components/MeituanBookingLink.vue'
import { hotelReferenceEnabled, loadHotelReference, type HotelReferenceReport } from '@/services/api'
const props=defineProps<{planId:string; dayIndex:number; currentHotelId?:string|null}>()
const emit=defineEmits<{choose:[item:{poi_id:string;name:string},event:MouseEvent]}>()
const allowed=ref(false)
const busy=ref(false)
const error=ref('')
const report=ref<HotelReferenceReport|null>(null)
onMounted(async()=>{try{allowed.value=await hotelReferenceEnabled()}catch{allowed.value=false}})
async function search(){
  if(busy.value)return
  busy.value=true
  error.value=''
  try { report.value=await loadHotelReference(props.planId,props.dayIndex) }
  catch(e){error.value=e instanceof Error?e.message:'暂时查不到住宿参考。'}
  finally{busy.value=false}
}
</script>

<template>
  <details v-if="allowed" class="ot-hotel-ref">
    <summary>住宿参考 <small>按活动片区与住宿偏好</small></summary>
    <div class="ot-hotel-ref-body">
      <p>美团最多推荐 5 家，只展示高德能对上分店的候选，最多 3 家。</p>
      <button type="button" class="ot-link" :disabled="busy" @click="search">{{ busy?'正在查美团…':report?'重新查询':'查美团住宿' }}</button>
      <p v-if="busy" role="status">通常需要一些时间，可以先继续看路书。</p>
      <p v-if="error" role="status">{{ error }}</p>
      <template v-if="report">
        <p>{{ report.city }} · {{ report.area }}附近<br>入住 {{ report.check_in }}／离店 {{ report.check_out }} · {{ report.preference }}</p>
        <p v-if="!report.items.length">这次没有匹配到同一家分店的候选，当前住宿不变。</p>
        <ul v-else>
          <li v-for="item in report.items" :key="item.url">
            <strong>{{ item.name }}</strong>
            <small v-if="item.matches_preference">符合住宿偏好</small>
            <div v-if="item.map_name && item.map_name !== item.name">高德搜索结果：{{ item.map_name }}</div>
            <div v-if="item.meituan_address && item.meituan_address !== item.address">美团地址：{{ item.meituan_address }}</div>
            <div v-if="item.address">高德地址：{{ item.address }}</div>
            <div>{{ item.minutes !== null ? '当天首尾交通约 ' + item.minutes + ' 分钟' : item.poi_id ? '暂无通勤估算' : '高德未找到位置' }}</div>
            <div v-if="item.tier || item.rating || item.masked_price">
              <span v-if="item.tier">美团{{ item.tier }}</span>
              <span v-if="item.rating">美团评分 {{ item.rating }}</span>
              <span v-if="item.masked_price">{{ item.masked_price }}（脱敏参考）</span>
            </div>
            <div class="ot-hotel-ref-actions">
              <MeituanBookingLink :url="item.url" :hotel-name="item.name" />
              <button v-if="item.poi_id && item.map_name && item.poi_id !== currentHotelId && item.minutes !== null" type="button" class="ot-link" @click="emit('choose',{poi_id:item.poi_id,name:item.map_name},$event)">考虑换这家</button>
            </div>
          </li>
        </ul>
      </template>
    </div>
  </details>
</template>

<style scoped>
.ot-hotel-ref{border:1px solid #dce8ee;border-radius:12px;margin-block:9px 16px;background:#f7fafc;color:#25475e}
.ot-hotel-ref summary{min-height:44px;padding:11px 13px;font-weight:650;cursor:pointer}
.ot-hotel-ref summary small{font-weight:450;color:#4b6778;margin-inline-start:5px}
.ot-hotel-ref-body{padding:0 13px 12px;font-size:13px}
.ot-hotel-ref-body p{margin:4px 0 7px;overflow-wrap:anywhere}
.ot-hotel-ref-body button{min-height:36px;color:#245a82}
.ot-hotel-ref-body ul{margin:7px 0 0;padding:0;display:grid;gap:7px;list-style:none}
.ot-hotel-ref-body li{border:1px solid #dce8ee;background:white;border-radius:9px;padding:8px 10px;overflow-wrap:anywhere}
.ot-hotel-ref-body li small,.ot-hotel-ref-body li span{margin-inline-start:5px;color:#32617a}
.ot-hotel-ref-body li div{margin-block-start:4px}
.ot-hotel-ref-actions{display:flex;align-items:center;flex-wrap:wrap;gap:12px}
</style>
