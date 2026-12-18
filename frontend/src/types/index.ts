// 类型定义

export type ArrivalPeriod = 'morning' | 'afternoon' | 'evening'
export type ArrivalOnward = 'hotel_first' | 'direct'
export interface ArrivalArrangement {
  poi_id?: string
  time?: string
  period?: ArrivalPeriod
  onward?: ArrivalOnward
  use_as_stay?: boolean
}

export interface CityStay {
  city: string
  days: number
  map_city?: string
  city_adcode?: string
  arrival?: ArrivalArrangement
  arrival_station?: string
  arrival_time?: string
  booked_hotel?: string
  booked_hotel_poi_id?: string
}

export interface Location {
  longitude: number
  latitude: number
}

export interface MapPlace {
  id: string
  name: string
  address: string
  category?: string
  typecode?: string
  stay_candidate?: boolean
  location?: Location | null
  distance_m?: number | null
  avg_spend_cny?: number | null
  rating?: string
}

export type NearbyKind = 'transit' | 'parking' | 'food'

export type MapIssue = 'missing_key' | 'key_rejected' | 'rate_limited' | 'provider_unavailable' |
  'quota_exhausted' | 'queue_timeout' | 'budget_exhausted' | 'not_found' | 'missing_endpoint' | 'no_route' | 'same_point'

export interface AmapAttractionPhoto { url: string; city: string; place_name: string }

export interface Attraction {
  locked?: boolean
  name: string
  address: string
  location: Location
  visit_duration: number
  description: string
  category?: string
  dining?: {
    meal: '午餐' | '晚餐'
    cuisine: string
    signature_dishes: string[]
    list_year?: number | null
    list_url?: string | null
    list_name_only?: boolean
  } | null
  rating?: number
  image_url?: string
  amap_photo?: AmapAttractionPhoto | null
  amap_photos?: AmapAttractionPhoto[]
  ticket_price?: number
  location_verified?: boolean | null
  location_match?: 'exact' | 'provider_first' | 'manual' | null
  location_issue?: MapIssue | null
  poi_id?: string | null
  amap_poi_name?: string | null
  start_time?: string | null
  reservation_required?: boolean
  reservation_tips?: string
}

export interface Meal {
  type: 'breakfast' | 'lunch' | 'dinner' | 'snack'
  name: string
  address?: string
  location?: Location
  description?: string
  estimated_cost?: number
}

export interface Hotel {
  poi_id?: string | null
  avg_spend_cny?: number | null
  source?: string
  source_url?: string | null
  name: string
  address: string
  location?: Location
  price_range: string
  rating: string
  distance: string
  type: string
  estimated_cost?: number
}

export interface Budget {
  total_attractions: number
  total_hotels: number
  total_meals: number
  total_transportation: number
  total_inter_city_transport?: number
  total: number
}

export interface RouteLeg {
  origin: string
  destination: string
  mode: 'walking' | 'driving' | 'transit'
  requested_mode?: 'transit' | 'walking' | 'driving' | null
  taxi_reason?: 'faster' | 'transit_unavailable' | null
  transit_duration_s?: number | null
  transit_departure_at?: string | null
  taxi_estimate_cny?: number | null
  issue?: MapIssue | null
  status: 'verified' | 'unavailable'
  distance_m?: number | null
  duration_s?: number | null
  path: [number, number][]
  steps: { label: string; departure: string; arrival: string; duration_s?: number | null }[]
  schedule_conflict: boolean
}

export interface DayAnchor { poi_id: string; name: string; address: string; location: Location }

