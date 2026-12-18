import axios from 'axios'
import { club } from '@/services/club'
import type {
  BackendRuntimeSettings,
  DayPlan,
  Location,
  MapPlace,
  NearbyKind,
  RuntimeSettings,
  TripFormData,
  TripHistoryItem,
  TripPlan,
  TripPlanResponse,
  TripTaskEvent,
} from '@/types'
import { i18n } from '@/i18n'
import { appStorageKeys } from '@/content/appStorage'

const ENV_API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''
const ENV_AMAP_WEB_JS_KEY = import.meta.env.VITE_AMAP_WEB_JS_KEY ?? ''
const RUNTIME_API_BASE_STORAGE_KEY = appStorageKeys.apiBase
const RUNTIME_AMAP_WEB_JS_KEY_STORAGE_KEY = appStorageKeys.mapKey
const RUNTIME_GOOGLE_MAPS_API_KEY_STORAGE_KEY = appStorageKeys.googleKey
const DEFAULT_RUNTIME_BACKEND_SETTINGS: BackendRuntimeSettings = {
  vite_amap_web_key: '',
  vite_amap_web_js_key: '',
  google_maps_api_key: '',
  google_maps_proxy: '',
  xhs_cookie: '',
  tavily_api_key: '',
  openai_api_key: '',
  openai_base_url: '',
  openai_model: '',
}

export const RUNTIME_SETTINGS_UPDATED_EVENT = 'opentrip:runtime-settings-updated'
const t = i18n.global.t

const normalizeBaseUrl = (value: string | null | undefined): string => {
  const text = String(value ?? '').trim()
  return text.replace(/\/+$/, '')
}

const normalizeText = (value: unknown): string => String(value ?? '').trim()

const resolveDefaultApiBaseUrl = (): string => {
  const fromEnv = normalizeBaseUrl(ENV_API_BASE_URL)
  if (fromEnv) return fromEnv
  // 同源部署（Docker / 云端）：API 与前端在同一 origin 下
  if (typeof window !== 'undefined' && window.location) {
    return normalizeBaseUrl(window.location.origin) || ''
  }
  // 仅本地开发 fallback
  return 'http://localhost:8000'
}

const DEFAULT_API_BASE_URL = resolveDefaultApiBaseUrl()
const DEFAULT_AMAP_WEB_JS_KEY = normalizeText(ENV_AMAP_WEB_JS_KEY)

interface SubmitTripPlanResponse {
  task_id: string
  plan_id: string
  status: 'processing' | 'completed' | 'failed'
  ws_url: string
  message?: string
}

interface GenerateTripPlanOptions {
  onTaskCreated?: (task: SubmitTripPlanResponse) => void
  onTaskEvent?: (event: TripTaskEvent) => void
}

interface RuntimeSettingsApiResponse {
  success: boolean
  message?: string
  data?: Partial<BackendRuntimeSettings>
}

interface TripHistoryResponse {
  items?: TripHistoryItem[]
}

export const getRuntimeApiBaseUrl = (): string => {
  if (club.enabled && typeof window!=='undefined') return window.location.origin
  if (typeof window === 'undefined') {
    return DEFAULT_API_BASE_URL
  }
  const saved = normalizeBaseUrl(window.localStorage.getItem(RUNTIME_API_BASE_STORAGE_KEY))
  return saved || DEFAULT_API_BASE_URL
}

export const setRuntimeApiBaseUrl = (value: string): string => {
  const normalized = normalizeBaseUrl(value) || DEFAULT_API_BASE_URL
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(RUNTIME_API_BASE_STORAGE_KEY, normalized)
  }
  return normalized
}

export const getRuntimeMapJsKey = (): string => {
  if (typeof window === 'undefined') {
    return DEFAULT_AMAP_WEB_JS_KEY
  }
  const saved = normalizeText(window.localStorage.getItem(RUNTIME_AMAP_WEB_JS_KEY_STORAGE_KEY))
  return saved || DEFAULT_AMAP_WEB_JS_KEY
}

