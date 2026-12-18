<template>
  <div class="ot ot-results">
    <a v-if="tripPlan" class="trip-skip" href="#book-views">跳到路书视图</a>
    <OpenTripHeader />
    <main class="ot-main ot-roadbook" :data-view="activeSection">
      <RouterLink to="/" class="ot-back ot-link"><LeftOutlined /> 返回规划</RouterLink>
      <template v-if="tripPlan">
        <header class="ot-result-title" :class="{ 'ot-land-cover': activeSection === 'overview' }">
          <template v-if="activeSection === 'overview'">
            <RoadbookCover />
            <div class="ot-cover-identity">
              <span>{{ tripPlan.start_date?.slice(0,4) }} · 旅行路书</span>
              <span class="ot-land-caption">风景示意</span>
            </div>
          </template>
          <div>
            <h1>{{ tripPlan.cities?.length ? tripPlan.cities.join(' → ') : tripPlan.city }}<span class="ot-title-duration">{{ dayCountText }}路书</span></h1>
            <p class="ot-trip-context"><span class="ot-result-date">{{ tripPlan.start_date }} 至 {{ tripPlan.end_date }}</span><span>{{ tripPlan.days.length }} 天 · {{ stopCount }} 站</span></p>
          </div>
          <div class="ot-result-actions">
            <button class="ot-lite ot-export-trigger" type="button" @click="roadbookExport?.open($event)"><DownloadOutlined /> 导出图片</button>
          </div>
        </header>
        <nav id="book-views" tabindex="-1" ref="tabBar" class="book-nav" :style="{ '--section': tabs.findIndex(tab => tab.key === activeSection) }" aria-label="路书视图">
          <button v-for="tab in tabs" :key="tab.key" type="button" :aria-label="t(tab.label)"
            :aria-pressed="activeSection === tab.key" @click="chooseTab(tab.key)">
            <component :is="tab.icon" />
            <span class="book-long">{{ t(tab.label) }}</span><span class="book-short">{{ tab.short }}</span>
          </button>
        </nav>
        <div v-if="activeSection === 'overview'" class="ot-over wrap">
          <section class="ot-sheet ot-over-main" aria-label="行程安排">
            <div class="book-tools">
              <h2>行程安排</h2>
              <label v-if="tripPlan.days.length > 1" class="book-picker">
                <span aria-hidden="true">{{ overviewDay === null ? '全部日期' : '第 ' + (overviewDay+1) + ' 天' }}</span>
                <DownOutlined />
                <select aria-label="快速跳转到某天" :value="overviewDay ?? -1" @change="jumpDay(Number(($event.target as HTMLSelectElement).value))">
                  <option value="-1">全部日期</option>
                  <option v-for="(day,i) in tripPlan.days" :key="i" :value="i">第 {{ i+1 }} 天 · {{ dateShort(day.date,true) }} {{ day.city }}</option>
                </select>
              </label>
              <button class="ot-primary" type="button" id="overview-map" @click="openMap(overviewDay ?? dayIndex, null, $event)"><EnvironmentOutlined /> 查看地图</button>
            </div>
            <button v-if="planId && tripPlan.can_undo_edit" class="ot-link" type="button"
              :disabled="undoing || activeSpotEdit !== null" @click="undoLastEdit">
              {{ undoing ? '正在撤回…' : '撤回上次修改' }}
            </button>
            <div class="ot-day-tickets">
              <article v-for="(day, index) in tripPlan.days" :key="index" class="ot-x-ticket" :class="{ 'is-open': overviewDay === index }">
                <button :id="'day-toggle-'+index" class="ot-day-ticket" type="button" :aria-expanded="overviewDay === index" :aria-controls="'trip-day-'+index" @click="toggleOverviewDay(index)">
                  <span class="ot-ticket-date">
                    <b><em>DAY</em>{{ String(index+1).padStart(2,'0') }}</b>
                    <time :datetime="day.date">{{ dateShort(day.date,true) }}</time>
                  </span>
                  <span class="ot-ticket-summary">
                    <strong>{{ day.city || tripPlan.city }}<small class="book-count">{{ day.attractions.length }} 站{{ day.is_transfer_day ? " · 换城日" : "" }}</small></strong>
                    <span>{{ day.attractions.map(spot => spot.name).join(' · ') || '尚未安排景点' }}</span>
                    <small v-if="day.is_transfer_day || day.transportation || day.hotel?.name">{{ day.is_transfer_day ? (day.transfer_info || '查看当天转场') : (day.transportation || day.hotel?.name) }}</small>
                  </span>
                  <span class="ot-ticket-arrow" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 20 20" fill="none"><path d="m5 8 5 5 5-5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" /></svg></span>
                </button>
                <div :id="'trip-day-'+index">
                  <Transition name="ot-fold" :css="!jumping">
                    <div v-if="overviewDay === index" class="ot-fold-grid">
                      <div class="ot-fold-inner">
                        <div class="ot-x-ticket-panel">
                          <div class="ot-day-map-row ot-day-actions">
                            <button :id="'overview-map-'+index" class="ot-link ot-map-jump" type="button" @click="openMap(index, null, $event)">
                              查看第 {{ index+1 }} 天地图 <span aria-hidden="true">›</span>
                            </button>
                          </div>
                          <ul v-if="day.planning_issues?.length" class="ot-agent-day-info"><li v-for="item in day.planning_issues" :key="item">{{ item }}</li></ul>
                          <div v-if="day.parking_hint" class="ot-agent-day-info">
                            <p><b>停车参考</b> · {{ day.parking_hint.name }}<span v-if="day.parking_hint.address"> · {{ day.parking_hint.address }}</span></p>
                          </div>
                          <p v-if="day.description" class="ot-day-brief">{{ day.description }}</p>
                          <HotelReference v-if="planId && day.hotel?.source !== 'meituan'" :key="day.date" :plan-id="planId" :day-index="index"
                            :current-hotel-id="day.hotel?.poi_id" @choose="(item,event)=>chooseReferenceHotel(index,item,event)" />
                          <TripStory :day="day" :city="day.city || tripPlan.city" :photos="legacySpotPhoto" :map-link-prefix="'overview-spot-'+index"
                            @map="(target,event)=>openMap(index,target,event)"
                            @hotel="(item,event)=>chooseReferenceHotel(index,item,event)">
                            <template #actions="{ index: spotIndex }">
                              <DayRevision v-if="planId" v-model:active="activeSpotEdit" :day="day" :day-index="index" :spot-index="spotIndex"
                                :plan-id="planId" :revision="tripPlan.revision || 0" @changed="receiveDayRevision" />
                            </template>
                          </TripStory>
                          <button v-if="tripPlan.days.length > 1" type="button" class="book-continue" @click="jumpDay(index + 1 < tripPlan.days.length ? index + 1 : -1)">
                            {{ index + 1 < tripPlan.days.length ? '查看第 ' + (index + 2) + ' 天' : '返回全部日期' }} <ArrowRightOutlined />
                          </button>
                        </div>
                      </div>
                    </div>
                  </Transition>
                </div>
              </article>
              <p v-if="!tripPlan.days.length" class="ot-x-empty-text">暂无行程。</p>
            </div>
          </section>
          <div v-if="tripPlan.agent_changes?.length || bookingReminder || tripPlan.overall_suggestions || planId" class="book-notes">
            <aside v-if="tripPlan.agent_changes?.length" class="ot-over-note"><div class="ot-check"><h3>本次规划已调整</h3><p v-for="change in tripPlan.agent_changes" :key="change">{{ change }}</p></div></aside>
            <aside v-if="bookingReminder" class="ot-over-note">
              <div class="ot-check">
                <span class="ot-warn">预约</span>
                <h3>{{ bookingReminder.spot.name }}</h3>
                <p>{{ bookingReminder.spot.reservation_tips || '请在出发前核对景点开放时间和当天交通安排。' }}</p>
                <button class="ot-link" type="button" @click="openReminder">查看第 {{ bookingReminder.index+1 }} 天 ›</button>
              </div>
            </aside>
            <aside v-if="planId || tripPlan.overall_suggestions" class="ot-over-note">
              <TripNotes :key="planId" :plan-id="planId" :notes="tripPlan.overall_suggestions || ''" @saved="saveNotesLocally" />
            </aside>
          </div>
        </div>

        <TripPanel v-if="activeSection === 'checklist'" kind="checklist" title="出发待办" subtitle="出发前，把要带的逐一确认。">
          <DepartureChecklist :plan-id="planId" />
        </TripPanel>
        <TripPanel v-if="activeSection === 'expenses'" kind="expenses" title="旅行账单" subtitle="随手记下旅途里的实际花费。">
          <TripExpenses :plan-id="planId" />
        </TripPanel>

        <div v-show="activeSection==='map'" class="ot-mapgrid ot-map-workspace" :class="{ 'wide-map': wideMap }">
          <section class="ot-sheet ot-mapcard" aria-labelledby="ot-map-title">
            <div v-if="mapReturn" class="ot-map-return">
              <button class="ot-link ot-map-jump" type="button" @click="returnToOverview"><span aria-hidden="true">‹</span> 返回行程概览</button>
            </div>
            <header class="ot-map-toolbar">
              <h2 id="ot-map-title" tabindex="-1">景点地图</h2>
              <div class="ot-daypills" role="group" aria-label="地图日期">
                <button v-for="(day, i) in tripPlan.days" :key="i" type="button" :aria-pressed="dayIndex===i"
                  :aria-label="`第 ${i+1} 天，${dateShort(day.date,true)}`" @click="changeDay(i)">
                  第 {{ i+1 }} 天
                  <small class="map-date-long">{{ dateShort(day.date,true) }}</small>
                  <small class="map-date-short">{{ dateShort(day.date,'numeric') }}</small>
                </button>
              </div>
              <div class="ot-map-actions">
                <button v-if="mapStatus" type="button" class="ot-link" :disabled="mapRefreshing || mapRechecking" @click="refreshMap">刷新底图</button>
                <button v-if="planId" type="button" class="ot-lite" :disabled="mapRechecking" @click="recheckMap()">{{ mapRechecking ? '核验中…' : '重新核验路线' }}</button>
              </div>
            </header>
            <p v-if="mapFeedback" class="ot-map-feedback" role="status">{{ mapFeedback }}</p>
            <div class="ot-map-split">
              <aside class="ot-map-sidebar" aria-labelledby="ot-map-list-title">
                <div v-if="activePin !== null" class="map-selection">
                  <button type="button" aria-label="上一站" :disabled="activePin===0" @click="selectFromMap(activePin-1)"><LeftOutlined /></button>
                  <span aria-live="polite">{{ activePin + 1 }} · {{ stopTitle(activePin) }}</span>
                  <button type="button" aria-label="下一站" :disabled="activePin===mapStops.length-1" @click="selectFromMap(activePin+1)"><RightOutlined /></button>
                </div>
                <div class="ot-map-list-head">
                  <h3 id="ot-map-list-title">{{ activeDay?.city || tripPlan.city }} · {{ mapStops.length }} 站</h3>
                  <button v-if="activePin !== null" class="ot-link" type="button" @click="showWholeDay">查看全天</button>
                  <small v-else>{{ mapStops.filter(stop => stop.location).length }}/{{ mapStops.length }} 站已定位</small>
                </div>
                <div v-if="planId" class="ot-anchor-entry">
                  <button type="button" class="ot-link" :disabled="mapRechecking" :aria-expanded="anchorOpen"
                    aria-controls="ot-anchor-panel" aria-haspopup="dialog" @click="toggleAnchorEditor">设置起终点</button>
                  <MeituanBookingLink v-if="activeDay?.hotel?.source === 'meituan'" :url="activeDay.hotel.source_url" :hotel-name="activeDay.hotel.name" />
                  <span v-if="activeDay && !activeDay.hotel && !activeDay.custom_anchors">未设置住宿</span>
                </div>
                <ol v-if="mapStops.length" class="ot-map-stations">
                  <li v-for="(stop, i) in mapStops" :key="i" class="ot-map-station" :class="{ 'is-active': activePin === i }">
                    <div v-if="i > 0" class="ot-map-hop" :class="{ 'is-traced': focusedRoute?.index === i - 1 }">
                      <MapRouteHop :leg="stop.arrival" :selected="activePin === i"
                        :from="stopTitle(i - 1)" :to="stopTitle(i)" :issue="mapIssueText(stop.arrival?.issue)"
                        :directions="activePin === i ? selectedDirections : undefined" />
                    </div>
                    <div class="ot-map-station-body" :class="{ 'is-traced': focusedRoute?.index === i }">
                      <button type="button" class="ot-map-stop" :aria-pressed="activePin === i" :title="stop.name"
                        :aria-label="stop.hotel ? hotelStopLabel(i) + '：' + stop.name : stop.name" @click="focusStop(i)">
                        <span class="ot-map-stop-index" aria-hidden="true">{{ i + 1 }}</span>
                        <span class="ot-map-stop-copy">
                          <strong>{{ stopTitle(i) }}</strong>
                          <small v-if="stop.attractionIndex != null && stop.note">{{ stop.note }}</small>
                          <small v-if="stop.hotel && !sameReturningHotel(i)" class="ot-map-stop-hotel">{{ stop.name }}</small>
                          <small v-if="!stop.location">{{ mapIssueText(stop.locationIssue) || '未定位' }}</small>
                          <small v-else-if="stop.locationMatch === 'manual'">已选定位<template v-if="stop.matchedName && stop.matchedName !== stop.name"> · {{ stop.matchedName }}</template></small>
                          <small v-else-if="stop.locationMatch === 'provider_first' && stop.matchedName && stop.matchedName !== stop.name" :title="stop.matchedName">定位：{{ stop.matchedName }}</small>
                          <small v-else-if="i === 0 && !stop.hotel">起点</small>
                        </span>
                      </button>
                      <button v-if="activePin === i && !stop.location && stop.attractionIndex != null && planId" class="ot-link ot-map-stop-retry"
                        type="button" :disabled="mapRechecking " @click="recheckMap(stop.attractionIndex)">重试本站定位</button>
                      <MapStopTools v-if="activePin === i && activeSection === 'map' && (stop.location || (stop.attractionIndex != null && planId))"
                        :key="nearbyContext"
                        :city="activeDay?.map_city || activeDay?.city || tripPlan.city" :name="stop.name" :location="stop.location"
                        :nearby-default="nearbyDefault" :can-locate-nearby="mapProviderType === 'amap' || !!mapStatus"
                        :nearby-selection="selectedNearbyId" @nearby-results="setNearbyResults" @focus-nearby="focusNearby"
                        :busy="mapRechecking "
                        :can-replace="stop.attractionIndex != null && !!planId"
                        :save-replacement="place => saveMapReplacement(stop.attractionIndex, place.id)" />
                    </div>
                  </li>
                </ol>
                <p v-else class="ot-map-empty">暂无站点</p>
                <span class="ot-map-sr" role="status">{{ activePin === null ? '' : focusedRoute ? '已高亮到达路段' : '已选择站点' }}</span>
              </aside>
              <div class="ot-map-inset">
                <div class="map-floating">
                  <button type="button" @click="toggleMapSize" :aria-label="wideMap ? '还原地图' : '放大地图'" :aria-pressed="wideMap">
                    <CompressOutlined v-if="wideMap" /><ExpandOutlined v-else />
                  </button>
                  <button v-if="activePin !== null" type="button" @click="showWholeDay" aria-label="查看全天路线"><AimOutlined /></button>
                </div>
                <div class="ot-map-frame">
                  <div v-show="!mapStatus && mapProviderType === 'google'" id="google-map-container" class="ot-map-canvas"></div>
                  <div v-show="!mapStatus && mapProviderType === 'amap'" id="amap-container" class="ot-map-canvas"></div>
                  <RouteSketch v-if="mapStatus" :points="sketchPoints" :paths="sketchPaths" :active="activePin" :active-leg="focusedRoute?.index ?? null" :note="mapStatus" :nearby="nearbyResults" :nearby-selection="selectedNearbyId" @select="selectFromMap" @focus-nearby="focusNearby" />
                </div>
              </div>
            </div>
          </section>
        </div>

        <section v-if="activeSection==='weather'" class="ot-weather-board" aria-labelledby="ot-weather-title">
          <header v-if="selectedWeather" class="ot-forecast-mast">
            <div>
              <p>{{ selectedWeather.city || tripPlan.city }} · {{ dateShort(selectedWeather.date) }}</p>
              <h2 id="ot-weather-title">{{ selectedWeather.day_weather || '当天概况' }}</h2>
              <p v-if="selectedWeather.precipitation_probability != null || selectedWeather.uv_index != null">
                <span v-if="selectedWeather.precipitation_probability != null">白天降水概率 {{ selectedWeather.precipitation_probability }}%</span>
                <span v-if="selectedWeather.uv_index != null">{{ selectedWeather.precipitation_probability != null ? ' · ' : '' }}紫外线 {{ selectedWeather.uv_index }}</span>
              </p>
              <p>风向：{{ selectedWeather.wind_direction || '未提供' }}<template v-if="selectedWeather.wind_power"> · 风力 {{ selectedWeather.wind_power }}</template></p>
            </div>
            <small class="ot-weather-art-note">雪山主题</small>
            <div class="ot-forecast-temp"><strong>{{ formatWeatherTemp(selectedWeather.day_temp) }}</strong><span>最低 {{ formatWeatherTemp(selectedWeather.night_temp) }}</span></div>
          </header>
          <header v-else class="ot-forecast-mast"><div><p>{{ tripPlan.city }} · 天气</p><h2 id="ot-weather-title">暂无可用天气</h2></div></header>
          <div class="ot-forecast-sheet">
            <div class="ot-forecast-head">
              <h3>逐日天气</h3>
              <button v-if="planId" class="ot-link" type="button" :disabled="refreshingWeather" @click="reloadWeather">{{ refreshingWeather ? '查询中…' : '刷新天气' }}</button>
            </div>
            <p v-if="weatherNotice" class="ot-weather-status" role="status">{{ weatherNotice }}</p>
            <aside v-if="weatherTip" class="ot-weather-tip">
              <b>出行提示</b><span>{{ weatherTip }}</span>
            </aside>
            <p v-if="uncoveredWeather.length && weatherList.length" class="ot-weather-status">
              暂无预报：{{ uncoveredWeather.join('、') }}。临近出发可刷新。
            </p>
            <div v-if="weatherList.length" class="ot-forecast-rows" aria-label="选择日期查看天气">
              <button v-for="(weather,i) in weatherList" :key="weather.city+weather.date+i" class="ot-forecast-row" type="button" :aria-pressed="activeWeatherIndex===i" @click="activeWeatherIndex=i">
                <span class="ot-forecast-date"><b>{{ dateShort(weather.date) }}</b><small>{{ weather.city || tripPlan.city }}</small></span>
                <span class="ot-forecast-condition"><TravelIcon v-if="weather.day_weather" :kind="weatherSymbol(weather.day_weather)" />{{ weather.day_weather || '未提供' }}</span>
                <span class="ot-forecast-range"><b>{{ formatWeatherTemp(weather.night_temp) }}</b><i aria-hidden="true"><span v-if="temperatureRange(weather)" :style="temperatureRange(weather)"></span></i><b>{{ formatWeatherTemp(weather.day_temp) }}</b></span>
              </button>
            </div>
            <p v-else-if="!weatherNotice" class="ot-x-empty-text">暂无覆盖行程日期的预报。临近出发时点「刷新天气」，不用重新规划。</p>
            <div v-if="selectedWeather" class="ot-weather-status">
              <span>来源：{{ selectedWeather.provider === 'qweather' ? '和风天气' : '高德天气' }} · 非实时预报</span>
              <span v-if="selectedWeather.fetched_at"> · 查询于 {{ selectedWeather.fetched_at.slice(0,16).replace('T',' ') }}</span>
              <ul v-if="selectedWeather.attributions?.length">
                <li v-for="source in selectedWeather.attributions" :key="source">{{ source }}</li>
              </ul>
            </div>
          </div>
        </section>

        <div class="ot-bottom"><span>{{ tripPlan.city }} · {{ tripPlan.days.length }} 天旅行路书</span></div>
      </template>
      <section v-else class="ot-sheet ot-no-result"><p>正在读取行程，或该记录暂不可用。</p><RouterLink to="/" class="ot-link">返回规划 ›</RouterLink></section>
      <dialog v-if="anchorOpen && activeDay" id="ot-anchor-panel" ref="anchorDialog" class="ot-anchor-panel ot-anchor-dialog"
        aria-labelledby="ot-anchor-title" @cancel.prevent="closeAnchorEditor">
        <form class="ot-anchor-form" @submit.prevent="commitAnchors()">
          <header class="ot-anchor-heading">
            <h2 id="ot-anchor-title" tabindex="-1" autofocus>设置起终点</h2>
            <small>{{ activeDay.city || tripPlan?.city }} · 第 {{ dayIndex + 1 }} 天</small>
          </header>
          <div class="ot-anchor-fields">
            <fieldset :disabled="mapRechecking">
              <legend class="ot-map-sr">起终点设置</legend>
              <div class="ot-anchor-modes">
                <label><input v-model="anchorMode" type="radio" name="anchor-mode" value="hotel"><span>酒店</span></label>
                <label><input v-model="anchorMode" type="radio" name="anchor-mode" value="custom"><span>自定义地点</span></label>
              </div>
              <template v-if="anchorMode === 'hotel'">
                <PlacePicker input-id="ot-anchor-hotel" label="选择酒店" :city="anchorCity" hotel
                  :model-value="anchorHotelText" :selected-id="anchorHotelId"
                  @update:model-value="anchorHotelText = $event; anchorHotelId = ''" @select="selectAnchorHotel" />
                <div v-if="activeDay.hotel_alternatives?.length" class="ot-anchor-alternatives">
                  <span>其他推荐</span>
                  <button v-for="hotel in activeDay.hotel_alternatives.filter(h => h.poi_id && h.poi_id !== activeDay?.hotel?.poi_id)"
                    :key="hotel.poi_id!" type="button" class="ot-link"
                    @click="anchorHotelId = hotel.poi_id || ''; anchorHotelText = hotel.name">
                    {{ hotel.name }}<small v-if="hotel.rating" class="ot-hotel-rating"> · {{ hotel.source === 'meituan' ? '美团评分' : '高德评分' }} {{ hotel.rating }}</small><small v-if="hotel.avg_spend_cny"> · 高德人均消费参考 ¥{{ hotel.avg_spend_cny.toLocaleString('zh-CN') }}</small>
                  </button>
                </div>
                <small v-if="activeDay.is_transfer_day">换城日只设置当晚住宿，不自动设为出发点。</small>
              </template>
              <template v-else>
                <PlacePicker input-id="ot-anchor-start" label="起点（选填）" :city="anchorCity" :model-value="anchorStartText" :selected-id="anchorStartId"
                  @update:model-value="anchorStartText = $event; anchorStartId = ''" @select="anchorStartId = $event.id; anchorStartText = $event.name" />
                <PlacePicker input-id="ot-anchor-end" label="终点（选填）" :city="anchorCity" :model-value="anchorEndText" :selected-id="anchorEndId"
                  @update:model-value="anchorEndText = $event; anchorEndId = ''" @select="anchorEndId = $event.id; anchorEndText = $event.name" />
                <small>留空则从首个景点出发，或在最后一个景点结束。</small>
              </template>
              <label v-if="anchorCanApplyCity" class="ot-anchor-scope"><input v-model="anchorSameCity" type="checkbox"><span>应用到同城其他日期</span></label>
            </fieldset>
          </div>
          <footer class="ot-anchor-footer">
            <p v-if="anchorError" class="ot-anchor-error" role="alert">{{ anchorError }}</p>
            <p v-else-if="mapRechecking" role="status">正在保存起终点并核验首尾路段…</p>
            <p v-else-if="!anchorValid">请从搜索结果中选择地点。</p>
            <div class="ot-anchor-actions">
              <button v-if="activeDay.custom_anchors" class="ot-link" type="button" :disabled="mapRechecking" @click="commitAnchors('default')">恢复默认</button>
              <button type="button" class="ot-link" :disabled="mapRechecking" @click="closeAnchorEditor">取消</button>
              <button type="submit" class="ot-primary" :disabled="!anchorValid || mapRechecking">保存</button>
            </div>
          </footer>
        </form>
      </dialog>
    </main>
    <button v-if="tripPlan" type="button" class="ot-tt-launch" :class="{ 'ot-tt-launch--tool': activeSection === 'checklist' || activeSection === 'expenses' }"
      aria-haspopup="dialog" aria-controls="tt-chat" :aria-label="'TT · '+t('result.chat.title')"
      @click="chatPanel?.openChatPanel($event)">
      <svg class="ot-tt-mascot" viewBox="0 0 48 48" fill="none" aria-hidden="true">
        <!-- TT 卡通入口独立于标签栏，切换视图时继续可用。 -->
        <path d="M13 36.8c0-2.2 5.1-4 11-4s11 1.8 11 4-4.9 4.1-11 4.1-11-1.9-11-4.1Z" fill="#bbdef5" opacity=".48"/>
        <path d="M7 30.4 18.5 10c1.9-3.3 6.4-3.3 8.3-.2l3.8 6.6 1.3-1.3c1.5-1.6 4.1-1.4 5.4.6l5.9 9.6c3.2 5.3-.3 11.1-6.3 11.1H12.2C7.8 36.4 5 33.7 7 30.4Z" fill="#c7e8fa" stroke="#397aab" stroke-width="1.35" stroke-linejoin="round"/>
        <path d="m13.4 20.4 6-10.6c1.4-2.5 4.8-2.4 6.3.1l5.4 9.1-3.3-1.2-3.5 2.1-3.3-3.8-3.5 3.9-4.1.4Z" fill="#fff"/>
        <path d="m33.6 16.1-1.8 1.7 2.2 3.5 2.6-1.7-1.8-3.4a.8.8 0 0 0-1.2-.1Z" fill="#fff" opacity=".9"/>
        <g class="ot-tt-eyes" fill="#183e62"><ellipse cx="19.7" cy="25.8" rx="1.25" ry="1.75"/><ellipse cx="29.1" cy="25.8" rx="1.25" ry="1.75"/></g>
        <path d="M22.7 29c.9.9 2.3.9 3.2 0" stroke="#275781" stroke-width="1.1" stroke-linecap="round"/>
        <path d="M14.7 33.2c6 2.7 13.4 2.7 19.4-.5l.8 2.2c-6.2 3.8-15.2 3.8-21.3.5l1.1-2.2Z" fill="#387eac"/>
        <path d="m31.7 35.1 3.8-1.2 3 6.6-2.9-.6-1.6 1.4-2.3-6.2Z" fill="#387eac"/>
      </svg>
      <b aria-hidden="true">TT</b>
    </button>
    <RoadbookExport v-if="tripPlan" ref="roadbookExport" :plan="tripPlan" />
    <AIChat ref="chatPanel" :trip-plan="tripPlan" :plan-id="planId" />
  </div>
