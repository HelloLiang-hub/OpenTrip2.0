import type { KnowledgeGraphData, TripPlan } from '@/types'

// Older history plans may not have saved graph_data. Build only relationships already in the itinerary.
export function fromItinerary(plan: TripPlan): KnowledgeGraphData {
  const graph: KnowledgeGraphData = {nodes:[], edges:[], categories: [
    {name:'城市'},{name:'日程'},{name:'景点'},{name:'酒店'},{name:'餐饮'},{name:'天气'},{name:'预算'},{name:'建议'},
  ]}
  function node(id: string, name: string, category: number, value?: string) {
    if (!graph.nodes.some(item => item.id === id)) graph.nodes.push({id,name,category,value,symbolSize:[70,45,35,35,25,28,40,30][category] ?? 35})
    return id
  }
  function edge(source: string, target: string, label: string) { graph.edges.push({source,target,label}) }
  const cityId = (city: string) => node('city:' + city, city, 0)
  plan.days.forEach((day,i) => {
    const city = cityId(day.city || plan.city)
    const today = node('day:' + i, '第 '+(i+1)+' 天', 1, day.date)
    edge(city,today,'行程')
    day.attractions.forEach((spot,j) => {
      const id = node('spot:'+ i + ':' + j, spot.name, 2, spot.address)
      edge(today,id,'游览')
      if(j) edge('spot:'+i+':'+(j-1),id,'下一站')
    })
    if(day.hotel) edge(today,node('hotel:'+(day.city||plan.city)+':'+day.hotel.name,day.hotel.name,3),'住宿')
    day.meals.forEach((meal,j) => edge(today,node('meal:'+i+':'+j,meal.name,4),'餐饮'))
    ;[day.start_anchor,day.end_anchor].forEach((place,j) => {
      if (day.custom_anchors && place) edge(today,node('anchor:'+place.poi_id,place.name,2),j?'终点':'起点')
    })
    plan.weather_info.filter(w => w.date === day.date && (!w.city || w.city === (day.city || plan.city)))
      .forEach((w,j) => edge(today,node('weather:'+i+':'+j,w.day_weather || w.night_weather,5),'天气'))
  })
  if(plan.budget) edge(cityId(plan.city),node('budget','预估预算',6,`¥${plan.budget.total}`),'预算')
  if(plan.overall_suggestions) edge(cityId(plan.city),node('tips','旅行建议',7,plan.overall_suggestions),'建议')
  return graph
}