export interface DayPlan {
  map_city?: string
  city_adcode?: string
  planning_issues?: string[]
  parking_hint?: { name: string; address: string; near: string; poi_id: string }
  food_hints?: { name: string; address: string; near: string; poi_id: string; meal: string; anchor_poi_id?: string; cuisine?: string; signature_dishes?: string[] }[]
  date: string
  day_index: number
  city?: string
  is_transfer_day?: boolean
  transfer_info?: string
  description: string
  transportation: string
  accommodation: string
  hotel?: Hotel | null
  hotel_status?: string
  hotel_alternatives?: Hotel[]
  hotel_reason?: string | null
  custom_anchors?: boolean
  arrival_onward?: ArrivalOnward | null
  arrival_time?: string | null
  arrival_period?: ArrivalPeriod | null
  start_anchor?: DayAnchor | null
  end_anchor?: DayAnchor | null
  route_legs?: RouteLeg[]
  attractions: Attraction[]
  meals: Meal[]
}

export interface WeatherInfo {
  date: string
  city?: string
  day_weather: string
  night_weather: string
  day_temp: number
  night_temp: number
  wind_direction: string
  wind_power: string
  provider?: 'amap' | 'qweather' | null
  attributions?: string[]
  fetched_at?: string | null
  precipitation_probability?: number | null
  uv_index?: number | null
}

export interface TripPlan {
  revision?: number
  can_undo_edit?: boolean
  agent_changes?: string[]
  city: string
  cities?: string[]
  start_date: string
  end_date: string
  days: DayPlan[]
  weather_info: WeatherInfo[]
  overall_suggestions: string
  budget?: Budget
}

export interface TripFormData {
  required_stops?: { name: string; day?: number; time?: string }[]
  no_driving?: boolean
  city: string
  cities?: CityStay[]
  start_date: string
  end_date: string
  travel_days: number
  transportation: string
  accommodation: string
  preferences: string[]
  free_text_input: string
  language?: string
  user_id?: string
}

export interface TripPlanResponse {
  success: boolean
  message: string
  plan_id?: string
  data?: TripPlan
  graph_data?: KnowledgeGraphData
}

export interface TripHistoryItem {
  plan_id: string
  task_id: string
  city: string
  start_date: string
  end_date: string
  travel_days: number
  updated_at: string
  overall_suggestions?: string
}

export type TripTaskStatus = 'processing' | 'completed' | 'failed'

export type TripTaskStage =
  | 'queued'
  | 'submitted'
  | 'initializing'
  | 'attraction_search'
  | 'weather_search'
  | 'hotel_search'
  | 'planning'
  | 'routing'
  | 'repair'
  | 'finalizing'
  | 'graph_building'
  | 'completed'
  | 'failed'

export interface TripProgressCity {
  name: string
  index: number
  total: number
  booked_hotel: boolean
  research_source?: 'xiaohongshu' | 'tavily'
}

export interface TripTaskEvent {
  task_id: string
  plan_id: string
  status: TripTaskStatus
  stage: TripTaskStage
  progress: number
  message: string
  city_progress?: TripProgressCity
  error?: string
  result?: TripPlanResponse
}

export interface BackendRuntimeSettings {
  travel_research_source?: string
  vite_amap_web_key: string
  vite_amap_web_js_key: string
  google_maps_api_key: string
  google_maps_proxy: string
  xhs_cookie: string
  tavily_api_key: string
  openai_api_key: string
  openai_base_url: string
  openai_model: string
}

export interface RuntimeSettings {
  api_base_url: string
  vite_amap_web_key: string
  vite_amap_web_js_key: string
  google_maps_api_key: string
  google_maps_proxy: string
  xhs_cookie: string
  tavily_api_key: string
  openai_api_key: string
  openai_base_url: string
  openai_model: string
}

// ============ 知识图谱类型 ============

export interface GraphNode {
  id: string
  name: string
  category: number
  symbolSize: number
  itemStyle?: { color: string }
  value?: string
}

export interface GraphEdge {
  source: string
  target: string
  label?: string
}

export interface GraphCategory {
  name: string
}

export interface KnowledgeGraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
  categories: GraphCategory[]
}

// ============ AI 行程问答类型 ============

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface TripChatRequest {
  message: string
  trip_plan: object
  history: ChatMessage[]
}

export interface TripChatResponse {
  success: boolean
  reply: string
}

export interface DestinationCity {
  name: string
  adcode: string
  province: string
  parent: string
}