</template>

<script setup lang="ts">
import { arrivalViaHotel, arrivalPeriodText } from '@/content/arrivalRoute'
import TravelIcon from '@/components/TravelIcon.vue'
import { ReadOutlined, EnvironmentOutlined, CloudOutlined, CheckSquareOutlined, WalletOutlined, DownloadOutlined, LeftOutlined, ArrowRightOutlined, DownOutlined } from '@ant-design/icons-vue'
import { computed, defineAsyncComponent, ref, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { message } from 'ant-design-vue'
import AMapLoader from '@amap/amap-jsapi-loader'
import { Loader as GoogleMapsLoader } from '@googlemaps/js-api-loader'
import OpenTripHeader from '@/components/OpenTripHeader.vue'
import RoadbookCover from '@/components/RoadbookCover.vue'
import { RightOutlined, ExpandOutlined, CompressOutlined, AimOutlined } from '@ant-design/icons-vue'
import RoadbookExport from '@/components/RoadbookExport.vue'
import TripNotes from '@/components/TripNotes.vue'
import TripPanel from '@/components/TripPanel.vue'
import TripStory from '@/components/TripStory.vue'
import MeituanBookingLink from '@/components/MeituanBookingLink.vue'
import HotelReference from '@/components/HotelReference.vue'
import DayRevision from '@/components/DayRevision.vue'
import MapStopTools from '@/components/MapStopTools.vue'
import MapRouteHop from '@/components/MapRouteHop.vue'
import PlacePicker from '@/components/PlacePicker.vue'
import { amapDirections, amapTravelMode } from '@/content/amapDirections'
import RouteSketch from '@/components/RouteSketch.vue'
import { mapPalette } from '@/content/mapPalette'
import { nearbyMarkers, type NearbyResults } from '@/content/nearbyMarkers'
import AIChat from '@/components/AIChat.vue'
import type { MapIssue, RouteLeg, TripPlan, TripPlanResponse, Attraction, WeatherInfo, MapPlace } from '@/types'
import {
  getRuntimeApiBaseUrl,
  getRuntimeMapJsKey,
  getRuntimeGoogleMapsApiKey,
  setRuntimeGoogleMapsApiKey,
  getMapDisplaySettings,
  pollTaskStatus,
  recheckSavedDayMap,
  refreshTripWeather,
  saveTripAnchors,
  undoDayEdit,
  RUNTIME_SETTINGS_UPDATED_EVENT,
} from '@/services/api'

const DepartureChecklist = defineAsyncComponent(() => import('@/components/DepartureChecklist.vue'))
const TripExpenses = defineAsyncComponent(() => import('@/components/TripExpenses.vue'))
const route = useRoute()
const { t, locale: localeTag } = useI18n()
const tripPlan = ref<TripPlan | null>(null)
const planId = ref('')
function saveNotesLocally(text: string) {
  if (!tripPlan.value) return
  tripPlan.value.overall_suggestions=text
  try { sessionStorage.setItem('tripPlan',JSON.stringify(tripPlan.value)) } catch { /* 不影响已保存的内容。 */ }
}
const activeSection = ref('overview')
const roadbookExport = ref<InstanceType<typeof RoadbookExport> | null>(null)
const chatPanel = ref<InstanceType<typeof AIChat> | null>(null)
const mapStatus = ref('')
const tabBar = ref<HTMLElement>()
const tabs = [
  {key:'overview', label:'result.side.overview', short:'行程', icon:ReadOutlined},
  {key:'map', label:'result.side.map', short:'地图', icon:EnvironmentOutlined},
  {key:'weather', label:'result.side.weather', short:'天气', icon:CloudOutlined},
  {key:'checklist', label:'result.side.checklist', short:'待办', icon:CheckSquareOutlined},
  {key:'expenses', label:'result.side.expenses', short:'账单', icon:WalletOutlined},
]
const overviewDay = ref<number | null>(null)
const activeSpotEdit = ref<string | null>(null)
watch(overviewDay, () => { activeSpotEdit.value = null })
const dayIndex = ref(0)
const mapReturn = ref<{ day: number; sourceId: string } | null>(null)
const activePin = ref<number | null>(null)
const mapIssueText = (issue?: MapIssue | null) => issue ? ({
  missing_key:'缺少高德 Web 服务 Key', key_rejected:'高德 Web 服务鉴权失败', rate_limited:'高德请求过于频繁，暂未定位',
  quota_exhausted:'高德调用额度不足，暂未定位', queue_timeout:'高德搜索排队超时', budget_exhausted:'本次行程的地图调用已达上限',
  provider_unavailable:'高德暂未返回结果', not_found:'未找到匹配地点', missing_endpoint:'路线端点未定位',
  no_route:'高德未返回此交通方式路线', same_point:'与上一站同一位置',
}[issue] || '') : ''
const stopCount = computed(() => tripPlan.value?.days.reduce((total, day) => total + day.attractions.length, 0) ?? 0)
const activeDay = computed(() => tripPlan.value?.days[dayIndex.value])
const dayCountText = computed(() => ({1:'一日',2:'两日',3:'三日',4:'四日',5:'五日'}[tripPlan.value?.days.length || 0] || `${tripPlan.value?.days.length || 0} 日`))
const dateShort = (date: string, compact: boolean | 'numeric' = false) => {
  const [, month, day] = String(date).match(/^\d{4}-(\d{2})-(\d{2})$/) || []
  if (month && day && compact === 'numeric') return `${+month}/${+day}`
  return month && day ? (compact ? `${+month}月${+day}日` : +month+' 月 '+ +day+' 日') : date
}
const weatherSymbol = (s: string) => /雪/.test(s) ? 'snow' : /雨/.test(s) ? 'rain' : /^晴$/.test(s) ? 'sun' : 'cloud'
const bookingReminder = computed(() => {
  for (const [index, day] of (tripPlan.value?.days || []).entries()) {
    const spot = day.attractions.find(x => x.reservation_required)
    if (spot) return { spot, index }
  }
  return null
})
const jumping = ref(false)
const jumpDay = async (index: number) => {
  jumping.value = true
  overviewDay.value = index < 0 ? null : index
  if (index >= 0) changeDay(index)
  await nextTick()
  jumping.value = false
  const target = document.getElementById('day-toggle-' + Math.max(index, 0))
  target?.scrollIntoView({block:'start'})
  target?.focus({preventScroll:true})
}
const openReminder = () => {
  if (bookingReminder.value) void jumpDay(bookingReminder.value.index)
}
const chooseTab = async (key: string) => {
  if (activeSection.value === key) return
  if (key === 'overview' && activeSection.value === 'map' && mapReturn.value) {
    void returnToOverview()
    return
  }
  mapReturn.value = null
  const pinned = (tabBar.value?.getBoundingClientRect().top ?? 1) <= 1
  activeSection.value = key
  await nextTick()
  if (pinned) tabBar.value?.scrollIntoView({ block: 'start' })
}
const changeDay = (i: number) => {
  if (dayIndex.value === i) return
  dayIndex.value = i
  const rail = document.querySelector('.ot-map-stations')
  if (rail) rail.scrollTop = 0
  mapFeedback.value = ''
  activePin.value = null
  if (activeSection.value === 'map') void refreshMap()
}
const toggleOverviewDay = (i: number) => {
  if (overviewDay.value !== null && overviewDay.value !== i) {
    void jumpDay(i)
    return
  }
  overviewDay.value = overviewDay.value === i ? null : i
  changeDay(i)
}
const openMap = async (i: number, target: number | 'end' | null = null, event?: MouseEvent) => {
  if (!tripPlan.value?.days[i]) return
  mapReturn.value = activeSection.value === 'overview'
    ? { day: i, sourceId: (event?.currentTarget as HTMLElement | null)?.id || '' }
    : null
  changeDay(i)
  const index = target === null ? -1 : mapStops.value.findIndex(stop =>
    target === 'end' ? stop.anchor === 'end' || stop.hotel && stop.note === '当晚住宿'
      : stop.attractionIndex === target)
  activePin.value = index < 0 ? null : index
  activeSection.value = 'map'
  await nextTick()
  if (activeSection.value !== 'map') return
  const title = document.getElementById('ot-map-title')
  title?.closest('.ot-mapcard')?.scrollIntoView({ block: 'start' })
  title?.focus({ preventScroll: true })
  if (index >= 0) {
    const sidebar = document.querySelector<HTMLElement>('.ot-map-stations')
    const selected = sidebar?.querySelector('.ot-map-stop[aria-pressed=true]')
    if (sidebar && selected && sidebar.scrollHeight > sidebar.clientHeight + 2) {
      const bounds = sidebar.getBoundingClientRect()
      const stop = selected.getBoundingClientRect()
      if (stop.top < bounds.top || stop.bottom > bounds.bottom) {
        sidebar.scrollTop += (stop.top + stop.bottom - bounds.top - bounds.bottom) / 2
      }
    } else selected?.scrollIntoView({block:'nearest'})
  }
}

const returnToOverview = async () => {
  const origin = mapReturn.value
  if (!origin) return
  mapReturn.value = null
  activeSection.value = 'overview'
  await nextTick()
  if (activeSection.value !== 'overview') return
  const source = document.getElementById(origin.sourceId)
    || document.querySelector<HTMLElement>('#trip-day-' + origin.day + ' .ot-map-jump')
    || document.getElementById('overview-map')
  source?.scrollIntoView({ block: 'center' })
  source?.focus({ preventScroll: true })
}
const mapStops = computed(() => {
  const day = activeDay.value
  if (!day) return []
  const stops: { name: string; note: string; location?: Attraction['location']; locationMatch?: Attraction['location_match']; locationIssue?: MapIssue | null; matchedName?: string | null; attractionIndex?: number; hotel?: boolean; anchor?: 'start' | 'end' }[] = day.attractions.map((s, attractionIndex)=>({name:s.name, note:[s.start_time, s.visit_duration ? '停留 '+s.visit_duration+' 分钟' : ''].filter(Boolean).join(' · '),location:s.location_verified===true ? s.location : undefined, locationMatch:s.location_match, locationIssue:s.location_issue, matchedName:s.amap_poi_name, attractionIndex}))
  if (day.custom_anchors) {
    if (day.start_anchor) stops.unshift({name:day.start_anchor.name,note:day.arrival_onward
      ? [day.arrival_time || (day.arrival_period && arrivalPeriodText[day.arrival_period]), '抵达'].filter(Boolean).join(' · ')
      : '自定义起点',location:day.start_anchor.location,anchor:'start'})
    const via = arrivalViaHotel(day)
    if (via && day.attractions.length) stops.splice(1, 0, {name:via.name,note:'先到住宿',location:via.location,hotel:true})
    if (day.end_anchor && !(day.arrival_onward && !day.attractions.length && day.start_anchor?.poi_id === day.end_anchor.poi_id))
      stops.push({name:day.end_anchor.name,note:day.arrival_onward ? '当晚住宿' : '自定义终点',location:day.end_anchor.location,anchor:'end'})
  } else if (day.hotel) {
    if (!day.is_transfer_day) stops.unshift({name:day.hotel.name,note:'住宿地出发',location:day.hotel.location,hotel:true})
    stops.push({name:day.hotel.name,note:'当晚住宿',location:day.hotel.location,hotel:true})
  }
  const legAt = (i: number) => {
    const from = stops[i]?.name
    const to = stops[i + 1]?.name
    if (!from || !to) return undefined
    const ordered = day.route_legs?.[i]
    return ordered?.origin === from && ordered.destination === to ? ordered
      : day.route_legs?.find(leg => leg.origin === from && leg.destination === to)
  }
  return stops.map((stop,i) => ({...stop, leg:legAt(i), arrival:legAt(i-1)}))
})
const sameReturningHotel = (i: number) => {
  const stops = mapStops.value
  return i > 0 && !!stops[0]?.hotel && !!stops[i]?.hotel && stops[0].name === stops[i].name
}
const hotelStopLabel = (i: number) => mapStops.value[i]?.note === '先到住宿' ? '先到住宿' : i === 0 && !activeDay.value?.is_transfer_day
  ? '酒店出发' : sameReturningHotel(i) ? '返回酒店' : '入住酒店'
const stopTitle = (i: number) => {
  const stop = mapStops.value[i]
  if (!stop) return ''
  return stop.anchor === 'start' ? (activeDay.value?.arrival_onward ? '抵达：' : '出发：') + stop.name
    : stop.anchor === 'end' ? '结束：' + stop.name : stop.hotel ? hotelStopLabel(i) : stop.name
}
const sketchPoints = computed(() => mapStops.value.flatMap((stop,index)=>stop.location
  ? [{name:stop.name,index,xy:[stop.location.longitude,stop.location.latitude] as [number,number]}] : []))
const verifiedSegments = computed(() => mapStops.value.flatMap((stop, index) =>
  stop.leg?.status === 'verified' && stop.leg.path.length > 1 ? [{ index, leg: stop.leg }] : []))
const focusedRoute = computed(() => {
  const selected = activePin.value
  if (selected === null || selected === 0) return null
  return verifiedSegments.value.find(segment => segment.index === selected - 1) ?? null
})
const selectedDirections = computed(() => {
  const i = activePin.value
  if (i === null || i < 1) return ''
  const from = mapStops.value[i - 1]?.location
  const to = mapStops.value[i]?.location
  const leg = mapStops.value[i]?.arrival
  return from && to ? amapDirections(from, to, leg?.status === 'verified' ? leg.mode : amapTravelMode(activeDay.value?.transportation || '')) : ''
})
const nearbyDefault = computed(() => {
  const current = mapStops.value[activePin.value ?? -1]?.arrival
  const mode = current?.status === 'verified' ? current.mode : amapTravelMode(activeDay.value?.transportation || '')
  return mode === 'driving' ? 'parking' : mode === 'walking' ? 'food' : 'transit'
})
const nearbyResults = ref<NearbyResults | null>(null)
const selectedNearbyId = ref<string | null>(null)
const nearbyContext = computed(() => {
  const stop = mapStops.value[activePin.value ?? -1]
  return [activeSection.value, dayIndex.value, activePin.value, stop?.name, stop?.matchedName,
    stop?.location?.longitude, stop?.location?.latitude].join(':')
})
function setNearbyResults(results: NearbyResults | null) {
  selectedNearbyId.value = null
  nearbyResults.value = results?.items.length ? results : null
}
watch(nearbyContext, () => setNearbyResults(null), { flush: 'sync' })
watch(nearbyResults, (results) => {
  if (amapSdk && map && activeSection.value === 'map') {
    renderAmapNearby(!!results)
  }
}, { flush: 'post' })

const sketchPaths = computed(() => verifiedSegments.value.map(({index, leg}) => ({index, xy:leg.path, mode:leg.mode})))
const markStop = (i: number) => {
  if (!mapStops.value[i]) return
  activePin.value = i
}
const markerStopIndex = (i: number) => mapStops.value.findIndex(stop => stop.attractionIndex === i)
const focusStop = (i: number) => {
  markStop(i)
  if (mapProviderType.value === 'amap' && map) updateAmapFocus(true)
  const coords = mapStops.value[i]?.location
  if (coords && mapProviderType.value === 'google' && googleMap) googleMap.panTo({lng:coords.longitude,lat:coords.latitude})
}
const wideMap = ref(false)
async function toggleMapSize() {
  wideMap.value = !wideMap.value
  await nextTick()
  map?.resize?.()
  if (googleMap) google.maps.event.trigger(googleMap, 'resize')
  document.querySelector('.ot-map-inset')?.scrollIntoView({block:'nearest'})
}
async function selectFromMap(index:number) {
  if (!mapStops.value[index]) return
  focusStop(index)
  await nextTick()
  const station = document.querySelector<HTMLElement>('.ot-map-stop[aria-pressed=true]')
  station?.scrollIntoView({block:'nearest'})
}
const showWholeDay = () => {
  activePin.value = null
  if (googleMap && mapProviderType.value === 'google') {
    const bounds = new google.maps.LatLngBounds()
    for (const stop of mapStops.value) if (stop.location) bounds.extend({lng:stop.location.longitude,lat:stop.location.latitude})
    if (!bounds.isEmpty()) googleMap.fitBounds(bounds)
  }
  if (mapProviderType.value === 'amap' && map) updateAmapFocus(true)
}
const mapRefreshing = ref(false)
const mapRechecking = ref(false)
const mapFeedback = ref('')
const anchorOpen = ref(false)
const anchorDialog = ref<HTMLDialogElement>()
const anchorError = ref('')
let anchorReturnFocus: HTMLElement | null = null
const anchorMode = ref<'hotel' | 'custom'>('hotel')
const anchorHotelText = ref('')
const anchorHotelId = ref('')
const anchorStartText = ref('')
const anchorStartId = ref('')
const anchorEndText = ref('')
const anchorEndId = ref('')
const anchorSameCity = ref(false)
const anchorCity = computed(() => activeDay.value?.map_city || activeDay.value?.city || tripPlan.value?.city || '')
const anchorCanApplyCity = computed(() => (tripPlan.value?.days || []).filter(day => (day.city || tripPlan.value?.city) === anchorCity.value).length > 1)
const anchorValid = computed(() => anchorMode.value === 'hotel' ? !!anchorHotelId.value
  : !!(anchorStartId.value || anchorEndId.value) && (!anchorStartText.value.trim() || !!anchorStartId.value)
    && (!anchorEndText.value.trim() || !!anchorEndId.value))
watch([dayIndex, activeSection], () => { anchorOpen.value = false })

// 使用原生对话框置于地图与工具栏之上；键盘弹出时按实际可视区域布局。
watch(anchorOpen, (open, _, onCleanup) => {
  const dialog = anchorDialog.value
  if (!open || !dialog) return
  const viewport = window.visualViewport
  const syncViewport = () => {
    dialog.style.setProperty('--ot-anchor-vtop', (viewport?.offsetTop ?? 0) + 'px')
    dialog.style.setProperty('--ot-anchor-vh', (viewport?.height ?? window.innerHeight) + 'px')
  }
  syncViewport()
  dialog.showModal()
  viewport?.addEventListener('resize', syncViewport)
  viewport?.addEventListener('scroll', syncViewport)
  window.addEventListener('resize', syncViewport)
  onCleanup(() => {
    viewport?.removeEventListener('resize', syncViewport)
    viewport?.removeEventListener('scroll', syncViewport)
    window.removeEventListener('resize', syncViewport)
    if (dialog.open) dialog.close()
  })
}, { flush: 'post' })

function closeAnchorEditor() {
  if (mapRechecking.value) return
  anchorDialog.value?.close()
  anchorOpen.value = false
  anchorReturnFocus?.focus({ preventScroll: true })
}
function selectAnchorHotel(item: MapPlace) {
  anchorHotelId.value = item.id
  anchorHotelText.value = item.name
}
async function chooseReferenceHotel(index:number, item:{poi_id:string;name:string}, event:MouseEvent) {
  await openMap(index,null,event)
  if(activeSection.value!=='map' || dayIndex.value!==index)return
  anchorMode.value='hotel'
  anchorHotelText.value=item.name
  anchorHotelId.value=item.poi_id
  anchorSameCity.value=false
  anchorError.value = ''
  anchorReturnFocus = document.querySelector<HTMLElement>('.ot-anchor-entry [aria-controls="ot-anchor-panel"]')
  // 只带入候选，保存后再重算路线。
  anchorOpen.value=true
}
function toggleAnchorEditor(event: MouseEvent) {
  if (anchorOpen.value) { closeAnchorEditor(); return }
  anchorReturnFocus = event.currentTarget as HTMLElement
  anchorError.value = ''
  const day = activeDay.value
  anchorMode.value = day?.custom_anchors ? 'custom' : 'hotel'
  anchorHotelText.value = day?.hotel?.name || ''
  anchorHotelId.value = day?.hotel?.poi_id || ''
  anchorStartText.value = day?.start_anchor?.name || ''
  anchorStartId.value = day?.start_anchor?.poi_id || ''
  anchorEndText.value = day?.end_anchor?.name || ''
  anchorEndId.value = day?.end_anchor?.poi_id || ''
  anchorSameCity.value = false
  anchorOpen.value = true
}
async function commitAnchors(mode: 'hotel' | 'custom' | 'default' = anchorMode.value) {
  if (!tripPlan.value || !planId.value || mapRechecking.value || (mode !== 'default' && !anchorValid.value)) return
  const plan = tripPlan.value
  const selected = dayIndex.value
  const expected: Record<number, string[][]> = {}
  plan.days.forEach((day, i) => {
    if (i === selected || anchorSameCity.value && (day.city || plan.city) === anchorCity.value)
      expected[i] = day.attractions.map(spot => [spot.name, spot.address, spot.start_time || '', String(spot.visit_duration)])
  })
  mapRechecking.value = true
  anchorError.value = ''
  mapFeedback.value = '正在保存起终点并核验首尾路段…'
  try {
    const result = await saveTripAnchors(planId.value, selected, {mode, hotel_id: anchorHotelId.value || undefined,
      start_id: anchorStartId.value || undefined, end_id: anchorEndId.value || undefined, same_city: anchorSameCity.value, expected})
    if (tripPlan.value !== plan) return
    for (const {index, day} of result.days) {
      const target = plan.days[index]
      if (!target) continue
      Object.assign(target, {hotel: day.hotel, hotel_status: day.hotel_status, hotel_reason: day.hotel_reason,
        hotel_alternatives: day.hotel_alternatives, custom_anchors: day.custom_anchors, start_anchor: day.start_anchor, end_anchor: day.end_anchor,
        arrival_onward: day.arrival_onward, arrival_time: day.arrival_time, arrival_period: day.arrival_period, route_legs: day.route_legs})
    }
    if (result.budget) plan.budget = result.budget
    sessionStorage.setItem('tripPlan', JSON.stringify(plan))
    activePin.value = null
    anchorDialog.value?.close()
    anchorOpen.value = false
    anchorReturnFocus?.focus({ preventScroll: true })
    const unverified = result.days.some(({day}) => {
      const legs = day.route_legs || []
      const start = day.custom_anchors ? day.start_anchor : !day.is_transfer_day && day.hotel
      const end = day.custom_anchors ? day.end_anchor : day.hotel
      return (!!start && legs[0]?.status !== 'verified') || (!!end && legs[legs.length - 1]?.status !== 'verified')
    })
    mapFeedback.value = unverified ? '起终点已保存，部分首尾路段暂未核验。' : '起终点已保存，首尾路线已更新。'
    if (activeSection.value === 'map') await refreshMap()
  } catch (error) {
    anchorError.value = error instanceof Error ? error.message : '暂时无法保存起终点。'
    mapFeedback.value = anchorError.value
  } finally { mapRechecking.value = false }
}
let map: any = null
let amapSdk: any = null
let amapPins: {marker: any; indices: number[]; hotel: boolean}[] = []
let amapNearbyPins: { id: string; marker: any; badge: HTMLButtonElement }[] = []
let amapLines: {outline: any; line: any; index: number; leg: RouteLeg}[] = []
let amapTracer: any = null
let amapFrame = 0
let googleMap: google.maps.Map | null = null
let googleMarkers: google.maps.Marker[] = []
let googlePolylines: google.maps.Polyline[] = []
let googleInfoWindows: google.maps.InfoWindow[] = []
let googleDirectionsRenderers: google.maps.DirectionsRenderer[] = []
const mapProviderType = ref<'google' | 'amap'>('amap')
let mapInitGeneration = 0
let renderedMapDay: number | null = null

const activeWeatherIndex = ref(0)

const weatherList = computed<WeatherInfo[]>(() => tripPlan.value?.weather_info ?? [])
const refreshingWeather = ref(false)
const weatherNotice = ref('')
async function reloadWeather() {
  // 新数据只更新当前行程和浏览器缓存，不影响路线或其他标签页。
  const current = tripPlan.value
  if (!planId.value || !current || refreshingWeather.value) return
  refreshingWeather.value = true
  weatherNotice.value = ''
  try {
    const rows = await refreshTripWeather(planId.value)
    if (current !== tripPlan.value) return
    if (!rows.length) {
      weatherNotice.value = '这次没有查到覆盖行程日期的新预报。可临近出发再刷新。'
      return
    }
    const recent = new Map(rows.map(w => [w.date + ':' + (w.city || current.city),w]))
    for (const w of current.weather_info ?? []) {
      const key = w.date + ':' + (w.city || current.city)
      if (!recent.has(key)) recent.set(key,w)
    }
    current.weather_info = [...recent.values()].sort((a,b)=>a.date.localeCompare(b.date))
    activeWeatherIndex.value = 0
    try { sessionStorage.setItem('tripPlan',JSON.stringify(current)) } catch { /* 只影响当前会话缓存。 */ }
    weatherNotice.value = '已更新 ' + rows.length + ' 天的预报。'
  } catch {
    weatherNotice.value = '天气暂时无法刷新，请稍后再试。'
  } finally {
    refreshingWeather.value = false
  }
}
const isTemp = (n: number | null | undefined): n is number => typeof n === 'number' && Number.isFinite(n)
const weatherExtent = computed(() => {
  const temps = weatherList.value.flatMap(w => [w.night_temp, w.day_temp]).filter(isTemp)
  return temps.length ? [Math.min(...temps), Math.max(...temps)] : null
})
const temperatureRange = (w: WeatherInfo) => {
  const extent = weatherExtent.value
  if (!extent || !isTemp(w.night_temp) || !isTemp(w.day_temp) || w.night_temp > w.day_temp) return null
  const span = extent[1] - extent[0]
  return span > 0
    ? { left: Math.min(99, (w.night_temp - extent[0]) / span * 100) + '%', width: (w.day_temp - w.night_temp) / span * 100 + '%' }
    : { left: '49%', width: '2%' }
}

const selectedWeather = computed<WeatherInfo | null>(() => {
  const list = weatherList.value
  if (list.length === 0) return null
  const safeIndex = Math.min(Math.max(activeWeatherIndex.value, 0), list.length - 1)
  return list[safeIndex]
})

const uncoveredWeather = computed(() => {
  const plan = tripPlan.value
  if (!plan) return []
  return plan.days.filter(day => !weatherList.value.some(w => w.date === day.date &&
    (!w.city || w.city === (day.city || plan.city)))).map(day => dateShort(day.date,true))
})
const weatherTip = computed(() => {
  const w = selectedWeather.value
  if (!w) return ''
  if (/雷|暴雨|暴雪/.test(w.day_weather)) return '优先安排室内，临出门复核当地预警；遇警报按官方指引调整。'
  if (/雨|雪/.test(w.day_weather) || (w.precipitation_probability ?? 0) >= 55) {
    return '可以先逛室内展馆，把露天步行留到天气好转时；建议带雨具。'
  }
  if ((w.uv_index ?? 0) >= 6) return '紫外线较强，长时间户外游览记得防晒。'
  return '预报可能变化，临出发再确认一次。'
})

const formatWeatherTemp = (temperature: number | null | undefined): string => {
  if (!Number.isFinite(Number(temperature))) return '--'
  return `${Math.round(Number(temperature))}°C`
}

const undoing = ref(false)
async function undoLastEdit() {
  const plan = tripPlan.value
  const id = planId.value
  if (!id || !plan?.can_undo_edit || undoing.value) return
  undoing.value = true
  try {
    const result = await undoDayEdit(id, plan.revision || 0)
    if (planId.value !== id || tripPlan.value !== plan) return
    await receiveDayRevision(result)
    message.success('已恢复上一版')
  } catch (error) {
    message.error(error instanceof Error ? error.message : '撤回失败，请重试')
  } finally {
    undoing.value = false
  }
}

async function receiveDayRevision(result: TripPlanResponse) {
  if (!result.data) return
  await applyTripPlanPayload({plan:result.data,planId:result.plan_id || planId.value})
}

const applyTripPlanPayload = async (payload: {
  plan: TripPlan
  planId?: string
}) => {
  tripPlan.value = payload.plan
  activeSpotEdit.value = null
  weatherNotice.value = ''

  if (payload.planId) {
    planId.value = payload.planId
    sessionStorage.setItem('planId', payload.planId)
  }

  sessionStorage.setItem('tripPlan', JSON.stringify(payload.plan))

  if (activeSection.value === 'map') await ensureMapReady()
}

const restoreTripPlanFromResponse = async (response?: TripPlanResponse | null) => {
  if (!response?.data) return false
  await applyTripPlanPayload({
    plan: response.data,
    planId: String(response.plan_id || planId.value || ''),
  })
  return true
}

const destroyCurrentMap = () => {
  renderedMapDay = null
  stopAmapTrace()
  amapPins = []
  clearAmapNearby()
  amapLines = []
  amapSdk = null
  // 清理 Google Maps
  googleInfoWindows.forEach((iw) => { try { iw.close() } catch {} })
  googleInfoWindows = []
  googleMarkers.forEach((m) => { try { m.setMap(null) } catch {} })
  googleMarkers = []
  googlePolylines.forEach((p) => { try { p.setMap(null) } catch {} })
  googlePolylines = []
  googleDirectionsRenderers.forEach((r) => { try { r.setMap(null) } catch {} })
  googleDirectionsRenderers = []
  googleMap = null

  // 清理高德地图
  if (map) {
    try { map.destroy() } catch {}
    map = null
  }
}

const ensureMapReady = async () => {
  await nextTick()
  if (mapRefreshing.value || activeSection.value !== 'map') return
  if (renderedMapDay === dayIndex.value) {
    if (mapProviderType.value === 'google' && googleMap) {
      google.maps.event.trigger(googleMap, 'resize')
      if (activePin.value === null) {
        const bounds = new google.maps.LatLngBounds()
        for (const stop of mapStops.value) if (stop.location) bounds.extend({ lng: stop.location.longitude, lat: stop.location.latitude })
        if (!bounds.isEmpty()) googleMap.fitBounds(bounds)
      } else focusStop(activePin.value)
      return
    }
    if (mapProviderType.value === 'amap' && map) {
      map.resize?.()
      updateAmapFocus(true)
      return
    }
  }
  await refreshMap()
}

const refreshMap = async () => {
  if (mapRefreshing.value) return
  mapRefreshing.value = true
  try {
    destroyCurrentMap()
    await nextTick()
    await initMap()
  } catch (error) {
    console.error('刷新地图失败:', error)
    message.error(t('result.messages.mapLoadFailed'))
  } finally {
    mapRefreshing.value = false
    if (activeSection.value === 'map' && renderedMapDay !== null && renderedMapDay !== dayIndex.value) {
      void ensureMapReady()
    }
  }
}

const recheckMap = async (stopIndex?: number, poiId?: string): Promise<boolean> => {
  if (!planId.value || !activeDay.value || mapRechecking.value) return false
  const selected = dayIndex.value
  const currentPlan = planId.value
  const source = activeDay.value
  const fingerprint = (day: typeof source) => JSON.stringify([day.date, day.hotel?.name,
    day.attractions.map(spot => [spot.name, spot.address, spot.start_time, spot.visit_duration])])
  const stop = stopIndex === undefined ? undefined : source.attractions[stopIndex]
  mapRechecking.value = true
  mapFeedback.value = poiId ? '正在更换定位并核验相邻路线。' : stopIndex == null ? '正在核验当天路线。' : '正在核验本站定位和相邻路线。'
  try {
    const updated = await recheckSavedDayMap(currentPlan, selected, stopIndex, poiId, stop ? {name: stop.name, address: stop.address} : undefined)
    const current = tripPlan.value?.days[selected]
    if (!current || planId.value !== currentPlan) return false
    if (fingerprint(current) !== fingerprint(updated)) {
      mapFeedback.value = '你在本窗口编辑过站点。请从历史行程打开保存的原版，查看重新核验结果。'
      return false
    }
    for (const [i, remote] of updated.attractions.entries()) {
      const spot = current.attractions[i]
      spot.location = remote.location
      spot.location_verified = remote.location_verified
      spot.location_match = remote.location_match
      spot.location_issue = remote.location_issue
      spot.poi_id = remote.poi_id
      spot.amap_poi_name = remote.amap_poi_name
      spot.amap_photo = remote.amap_photo
      spot.amap_photos = remote.amap_photos
    }
    if (current.hotel && updated.hotel) {
      current.hotel.location = updated.hotel.location
      current.hotel.avg_spend_cny = updated.hotel.avg_spend_cny
      current.hotel.rating = updated.hotel.rating
      current.hotel_status = updated.hotel_status
    }
    current.route_legs = updated.route_legs ?? []
    sessionStorage.setItem('tripPlan', JSON.stringify(tripPlan.value))
    if (dayIndex.value === selected) {
      const verified = current.attractions.filter(spot => spot.location_verified === true).length
      const legs = current.route_legs.filter(leg => leg.status === 'verified').length
      mapFeedback.value = poiId ? '已更换定位并更新相邻路线。' : verified
        ? `核验完成：${verified}/${current.attractions.length} 个景点已定位，${legs} 段路线可用。`
        : '没有匹配到可靠的景点坐标。请检查高德 Web 服务 Key 和景点名称，稍后重试。'
      if (activeSection.value === 'map') await refreshMap()
    }
    return true
  } catch (error) {
    mapFeedback.value = error instanceof Error ? error.message : '暂时无法核验路线。'
    return false
  } finally {
    mapRechecking.value = false
  }
}

// 没有对应行程景点时，不能从地点候选写入路书。
const saveMapReplacement = async (index: number | undefined, poiId: string) =>
  index != null && await recheckMap(index, poiId)

const handleRuntimeSettingsUpdated = () => {
  destroyCurrentMap()
  if (activeSection.value === 'map') {
    void nextTick(async () => {
      await ensureMapReady()
    })
  }
}

onMounted(async () => {
  if (typeof window !== 'undefined') {
    window.addEventListener(RUNTIME_SETTINGS_UPDATED_EVENT, handleRuntimeSettingsUpdated)
  }
  const storedPlanId = String(sessionStorage.getItem('planId') || '')
  planId.value = String(route.query.plan_id || storedPlanId || '')
  if (planId.value) {
    sessionStorage.setItem('planId', planId.value)
  }

  const cachedPlanId = storedPlanId
  const data = sessionStorage.getItem('tripPlan')
  const canUseCachedData = Boolean(data) && (!planId.value || !cachedPlanId || cachedPlanId === planId.value)

  if (data && canUseCachedData) {
    await applyTripPlanPayload({
      plan: JSON.parse(data),
      planId: planId.value || cachedPlanId,
    })
    return
  }

  if (planId.value) {
    try {
      const task = await pollTaskStatus(planId.value)
      if (task?.status === 'completed' && task.result) {
        const restored = await restoreTripPlanFromResponse(task.result)
        if (restored) return
      }
      if (task?.status === 'failed') {
        message.error(task.error || t('result.noTripPlanDesc'))
      }
    } catch (error) {
      console.error('结果页从后端回补旅行计划失败:', error)
    }
  }
})

watch(activeSection, async (section) => {
  if (!tripPlan.value) return
  if (section === 'map') {
    await nextTick()
    const selected = document.querySelector<HTMLElement>('.ot-daypills button[aria-pressed=true]')
    const rail = selected?.parentElement
    if (rail && selected) rail.scrollLeft += selected.getBoundingClientRect().left - rail.getBoundingClientRect().left - (rail.clientWidth - selected.offsetWidth)/2
    if (activeSection.value === 'map') await ensureMapReady()
  }
  else stopAmapTrace()
})

onUnmounted(() => {
  mapInitGeneration++
  if (typeof window !== 'undefined') {
    window.removeEventListener(RUNTIME_SETTINGS_UPDATED_EVENT, handleRuntimeSettingsUpdated)
  }
  destroyCurrentMap()

})

// 将小红书图片直链包装为后端代理地址，规避图片 CDN 的 Referer 防盗链（issue #28）
const toProxiedPhotoUrl = (url?: string | null): string => {
  if (!url) return ''
  return `${getRuntimeApiBaseUrl()}/api/poi/image?url=${encodeURIComponent(url)}`
}

const legacySpotPhoto = (spot: Attraction) => toProxiedPhotoUrl(spot.image_url)

const escapeHtml = (value: unknown): string => {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

const buildMarkerContent = (indices: number[], hotel: boolean, active: number | null) => {
  const selected = active !== null && indices.includes(active)
  const label = selected ? String(active + 1) : indices.map(i => i + 1).join('·')
  const name = selected ? mapStops.value[active]?.name || '' : ''
  return `<div class="ot-map-pin${selected ? ' is-selected' : ''}${hotel ? ' is-hotel' : ''}">
    <span class="ot-map-pin__beacon"></span><span class="ot-map-pin__badge">${hotel ? '<span aria-hidden="true">⌂</span>' : ''}${label}</span>
    ${name ? `<span class="ot-map-pin__name">${escapeHtml(name)}</span>` : ''}
  </div>`
}

const buildInfoWindowContent = (attraction: any): string => {
  const name = escapeHtml(attraction.name || t('common.noData'))
  const address = escapeHtml(attraction.address || t('common.noData'))
  const visitDuration = Number.isFinite(attraction.visit_duration) ? attraction.visit_duration : '—'
  const dayAttractionText = escapeHtml(
    t('result.mapInfo.dayAttraction', { day: attraction.dayIndex + 1, index: attraction.attrIndex + 1 })
  )
  const minuteUnit = escapeHtml(t('result.minuteUnit'))

  return `
    <div class="opentrip-map-tooltip opentrip-map-tooltip--plain">
      <p class="opentrip-map-tooltip__line opentrip-map-tooltip__line--title">${name}</p>
      <p class="opentrip-map-tooltip__line">${dayAttractionText}</p>
      <p class="opentrip-map-tooltip__line">${address}</p>
      <p class="opentrip-map-tooltip__line">${visitDuration}${minuteUnit}</p>
    </div>
  `
}

type RouteMode = 'driving' | 'walking' | 'straight'
type RoutePoint = [number, number]

const detectRouteMode = (transportation: string): RouteMode => {
  const normalized = (transportation || '').toLowerCase()
  if (/(公交|地铁|公共交通|transit|subway|バス)/i.test(normalized)) return 'straight'
  if (/(步行|徒步|散步|walk|walking)/i.test(normalized)) return 'walking'
  if (/(驾车|开车|自驾|打车|出租车|car|drive|driving|taxi)/i.test(normalized)) return 'driving'
  return 'driving'
}

// 初始化地图入口
const initMap = async () => {
  const generation = ++mapInitGeneration
  mapStatus.value = ''
  let backend = null
  try { backend = await getMapDisplaySettings() } catch { /* build-time settings may still work */ }
  if (generation !== mapInitGeneration) return
  const amapKey = backend?.vite_amap_web_js_key || getRuntimeMapJsKey()
  if (amapKey) {
    await initAMap(amapKey, generation)
    if (map || generation !== mapInitGeneration) return
  }

  // 1. 先尝试从 localStorage 读取 Google Maps API Key
  let googleKey = getRuntimeGoogleMapsApiKey()

  // 2. 如果 localStorage 没有缓存，主动从后端拉取一次
  if (!googleKey) {
    try {
      const backendSettings = await getMapDisplaySettings()
      if (backendSettings.google_maps_api_key) {
        googleKey = backendSettings.google_maps_api_key
        // 同步到 localStorage，下次不再需要请求后端
        setRuntimeGoogleMapsApiKey(googleKey)
      }
    } catch (err) {
      console.warn('从后端获取 Google Maps 配置失败:', err)
    }
  }

  if (generation !== mapInitGeneration) return

  // 3. 尝试初始化 Google Maps
  if (googleKey) {
    let timeoutHandle: ReturnType<typeof setTimeout> | undefined
    try {
      // 超时控制：如果 5 秒内未加载完，强制 reject 以触发降级
      const timeoutPromise = new Promise<never>((_, reject) => {
        timeoutHandle = setTimeout(() => reject(new Error('Google Maps 加载超时，可能由于网络环境限制')), 5000)
      })
      const initPromise = initGoogleMap(googleKey, generation)
      await Promise.race([initPromise, timeoutPromise])
      mapStatus.value = ''
      return
    } catch (error) {
      console.warn('Google Maps 加载失败，即将降级到高德地图:', error)
      if (generation !== mapInitGeneration) return
      destroyCurrentMap()
      // 等待 DOM 更新，确保高德容器可以显示
      await nextTick()
    } finally {
      clearTimeout(timeoutHandle)
    }
  }

  if (generation !== mapInitGeneration) return

  // 4. 降级/默认：初始化高德地图
  if (!amapKey) await initAMap()
}

// 初始化 Google Maps
const initGoogleMap = async (apiKey: string, generation: number) => {
  mapProviderType.value = 'google'
  const loader = new GoogleMapsLoader({
    apiKey,
    version: 'weekly',
    language: localeTag.value,
  })

  // 这会抛出异常，如由于网络、无代理引起等，正好会被上层捕捉
  const googleApi = await loader.importLibrary('maps')
  const { Map } = googleApi as google.maps.MapsLibrary

  // 加载可能用到的模块
  await loader.importLibrary('routes')
  await loader.importLibrary('marker')

  if (generation !== mapInitGeneration) return

  const container = document.getElementById('google-map-container')
  if (!container) throw new Error('Cannot find google-map-container')

  googleMap = new Map(container, {
    center: { lat: 39.916527, lng: 116.397128 },
    zoom: 12,
    mapTypeId: 'roadmap',
    // 隐藏默认控件，让其风格更接近我们的自定义风格
    disableDefaultUI: true,
    zoomControl: true,
    styles: [
      { elementType: 'geometry', stylers: [{ color: '#242f3e' }] },
      { elementType: 'labels.text.stroke', stylers: [{ color: '#242f3e' }] },
      { elementType: 'labels.text.fill', stylers: [{ color: '#746855' }] },
      { featureType: 'administrative.locality', elementType: 'labels.text.fill', stylers: [{ color: '#d59563' }] },
      { featureType: 'poi', elementType: 'labels.text.fill', stylers: [{ color: '#d59563' }] },
      { featureType: 'poi.park', elementType: 'geometry', stylers: [{ color: '#263c3f' }] },
      { featureType: 'poi.park', elementType: 'labels.text.fill', stylers: [{ color: '#6b9a76' }] },
      { featureType: 'road', elementType: 'geometry', stylers: [{ color: '#38414e' }] },
      { featureType: 'road', elementType: 'geometry.stroke', stylers: [{ color: '#212a37' }] },
      { featureType: 'road', elementType: 'labels.text.fill', stylers: [{ color: '#9ca5b3' }] },
      { featureType: 'road.highway', elementType: 'geometry', stylers: [{ color: '#746855' }] },
      { featureType: 'road.highway', elementType: 'geometry.stroke', stylers: [{ color: '#1f2835' }] },
      { featureType: 'road.highway', elementType: 'labels.text.fill', stylers: [{ color: '#f3d19c' }] },
      { featureType: 'transit', elementType: 'geometry', stylers: [{ color: '#2f3948' }] },
      { featureType: 'transit.station', elementType: 'labels.text.fill', stylers: [{ color: '#d59563' }] },
      { featureType: 'water', elementType: 'geometry', stylers: [{ color: '#17263c' }] },
      { featureType: 'water', elementType: 'labels.text.fill', stylers: [{ color: '#515c6d' }] },
      { featureType: 'water', elementType: 'labels.text.stroke', stylers: [{ color: '#17263c' }] },
    ],
  })

  // 添加景点标记
  renderedMapDay = dayIndex.value
  await addGoogleAttractionMarkers(generation)

  if (generation !== mapInitGeneration) return

}

// 添加 Google Maps 景点标记
const addGoogleAttractionMarkers = async (generation: number) => {
  if (!tripPlan.value || !googleMap) return

  const allAttractions: any[] = []
  let globalIndex = 0

  tripPlan.value.days.forEach((day, idx) => {
    if (idx !== dayIndex.value) return
    const currentDayIndex = idx
    day.attractions.forEach((attraction, attrIndex) => {
      globalIndex++
      if (attraction.location_verified === true && attraction.location && attraction.location.longitude && attraction.location.latitude) {
        allAttractions.push({
          ...attraction,
          dayIndex: currentDayIndex,
          attrIndex,
          globalIndex,
        })
      }
    })
  })

  const bounds = new google.maps.LatLngBounds()

  allAttractions.forEach((attraction, index) => {
    const position = { lat: attraction.location.latitude, lng: attraction.location.longitude }
    bounds.extend(position)

    // 这里如果想完全复用 DOM 较为复杂，我们可以直接采用原生的 google.maps.Marker 与自定义 icon
    // 用一个简单的 SVG data URI 画一个有数字的 icon
    const markerText = `${attraction.dayIndex + 1}-${attraction.attrIndex + 1}`
    const svgIcon = `data:image/svg+xml;charset=UTF-8,` + encodeURIComponent(`
      <svg xmlns="http://www.w3.org/2000/svg" width="34" height="42" viewBox="0 0 34 42">
        <path d="M17 0C7.6 0 0 7.6 0 17C0 29.8 17 42 17 42C17 42 34 29.8 34 17C34 7.6 26.4 0 17 0Z" fill="#ff5722" stroke="#fff" stroke-width="2"/>
        <text x="17" y="22" font-family="sans-serif" font-size="12" font-weight="bold" fill="white" text-anchor="middle">${markerText}</text>
      </svg>
    `)

    const marker = new google.maps.Marker({
      position,
      map: googleMap,
      icon: {
        url: svgIcon,
        scaledSize: new google.maps.Size(34, 42),
        anchor: new google.maps.Point(17, 42),
      },
      zIndex: 120 + index
    })

    const infoWindow = new google.maps.InfoWindow({
      content: buildInfoWindowContent(attraction),
      disableAutoPan: true,
    })

    marker.addListener('mouseover', () => { infoWindow.open({ anchor: marker, map: googleMap }) })
    marker.addListener('mouseout', () => { infoWindow.close() })
    marker.addListener('click', () => { selectFromMap(markerStopIndex(attraction.attrIndex)); infoWindow.open({ anchor: marker, map: googleMap }) })

    googleMarkers.push(marker)
    googleInfoWindows.push(infoWindow)
  })

  // 绘制 Google Maps 路线
  if (generation !== mapInitGeneration) return
  await drawGoogleRoutes(allAttractions)

  if (generation !== mapInitGeneration) return

  if (allAttractions.length > 0 && googleMap) {
    googleMap.fitBounds(bounds)
    // 防止过于放大
    const currentZoom = googleMap.getZoom()
    if (currentZoom && currentZoom > 15) googleMap.setZoom(15)
    if (dayIndex.value === renderedMapDay && activePin.value !== null) focusStop(activePin.value)
  }
}

// 绘制 Google Maps 路线
const drawGoogleRoutes = async (attractions: any[]) => {
  if (attractions.length < 2 || !tripPlan.value || !googleMap) return

  const dayGroups: Record<number, any[]> = {}
  attractions.forEach(attr => {
    if (!dayGroups[attr.dayIndex]) dayGroups[attr.dayIndex] = []
    dayGroups[attr.dayIndex].push(attr)
  })

  const directionsService = new google.maps.DirectionsService()

  for (const dayAttractions of Object.values(dayGroups)) {
    if (dayAttractions.length < 2) continue

    dayAttractions.sort((a: any, b: any) => a.attrIndex - b.attrIndex)
    const dayIndex = dayAttractions[0].dayIndex
    const transportation = tripPlan.value.days?.[dayIndex]?.transportation || ''
    const preferredMode = detectRouteMode(transportation)

    let gTravelMode = google.maps.TravelMode.DRIVING
    if (preferredMode === 'walking') gTravelMode = google.maps.TravelMode.WALKING

    for (let i = 0; i < dayAttractions.length - 1; i++) {
      const start = dayAttractions[i]
      const end = dayAttractions[i + 1]
      const origin = { lat: start.location.latitude, lng: start.location.longitude }
      const destination = { lat: end.location.latitude, lng: end.location.longitude }

      if (preferredMode === 'straight') {
        const poly = new google.maps.Polyline({
          path: [origin, destination],
          strokeColor: '#ffffff',
          strokeWeight: 1.5,
          strokeOpacity: 0.62,
          map: googleMap,
          zIndex: 90,
        })
        googlePolylines.push(poly)
        continue
      }

      try {
        const response = await directionsService.route({
          origin,
          destination,
          travelMode: gTravelMode,
        })

        const renderer = new google.maps.DirectionsRenderer({
          map: googleMap,
          directions: response,
          suppressMarkers: true, // 我们已经有了自定义 Marker
          polylineOptions: {
            strokeColor: preferredMode === 'walking' ? '#6ad38f' : '#37b4ff',
            strokeWeight: preferredMode === 'walking' ? 3 : 3.5,
            zIndex: 90,
          }
        })
        googleDirectionsRenderers.push(renderer)
      } catch (err: any) {
        console.warn('Google 路线规划失败, 降级为直线:', err)
        const poly = new google.maps.Polyline({
          path: [origin, destination],
          strokeColor: '#ffffff',
          strokeWeight: 1.5,
          strokeOpacity: 0.62,
          map: googleMap,
          zIndex: 90,
        })
        googlePolylines.push(poly)
      }
    }
  }
}

// 初始化高德地图
const initAMap = async (key = getRuntimeMapJsKey(), generation = mapInitGeneration) => {
  try {
    mapProviderType.value = 'amap'
    const mapJsKey = key
    if (!mapJsKey) {
      mapStatus.value = '未配置高德 JS Key。可先查看路线列表。'
      return
    }
    const AMap = await AMapLoader.load({
      key: mapJsKey,  // 高德地图Web端(JS API) Key
      version: '2.0',
      plugins: ['AMap.Marker', 'AMap.Polyline']
    })

    if (generation !== mapInitGeneration) return
    amapSdk = AMap
    // 创建地图实例
    map = new AMap.Map('amap-container', {
      zoom: 12,
      center: [116.397128, 39.916527], // 默认中心点(北京)
      viewMode: '2D',
      mapStyle: 'amap://styles/normal',
      // 开启 preserveDrawingBuffer 才能让 html2canvas 在 WebGL 下截屏成功！
      WebGLParams: {
        preserveDrawingBuffer: true
      }
    })

    // 添加景点标记
    renderedMapDay = dayIndex.value
    addAmapOverlays(AMap)
    renderAmapNearby(!!nearbyResults.value)

    mapStatus.value = ''
  } catch (error) {
    mapStatus.value = '底图未能加载，可先查看路线列表。'
    console.error('地图加载失败:', error)
    message.error(t('result.messages.mapLoadFailed'))
  }
}

const stopAmapTrace = () => {
  if (amapFrame) cancelAnimationFrame(amapFrame)
  amapFrame = 0
  if (amapTracer && map) map.remove(amapTracer)
  amapTracer = null
}

// A single short pulse travels along the returned road geometry, not a line between pins.
const traceAmapSegment = (path: RoutePoint[]) => {
  if (!amapSdk || !map || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const distances = [0]
  const correction = Math.cos(path[0][1] * Math.PI / 180)
  for (let i = 1; i < path.length; i++) distances.push(distances[i-1] +
    Math.hypot((path[i][0] - path[i-1][0]) * correction, path[i][1] - path[i-1][1]))
  const length = distances[distances.length - 1]
  if (!length) return
  const tracer = new amapSdk.Marker({
    position: path[0], anchor: 'center', zIndex: 490, bubble: true,
    content: '<div class="ot-map-tracer" aria-hidden="true"></div>',
  })
  amapTracer = tracer
  map.add(tracer)
  const started = performance.now()
  let i = 1
  const frame = (now: number) => {
    if (amapTracer !== tracer) return
    const progress = Math.min(1, (now - started) / 1700)
    if (progress >= 1) { stopAmapTrace(); return }
    const travelled = length * progress
    while (i < distances.length - 1 && distances[i] < travelled) i++
    const ratio = distances[i] > distances[i-1] ? (travelled-distances[i-1]) / (distances[i]-distances[i-1]) : 0
    const [a,b] = [path[i-1], path[i]]
    tracer.setPosition([a[0] + (b[0]-a[0])*ratio, a[1] + (b[1]-a[1])*ratio])
    amapFrame = requestAnimationFrame(frame)
  }
  amapFrame = requestAnimationFrame(frame)
}

// Keep enough room to see the actual route in the shorter, stacked phone map.
const amapFitPadding = (nearby = false) => window.matchMedia('(max-width: 720px)').matches
  ? [28, 24, 38, 24]
  : nearby ? [64, 54, 60, 54] : [65, 43, 67, 43]

const updateAmapFocus = (reframe = false) => {
  if (!map) return
  stopAmapTrace()
  const selected = activePin.value
  const route = focusedRoute.value
  const legIndex = route?.index
  for (const pin of amapPins) {
    pin.marker.setContent(buildMarkerContent(pin.indices, pin.hotel, selected))
    pin.marker.setzIndex(selected !== null && pin.indices.includes(selected) ? 420 : 210)
  }
  for (const entry of amapLines) {
    const focused = entry.index === legIndex
    const dim = selected !== null && !focused
    entry.outline.setOptions({ strokeWeight: focused ? 12 : 7, strokeOpacity: dim ? 0 : .96, zIndex: focused ? 110 : 60 })
    entry.line.setOptions({ strokeWeight: focused ? 7 : dim ? 3 : 4.5, strokeOpacity: dim ? (selected === 0 ? 0 : .26) : .94,
      strokeColor: dim ? mapPalette.mutedRoute : focused ? mapPalette.focusedRoute : mapPalette.route, zIndex: focused ? 120 : 64, showDir: focused })
  }
  if (reframe) {
    const line = amapLines.find(entry => entry.index === legIndex)?.line
    const pin = amapPins.find(entry => selected !== null && entry.indices.includes(selected))?.marker
    const layers = selected === null ? [...amapPins.map(p => p.marker), ...amapLines.map(l => l.line)]
      : [line, pin].filter(Boolean)
    if (layers.length) map.setFitView(layers, false, amapFitPadding(), 16)
    if (route) traceAmapSegment(route.leg.path)
  }
}

function clearAmapNearby() {
  if (map && amapNearbyPins.length) map.remove(amapNearbyPins.map(pin => pin.marker))
  amapNearbyPins = []
}

function renderAmapNearby(reframe = false) {
  if (!amapSdk || !map) return
  clearAmapNearby()
  const state = nearbyResults.value
  if (!state || activeSection.value !== 'map') return
  const category = nearbyMarkers[state.kind]
  for (const item of state.items) {
    if (!item.location) continue
    const button = document.createElement('button')
    button.type = 'button'
    button.className = 'ot-nearby-pin'
    button.dataset.kind = state.kind
    button.style.setProperty('--nearby-ink', category.ink)
    button.style.setProperty('--nearby-fill', category.fill)
    button.title = item.name
    button.setAttribute('aria-label', category.label + '：' + item.name)
    button.setAttribute('aria-pressed', String(selectedNearbyId.value === item.id))
    // All SVG markup is a local constant; provider text is assigned as plain text.
    button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + category.path +
      '" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    const label = document.createElement('span')
    label.className = 'ot-nearby-pin-label'
    label.textContent = item.name
    button.append(label)
    button.addEventListener('click', (event) => {
      event.stopPropagation()
      focusNearby(item.id, false)
    })
    const marker = new amapSdk.Marker({ position: [item.location.longitude, item.location.latitude],
      content: button, anchor: 'center', zIndex: selectedNearbyId.value === item.id ? 310 : 160 })
    amapNearbyPins.push({ id: item.id, marker, badge: button })
  }
  if (!amapNearbyPins.length) return
  const markers = amapNearbyPins.map(pin => pin.marker)
  map.add(markers)
  if (reframe) {
    const anchor = amapPins.find(pin => activePin.value !== null && pin.indices.includes(activePin.value))?.marker
    map.setFitView(anchor ? [anchor, ...markers] : markers, false, amapFitPadding(true), 16)
  }
}

function focusNearby(id: string, reframe = true) {
  if (!nearbyResults.value?.items.some(item => item.id === id)) return
  selectedNearbyId.value = selectedNearbyId.value === id ? null : id
  for (const pin of amapNearbyPins) {
    const active = selectedNearbyId.value === pin.id
    pin.badge.setAttribute('aria-pressed', String(active))
    pin.marker.setzIndex(active ? 310 : 160)
    if (active && reframe && map) {
      const station = amapPins.find(entry => activePin.value !== null && entry.indices.includes(activePin.value))?.marker
      map.setFitView(station ? [station, pin.marker] : [pin.marker], false, amapFitPadding(true), 16)
    }
  }
}

const addAmapOverlays = (AMap: any) => {
  const groups = new Map<string, {xy: RoutePoint; indices: number[]; hotel: boolean; name: string}>()
  mapStops.value.forEach((stop, index) => {
    if (!stop.location) return
    const xy: RoutePoint = [stop.location.longitude, stop.location.latitude]
    const key = xy.join(',')
    const group = groups.get(key)
    if (group) { group.indices.push(index); group.hotel ||= !!stop.hotel }
    else groups.set(key, {xy, indices:[index], hotel:!!stop.hotel, name:stop.name})
  })
  amapPins = [...groups.values()].map(({xy,indices,hotel,name}) => {
    const marker = new AMap.Marker({position:xy, anchor:'bottom-center', title:name, zIndex:210,
      content:buildMarkerContent(indices,hotel,activePin.value)})
    marker.on('click', () => selectFromMap(indices[0]))
    return {marker,indices,hotel}
  })
  amapLines = verifiedSegments.value.map(({index,leg}) => ({
    index, leg,
    outline: new AMap.Polyline({path:leg.path,strokeColor:'#fff',lineJoin:'round',lineCap:'round'}),
    line: new AMap.Polyline({path:leg.path,strokeColor:mapPalette.route,lineJoin:'round',lineCap:'round'}),
  }))
  const layers = [...amapLines.flatMap(entry => [entry.outline, entry.line]), ...amapPins.map(pin => pin.marker)]
  if (layers.length) map.add(layers)
  updateAmapFocus(true)
}
</script>
<style src="./reading.css"></style>
<style>
:root {
  --opentrip-map-accent: #d76e42;
  --opentrip-map-accent-strong: #a14625;
  --opentrip-map-surface: rgba(17, 29, 38, 0.96);
  --opentrip-map-border: rgba(215, 110, 66, 0.35);
  --opentrip-map-text-main: #f6fbff;
  --opentrip-map-text-sub: rgba(240, 246, 252, 0.72);
}

.ot-map-pin{position:relative;display:grid;justify-items:center;padding-bottom:8px;cursor:pointer;isolation:isolate;--pin:#e5f5ff;--pin-edge:#598db8}
.ot-map-pin.is-hotel{--pin:#dceeff}
.ot-map-pin.is-selected{--pin:#0b5366;--pin-edge:#0b5366}
.ot-map-pin.is-selected .ot-map-pin__badge{color:#fff}
.ot-map-pin__badge{position:relative;display:inline-flex;align-items:center;justify-content:center;gap:3px;min-width:32px;height:32px;padding-inline:6px;
  border:1.5px solid var(--pin-edge);border-radius:14px;background:var(--pin);color:#153e61;box-shadow:0 0 0 2px #fff,0 3px 8px #385d833d;font:800 14px/1 system-ui;white-space:nowrap}
.ot-map-pin__badge::after{content:'';position:absolute;left:50%;bottom:-6px;width:8px;height:8px;transform:translateX(-50%) rotate(45deg);
  background:var(--pin);border:solid var(--pin-edge);border-width:0 1.5px 1.5px 0}
.ot-map-pin.is-selected .ot-map-pin__badge{min-width:42px;height:42px;font-size:18px;animation:ot-pin-in 380ms cubic-bezier(.2,.9,.3,1.25)}
.ot-map-pin__name{position:absolute;bottom:calc(100% + 5px);left:50%;transform:translateX(-50%);max-width:min(180px,55vw);width:max-content;
  padding:5px 9px;border-radius:7px;background:#f0f9ff;color:#153e61;border:1px solid #8cb6d5;box-shadow:0 2px 9px #385d832b;
  white-space:nowrap;text-overflow:ellipsis;overflow:hidden;font:700 12px/1.35 system-ui,sans-serif;pointer-events:none}
.ot-map-pin__beacon{display:none}
.ot-map-pin.is-selected .ot-map-pin__beacon{display:block;position:absolute;left:50%;top:calc(50% - 4px);width:45px;height:45px;border-radius:50%;
  border:2px solid #69b6e9;transform:translate(-50%,-50%);opacity:0;animation:ot-pin-pulse 850ms ease-out}
.ot-map-tracer{width:13px;height:13px;border:3px solid white;border-radius:50%;background:#4b9dd8;box-shadow:0 0 0 4px #82c5f382;pointer-events:none}
@keyframes ot-pin-in{from{transform:scale(.78)}to{transform:scale(1)}}
@keyframes ot-pin-pulse{from{opacity:.76;transform:translate(-50%,-50%) scale(.76)}to{opacity:0;transform:translate(-50%,-50%) scale(1.68)}}
@media(prefers-reduced-motion:reduce){.ot-map-pin.is-selected :is(.ot-map-pin__beacon,.ot-map-pin__badge){animation:none}}
.ot-map-selection{display:flex;align-items:center;justify-content:space-between;gap:8px 16px;padding:8px 14px;border-block:1px solid #d8e5f3;background:#eef5ff}
.ot-map-selection strong,.ot-map-selection small{display:block;color:#193c66}
.ot-map-selection small{font-size:12px}
.ot-roadbook .ot-map-workspace .ot-route-step.is-active{border-top-color:#85bceb;background:#edf7ff}
.ot-roadbook .ot-map-workspace .ot-stop i{background:#dcefff;color:#153e61;border:1px solid #a1c5e1}
.ot-roadbook .ot-map-workspace .ot-route-step.is-active .ot-stop i{background:#bfe7ff;border-color:#598db8}
.ot-map-selection .ot-lite{flex:none;min-height:35px}
@media(max-width:690px){.ot-map-selection .ot-lite{min-height:44px}}
.opentrip-map-tooltip {
  max-width: min(320px, calc(100vw - 40px));
  background: transparent;
  border: none;
  box-shadow: none;
  padding: 0;
  color: var(--opentrip-map-text-main);
  pointer-events: none;
}

.opentrip-map-tooltip__line {
  margin: 0;
  font-size: 12px;
  line-height: 1.45;
  color: #ffd6c7 !important;
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.85);
  background-color: rgba(0, 0, 0, 0.05);
  white-space: nowrap;
}

.opentrip-map-tooltip__line + .opentrip-map-tooltip__line {
  margin-top: 2px;
}

.opentrip-map-tooltip__line--title {
  font-size: 15px;
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.85);
  font-weight: 700;
  color: #ffffff !important;
}

#amap-container .amap-info-content {
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  padding: 0 !important;
}

#amap-container .amap-info-sharp {
  display: none !important;
}
</style>

<style scoped>
.ot .ot-roadbook dialog.ot-anchor-dialog {
  position:fixed;inset:auto;left:50%;top:calc(var(--ot-anchor-vtop, 0px) + var(--ot-anchor-vh, 100dvh) / 2);
  transform:translate(-50%,-50%);box-sizing:border-box;width:min(460px,calc(100% - 24px));
  max-height:calc(var(--ot-anchor-vh, 100dvh) - 24px);overflow:hidden;margin:0;padding:0;
  background:#fff;border:1px solid var(--web-edge);border-radius:15px;
  font-size:13px;line-height:1.45;color:var(--web-ink);box-shadow:0 20px 56px #10294245;
}
.ot-anchor-dialog::backdrop {background:#10294266}
.ot-anchor-form {
  display:grid;grid-template-rows:auto minmax(0,1fr) auto;
  max-height:calc(var(--ot-anchor-vh, 100dvh) - 26px);
}
.ot-anchor-heading,.ot-anchor-fields,.ot-anchor-footer {padding:10px 14px}
.ot-anchor-heading,.ot-anchor-footer {background:#f5faff}
.ot-anchor-heading {border-bottom:1px solid var(--web-edge)}
.ot-anchor-heading h2 {margin:0;font-size:18px;line-height:1.3;color:var(--web-ink)}
.ot-anchor-heading h2:focus:not(:focus-visible) {outline:none}
.ot-anchor-heading small,.ot-anchor-footer p {color:var(--web-muted)}
.ot-anchor-fields {min-height:0;overflow:auto;overscroll-behavior:contain}
.ot-anchor-fields fieldset {min-inline-size:0;margin:0;padding:0;border:0}
.ot-anchor-footer {border-top:1px solid var(--web-edge)}
.ot-anchor-footer p {margin:0 0 5px;overflow-wrap:anywhere}
.ot-anchor-footer .ot-anchor-error {color:#9a2a27}
.ot-anchor-dialog .ot-primary:disabled {opacity:.55;cursor:not-allowed}
</style>