export const setRuntimeMapJsKey = (value: string): string => {
  const normalized = normalizeText(value)
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(RUNTIME_AMAP_WEB_JS_KEY_STORAGE_KEY, normalized)
  }
  return normalized
}

export const getRuntimeGoogleMapsApiKey = (): string => {
  if (typeof window === 'undefined') return ''
  return normalizeText(window.localStorage.getItem(RUNTIME_GOOGLE_MAPS_API_KEY_STORAGE_KEY))
}

export const setRuntimeGoogleMapsApiKey = (value: string): string => {
  const normalized = normalizeText(value)
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(RUNTIME_GOOGLE_MAPS_API_KEY_STORAGE_KEY, normalized)
  }
  return normalized
}

const getWsBaseUrl = (): string => getRuntimeApiBaseUrl().replace(/^http/i, 'ws').replace(/\/+$/, '')

// ========== 用户记忆：本地生成并持久化匿名 user_id ==========
const USER_ID_STORAGE_KEY = appStorageKeys.userId

export const getOrCreateUserId = (): string => {
  if (typeof window === 'undefined') return ''
  let uid = window.localStorage.getItem(USER_ID_STORAGE_KEY)
  if (!uid) {
    const cryptoObj = window.crypto as Crypto | undefined
    uid =
      cryptoObj && typeof cryptoObj.randomUUID === 'function'
        ? cryptoObj.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2)}`
    window.localStorage.setItem(USER_ID_STORAGE_KEY, uid)
  }
  return uid
}

const normalizeBackendRuntimeSettings = (
  data?: Partial<BackendRuntimeSettings>
): BackendRuntimeSettings => ({
  travel_research_source: normalizeText(data?.travel_research_source),
  vite_amap_web_key: normalizeText(data?.vite_amap_web_key ?? DEFAULT_RUNTIME_BACKEND_SETTINGS.vite_amap_web_key),
  vite_amap_web_js_key: normalizeText(
    data?.vite_amap_web_js_key ?? DEFAULT_RUNTIME_BACKEND_SETTINGS.vite_amap_web_js_key
  ),
  google_maps_api_key: normalizeText(
    data?.google_maps_api_key ?? DEFAULT_RUNTIME_BACKEND_SETTINGS.google_maps_api_key
  ),
  google_maps_proxy: normalizeText(
    data?.google_maps_proxy ?? DEFAULT_RUNTIME_BACKEND_SETTINGS.google_maps_proxy
  ),
  xhs_cookie: normalizeText(data?.xhs_cookie ?? DEFAULT_RUNTIME_BACKEND_SETTINGS.xhs_cookie),
  tavily_api_key: normalizeText(data?.tavily_api_key ?? DEFAULT_RUNTIME_BACKEND_SETTINGS.tavily_api_key),
  openai_api_key: normalizeText(data?.openai_api_key ?? DEFAULT_RUNTIME_BACKEND_SETTINGS.openai_api_key),
  openai_base_url:
    normalizeText(data?.openai_base_url ?? DEFAULT_RUNTIME_BACKEND_SETTINGS.openai_base_url) ||
    DEFAULT_RUNTIME_BACKEND_SETTINGS.openai_base_url,
  openai_model:
    normalizeText(data?.openai_model ?? DEFAULT_RUNTIME_BACKEND_SETTINGS.openai_model) ||
    DEFAULT_RUNTIME_BACKEND_SETTINGS.openai_model,
})

const emitRuntimeSettingsUpdated = () => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new CustomEvent(RUNTIME_SETTINGS_UPDATED_EVENT))
}

const apiClient = axios.create({
  timeout: 0, // 无超时限制，等待后端返回结果
  headers: {
    'Content-Type': 'application/json'
  }
})

// 请求拦截器
apiClient.interceptors.request.use(
  (config) => {
    config.baseURL = getRuntimeApiBaseUrl()
    if (import.meta.env.DEV) {
      console.log('发送请求:', config.method?.toUpperCase(), config.url)
    }
    return config
  },
  (error) => {
    console.error('请求错误:', error)
    return Promise.reject(error)
  }
)

// 响应拦截器
apiClient.interceptors.response.use(
  (response) => {
    if (import.meta.env.DEV) {
      console.log('收到响应:', response.status, response.config.url)
    }
    return response
  },
  (error) => {
    if (club.enabled && error.response?.status===401 && location.pathname!=='/login') location.assign('/login')
    console.error('响应错误:', error.response?.status, error.message)
    return Promise.reject(error)
  }
)

export type HotelReferenceReport = {
  city:string; area:string; check_in:string; check_out:string; preference:string; cached:boolean
  items:{poi_id:string|null;name:string;map_name:string|null;address:string;meituan_address:string;tier:string;rating:string;masked_price:string;
    minutes:number|null;url:string;matches_preference:boolean}[]
}

export async function hotelReferenceEnabled(): Promise<boolean> {
  const {data}=await apiClient.get<{enabled:boolean}>('/api/trip/capabilities/local-hotel-reference')
  return data.enabled===true
}

export async function loadHotelReference(id:string, dayIndex:number): Promise<HotelReferenceReport> {
  try {
    const {data}=await apiClient.post<HotelReferenceReport>('/api/trip/status/'+encodeURIComponent(id)+'/hotel-reference/'+dayIndex,{}, {timeout:148000})
    return data
  } catch (e:unknown) {
    if (axios.isAxiosError(e) && typeof e.response?.data?.detail==='string') throw new Error(e.response.data.detail)
    throw new Error('暂时无法查询住宿参考，原行程未改动。')
  }
}

// 只取天气预报，不修改已保存的路书。
export async function refreshTripWeather(id: string): Promise<import('@/types').WeatherInfo[]> {
  const {data} = await apiClient.get<{weather_info: import('@/types').WeatherInfo[]}>(
    '/api/trip/status/'+encodeURIComponent(id)+'/weather', {timeout: 50000})
  return data.weather_info
}

export async function recheckSavedDayMap(planId: string, dayIndex: number, stopIndex?: number, poiId?: string, expected?: {name: string; address: string}): Promise<DayPlan> {
  try {
    const response = await apiClient.post<{day: DayPlan}>(`/api/trip/status/${encodeURIComponent(planId)}/map/${dayIndex}`, poiId ? expected : undefined, { timeout: 65000, params: {stop_index: stopIndex, poi_id: poiId} })
    if (!response.data?.day) throw new Error('没有收到路线核验结果。')
    return response.data.day
  } catch (error: any) {
    throw new Error(error.response?.data?.detail || error.message || '暂时无法核验路线。')
  }
}

export async function saveTripAnchors(planId: string, dayIndex: number, body: {
  mode: 'hotel' | 'custom' | 'default'; hotel_id?: string; start_id?: string; end_id?: string;
  same_city: boolean; expected: Record<number,string[][]>
}) {
  try {
    return (await apiClient.put<{days: {index: number; day: DayPlan}[]; budget?: TripPlan['budget']}>(
      `/api/trip/status/${encodeURIComponent(planId)}/anchors/${dayIndex}`, body, {timeout: 90000})).data
  } catch (error: any) {
    const detail = error.response?.data?.detail
    throw new Error(typeof detail === 'string' ? detail : '暂时无法保存起终点。')
  }
}

export type TripTextPatch = {
  notes?: {before: string; text: string}
  spots: {index: number; name: string; address: string; before: string; text: string}[]
}

export async function updateTripText(planId: string, day: number, patch: TripTextPatch) {
  try {
    await apiClient.patch('/api/trip/status/' + encodeURIComponent(planId) + '/text/' + day, patch)
  } catch (error: any) {
    const detail = error.response?.data?.detail
    throw new Error(typeof detail === 'string' ? detail : '暂时无法保存，草稿已保留。')
  }
}

async function mapPlaceList(path: string, params: object, signal?: AbortSignal): Promise<MapPlace[]> {
  try {
    const response = await apiClient.get<{items: MapPlace[]}>(path, {params, signal, timeout: 16000})
    return response.data.items || []
  } catch (error: any) {
    throw new Error(error.response?.data?.detail || '暂时无法查询高德地点。')
  }
}

export const suggestMapPlaces = (city: string, q: string, hotel: boolean, signal?: AbortSignal, arrival?: boolean, cityAdcode?: string) =>
  mapPlaceList('/api/map/places/suggest', {city, q, hotel, arrival, city_adcode: cityAdcode}, signal)
export const getNearbyPlaces = (city: string, location: Location, kind: NearbyKind, signal?: AbortSignal) =>
  mapPlaceList('/api/map/places/nearby', {city, ...location, kind}, signal)

export async function getBackendRuntimeSettings(): Promise<BackendRuntimeSettings> {
  try {
    const response = await apiClient.get<RuntimeSettingsApiResponse>('/api/settings')
    return normalizeBackendRuntimeSettings(response.data?.data)
  } catch (error: any) {
    console.error('读取运行时配置失败:', error)
    throw new Error(error.response?.data?.detail || error.message || '读取配置失败')
  }
}

export async function updateBackendRuntimeSettings(
  updates: Partial<BackendRuntimeSettings>
): Promise<BackendRuntimeSettings> {
  try {
    const response = await apiClient.put<RuntimeSettingsApiResponse>('/api/settings', updates)
    return normalizeBackendRuntimeSettings(response.data?.data)
  } catch (error: any) {
    console.error('保存运行时配置失败:', error.response?.status)
    throw new Error(error.response?.data?.detail || error.message || '保存配置失败')
  }
}

export async function getMapDisplaySettings(): Promise<Partial<BackendRuntimeSettings>> {
  if (!club.enabled) return getBackendRuntimeSettings()
  return (await apiClient.get<RuntimeSettingsApiResponse>('/api/settings/public')).data.data || {}
}

export async function getRuntimeSettings(): Promise<RuntimeSettings> {
  const backend = await getBackendRuntimeSettings()
  const apiBaseUrl = getRuntimeApiBaseUrl()
  const mapJsKey = getRuntimeMapJsKey() || backend.vite_amap_web_js_key

  // 同步 Google Maps API Key 到 localStorage 供前端地图组件读取
  if (backend.google_maps_api_key) {
    setRuntimeGoogleMapsApiKey(backend.google_maps_api_key)
  }

  return {
    api_base_url: apiBaseUrl,
    ...backend,
    vite_amap_web_js_key: mapJsKey,
  }
}

export async function saveRuntimeSettings(settings: RuntimeSettings): Promise<RuntimeSettings> {
  const previousApiBaseUrl = getRuntimeApiBaseUrl()
  const targetApiBaseUrl = normalizeBaseUrl(settings.api_base_url) || previousApiBaseUrl
  const updates: Partial<BackendRuntimeSettings> = {
    vite_amap_web_key: settings.vite_amap_web_key,
    vite_amap_web_js_key: settings.vite_amap_web_js_key,
    google_maps_api_key: settings.google_maps_api_key,
    google_maps_proxy: settings.google_maps_proxy,
    xhs_cookie: settings.xhs_cookie,
    openai_api_key: settings.openai_api_key,
    openai_base_url: settings.openai_base_url,
    openai_model: settings.openai_model,
  }
  setRuntimeApiBaseUrl(targetApiBaseUrl)

  let backend: BackendRuntimeSettings
  try {
    backend = await updateBackendRuntimeSettings(updates)
  } catch (error) {
    setRuntimeApiBaseUrl(previousApiBaseUrl)
    throw error
  }

  const apiBaseUrl = setRuntimeApiBaseUrl(targetApiBaseUrl)
  const mapJsKey = setRuntimeMapJsKey(settings.vite_amap_web_js_key || backend.vite_amap_web_js_key)
  setRuntimeGoogleMapsApiKey(settings.google_maps_api_key || backend.google_maps_api_key)

  emitRuntimeSettingsUpdated()

  return {
    api_base_url: apiBaseUrl,
    ...backend,
    vite_amap_web_js_key: mapJsKey || backend.vite_amap_web_js_key,
  }
}

/**
 * 提交旅行规划任务（立即返回 task_id）
 */
export async function submitTripPlan(formData: TripFormData): Promise<SubmitTripPlanResponse> {
  try {
    const payload = { ...formData, user_id: getOrCreateUserId() }
    const requestId=window.crypto?.randomUUID?.() || Date.now().toString(36)+'-'+Math.random().toString(36).slice(2)
    const response = await apiClient.post('/api/trip/plan', payload,{headers:{'Idempotency-Key':requestId}})
    return response.data
  } catch (error: any) {
    console.error('提交旅行计划失败:', error)
    throw new Error(error.response?.data?.detail || error.message || t('api.submitTripPlanFailed'))
  }
}

/**
 * 轮询任务状态
 */
export async function pollTaskStatus(taskId: string): Promise<any> {
  try {
    const response = await apiClient.get(`/api/trip/status/${taskId}`)
    return response.data
  } catch (error: any) {
    console.error('查询任务状态失败:', error)
    throw new Error(error.response?.data?.detail || error.message || t('api.queryTaskStatusFailed'))
  }
}

export async function getTripHistory(limit = 8): Promise<TripHistoryItem[]> {
  try {
    const response = await apiClient.get<TripHistoryResponse>('/api/trip/history', {
      params: { limit },
    })
    return Array.isArray(response.data?.items) ? response.data.items : []
  } catch (error: any) {
    console.error('查询历史计划失败:', error)
    throw new Error(error.response?.data?.detail || error.message || t('api.queryTaskStatusFailed'))
  }
}

const resolveTaskWsUrl = (wsUrl: string): string =>
  wsUrl.startsWith('ws://') || wsUrl.startsWith('wss://') ? wsUrl : `${getWsBaseUrl()}${wsUrl}`

function subscribeTripTask(
  wsUrl: string,
  options?: GenerateTripPlanOptions
): Promise<TripPlanResponse> {
  return new Promise((resolve, reject) => {
    let settled = false
    const socket = new WebSocket(wsUrl)

    const safeResolve = (value: TripPlanResponse) => {
      if (settled) return
      settled = true
      socket.close()
      resolve(value)
    }

    const safeReject = (error: unknown) => {
      if (settled) return
      settled = true
      socket.close()
      reject(error)
    }

    socket.onmessage = (ev) => {
      try {
        const event = JSON.parse(ev.data) as TripTaskEvent
        options?.onTaskEvent?.(event)

        if (event.status === 'completed') {
          if (!event.result) {
            safeReject(new Error(t('api.generateTripPlanFailed')))
            return
          }
          safeResolve(event.result)
          return
        }

        if (event.status === 'failed') {
          safeReject(new Error(event.error || event.message || t('api.generateTripPlanFailed')))
        }
      } catch (err) {
        safeReject(err)
      }
    }

    let recovering = false
    // 断线只轮询原任务，绝不再次发起完整规划。
    const recover = async () => {
      if (settled || recovering) return
      recovering = true
      socket.close()
      const taskId = wsUrl.split('/').at(-1) || ''
      let failures = 0
      for (let n = 0; n < 180 && !settled; n++) {
        try {
          const status = await pollTaskStatus(taskId)
          if (status?.status === 'completed' && status.result) {
            safeResolve(status.result as TripPlanResponse)
            return
          }
          if (status?.status === 'failed') {
            safeReject(new Error(status.error || t('api.generateTripPlanFailed')))
            return
          }
          if (status?.status === 'processing') {
            const detail = status as typeof status & { stage?: TripTaskEvent['stage']; progress?: number; progress_text?: string }
            options?.onTaskEvent?.({ task_id: taskId, plan_id: taskId, stage: detail.stage || 'initializing',
              status: 'processing', progress: detail.progress || 0, message: detail.progress_text || '正在恢复进度…' })
          }
          failures = 0
        } catch {
          if (++failures >= 5) break
        }
        await new Promise(r => window.setTimeout(r,2500))
      }
      safeReject(new Error('暂时无法恢复进度。刷新页面可继续查看同一任务，无需重新提交。'))
    }
    socket.onerror = () => { void recover() }
    socket.onclose = () => { void recover() }
  })
}

/**
 * 生成旅行计划
 */
export async function generateTripPlan(
  formData: TripFormData,
  options?: GenerateTripPlanOptions
): Promise<TripPlanResponse> {
  const task = await submitTripPlan(formData)
  options?.onTaskCreated?.(task)
  if (task.status !== 'processing') return resumeTripPlan(task.task_id,options)
  return subscribeTripTask(resolveTaskWsUrl(task.ws_url), options)
}

/**
 * 重新挂接一个已提交的任务。
 * 页面刷新、WebSocket 断线或代理空闲超时后，后端任务可能仍在继续执行。
 */
export async function resumeTripPlan(
  taskId: string,
  options?: GenerateTripPlanOptions
): Promise<TripPlanResponse> {
  const status = await pollTaskStatus(taskId)

  if (status?.status === 'completed' && status.result) {
    return status.result as TripPlanResponse
  }
  if (status?.status === 'failed') {
    throw new Error(status.error || t('api.generateTripPlanFailed'))
  }

  return subscribeTripTask(resolveTaskWsUrl(`/api/trip/ws/${taskId}`), options)
}

/**
 * 健康检查
 */
export async function healthCheck(): Promise<any> {
  try {
    const response = await apiClient.get('/health')
    return response.data
  } catch (error: any) {
    console.error('健康检查失败:', error)
    throw new Error(error.message || t('api.healthCheckFailed'))
  }
}

// ========== 用户偏好记忆管理 ==========
export interface UserMemoryItem {
  memory_id: string
  content: string
  source: string
  weight: number
  create_time: number
  last_access_time: number
}

export async function listUserMemory(userId: string): Promise<UserMemoryItem[]> {
  const response = await apiClient.get('/api/memory/list', { params: { user_id: userId } })
  return response.data?.data ?? []
}

export async function addExplicitMemory(userId: string, content: string) {
  const response = await apiClient.post('/api/memory/add-explicit', null, {
    params: { user_id: userId, content },
  })
  return response.data
}

export async function clearUserMemory(userId: string) {
  const response = await apiClient.delete('/api/memory/clear', { params: { user_id: userId } })
  return response.data
}

export async function deleteMemoryItem(userId: string, memoryId: string) {
  const response = await apiClient.delete('/api/memory/item', {
    params: { user_id: userId, memory_id: memoryId },
  })
  return response.data
}

export default apiClient



export type DayEditAction = 'replace' | 'up' | 'down' | 'lock'
export interface DayEditPreview {
  token: string
  day: import('@/types').DayPlan
  minutes_change: number | null
  before: string[]
  after: string[]
}
function editError(e: unknown): never {
  if (axios.isAxiosError(e)) {
    const detail = e.response?.data?.detail
    throw new Error(typeof detail === 'string' ? detail : '暂时不能修改这份行程，请稍后重试。')
  }
  throw e
}
export async function getDayEditCandidates(id: string, day: number, index: number): Promise<import('@/types').MapPlace[]> {
  try { return (await apiClient.get('/api/trip/status/'+encodeURIComponent(id)+'/edit/'+day+'/candidates',{params:{index}})).data.items } catch (e) { return editError(e) }
}
export async function previewDayEdit(id: string, day: number, edit: {index:number;revision:number;action:DayEditAction;poi_id?:string}): Promise<DayEditPreview> {
  try { return (await apiClient.post('/api/trip/status/'+encodeURIComponent(id)+'/edit/'+day+'/preview',edit)).data } catch (e) { return editError(e) }
}
export async function saveDayEdit(id: string, token: string): Promise<TripPlanResponse> {
  try { return (await apiClient.post('/api/trip/status/'+encodeURIComponent(id)+'/edit/commit',{token})).data } catch (e) { return editError(e) }
}
export async function undoDayEdit(id: string, revision: number): Promise<TripPlanResponse> {
  try { return (await apiClient.post('/api/trip/status/'+encodeURIComponent(id)+'/edit/undo',null,{params:{revision}})).data } catch (e) { return editError(e) }
}
