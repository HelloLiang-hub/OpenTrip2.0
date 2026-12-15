<template>
  <div class="ot-stop-tools">
    <div class="ot-stop-actions">
      <button v-if="canReplace" class="ot-link" type="button" :disabled="busy" :aria-expanded="panel === 'replace'"
        @click="toggleReplace">更换定位</button>
      <button v-if="location" class="ot-link" type="button" :aria-expanded="panel === 'nearby'"
        @click="toggleNearby">查周边</button>
    </div>
    <div v-if="panel === 'replace'" class="ot-stop-tool-panel">
      <PlacePicker input-id="map-replacement" :city="city" v-model="query" :disabled="busy"
        :selected-id="selectedPlace?.id" initial-open @update:model-value="clearSelection" @select="chooseReplacement" />
      <div v-if="selectedPlace" class="ot-stop-confirm">
        <div><strong>{{ selectedPlace.name }}</strong><small v-if="selectedPlace.address">{{ selectedPlace.address }}</small></div>
        <button class="ot-lite" type="button" :disabled="busy" @click="confirmReplacement">{{ busy ? '正在保存…' : '确认更换定位' }}</button>
      </div>
      <p v-if="replacementFailed" role="alert">暂时无法更换定位，可重试或改选地点。</p>
    </div>
    <div v-if="panel === 'nearby' && location" class="ot-stop-tool-panel">
      <div class="ot-nearby-tabs" aria-label="周边类别">
        <button v-for="category in categories" :key="category.key" class="ot-link" type="button"
          :aria-pressed="kind === category.key" @click="load(category.key)">{{ category.label }}</button>
      </div>
      <p v-if="loading || error || !items.length" role="status">{{ loading ? '正在查找…' : error || '附近暂无结果。' }}</p>
      <ul v-else class="ot-nearby-results" aria-label="周边地点">
        <li v-for="item in items" :key="item.id" :class="{ 'is-highlighted': nearbySelection === item.id }">
          <button v-if="canLocateNearby && hasNearbyPosition(item)" class="ot-nearby-place" type="button"
            :aria-label="'在地图上查看 ' + item.name" :aria-pressed="nearbySelection === item.id"
            @click="emit('focus-nearby', item.id)">{{ item.name }}</button>
          <span v-else class="ot-nearby-place-name">{{ item.name }}</span>
          <small v-if="item.distance_m != null">{{ item.distance_m }} 米</small>
          <a v-if="item.location && amapDirections(location, item.location, 'walking')"
            :href="amapDirections(location, item.location, 'walking')" :aria-label="'在高德中查看 ' + item.name"
            class="ot-nearby-external" target="_blank" rel="noopener noreferrer">↗</a>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import PlacePicker from '@/components/PlacePicker.vue'
import { amapDirections } from '@/content/amapDirections'
import { hasNearbyPosition, type NearbyResults } from '@/content/nearbyMarkers'
import { getNearbyPlaces } from '@/services/api'
import type { Location, MapPlace, NearbyKind } from '@/types'

const props = defineProps<{ city: string; name: string; location?: Location; canReplace: boolean; busy: boolean; nearbyDefault: NearbyKind; canLocateNearby: boolean; nearbySelection: string | null; saveReplacement: (place: MapPlace) => Promise<boolean> }>()
const emit = defineEmits<{ 'nearby-results': [NearbyResults | null]; 'focus-nearby': [string] }>()
const categories: {key: NearbyKind; label: string}[] = [
  {key: 'transit', label: '公交地铁'}, {key: 'parking', label: '停车场'}, {key: 'food', label: '餐饮'},
]
const query = ref('')
const selectedPlace = ref<MapPlace>()
const replacementFailed = ref(false)
const panel = ref<'replace' | 'nearby' | null>(null)
const kind = ref<NearbyKind>(props.nearbyDefault)
const items = ref<MapPlace[]>([])
const loading = ref(false)
const error = ref('')
let controller: AbortController | undefined
function clearNearby() {
  controller?.abort()
  controller = undefined
  loading.value = false
  emit('nearby-results', null)
}
function toggleReplace() {
  clearNearby()
  panel.value = panel.value === 'replace' ? null : 'replace'
  clearSelection()
  if (panel.value === 'replace') query.value = props.name.slice(0, 80)
}
function clearSelection() {
  selectedPlace.value = undefined
  replacementFailed.value = false
}

function chooseReplacement(place: MapPlace) {
  selectedPlace.value = place
  query.value = place.name
  replacementFailed.value = false
}

// 点选只预览；明确确认后才写入路书，失败保留候选方便重试。
async function confirmReplacement() {
  if (!selectedPlace.value || props.busy || panel.value !== 'replace') return
  replacementFailed.value = false
  if (await props.saveReplacement(selectedPlace.value)) {
    panel.value = null
    clearSelection()
  } else {
    replacementFailed.value = true
  }
}
function toggleNearby() {
  if (panel.value === 'nearby') { clearNearby(); panel.value = null; return }
  panel.value = 'nearby'
  void load(props.nearbyDefault)
}
async function load(category: NearbyKind) {
  if (!props.location || (kind.value === category && loading.value && !controller?.signal.aborted)) return
  controller?.abort()
  const request = controller = new AbortController()
  kind.value = category
  emit('nearby-results', null)
  items.value = []
  loading.value = true
  error.value = ''
  try {
    const found = await getNearbyPlaces(props.city, props.location, category, request.signal)
    if (!request.signal.aborted && panel.value === 'nearby') {
      items.value = found
      emit('nearby-results', {kind: category, items: found.filter(hasNearbyPosition)})
    }
  } catch (e) {
    if (!request.signal.aborted) error.value = (e as Error).message
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}
onBeforeUnmount(() => controller?.abort())
</script>
