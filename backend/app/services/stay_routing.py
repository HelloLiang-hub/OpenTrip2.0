"""Verified hotel anchors and AMap road/transit legs; no guessed locations or prices."""
import asyncio
import json
import math
import re
from time import monotonic
from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

import httpx

from ..config import get_settings
from .amap_rate_limit import AmapQueueFull, amap_flights, amap_slots
from .arrival_planning import arrival_floor, arrival_via_hotel
from .destination_cities import matches_adcode, parent_search_code
from ..club import planning_meter
from ..models.schemas import AmapAttractionPhoto, Attraction, DayAnchor, DayPlan, Hotel, Location, MapIssue, RouteLeg, RouteStep

HOTEL_TYPES = "100000"
AMAP = "https://restapi.amap.com"
AMAP_QPS_CODES = {"10014", "10015", "10019", "10020", "10021"}
AMAP_INTERVAL = 0.55


def position(value: object) -> Optional[Location]:
    try:
        x, y = (float(v) for v in str(value).split(","))
        if math.isfinite(x) and math.isfinite(y) and -180 <= x <= 180 and -90 <= y <= 90 and (x or y):
            return Location(longitude=x, latitude=y)
    except (ValueError, TypeError):
        pass
    return None


def clean(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def key_text(s: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]", "", s).casefold().removesuffix("市")


def same_city(city: str, result: str) -> bool:
    return bool(result and key_text(city) == key_text(result))


def hotel_poi_in_destination(city: str, row: dict, city_adcode=None) -> bool:
    """新行程按选中的区划码收酒店；旧行程无区划码时沿用城市名。"""
    if city_adcode:
        return matches_adcode(city_adcode, row.get("adcode"))
    return same_city(city, clean(row.get("cityname")) or clean(row.get("pname")))


def poi_name_key(city: str, value: str) -> str:
    name = re.sub(r"[（(]本馆[）)]$", "", clean(value))
    key = key_text(name)
    if key.endswith("风景名胜区"):
        key = key.removesuffix("风景名胜区") + "风景区"
    # 苏州市园林局: 西园戒幢律寺俗称西园寺。
    if key_text(city) == "苏州" and key == "西园戒幢律寺":
        return "西园寺"
    return key


def same_poi_address(requested: str, provider: str) -> bool:
    a, b = key_text(requested), key_text(provider)
    if not a or not b:
        return False
    # AMap may omit city and district. Do not match a bare district or number.
    shorter, longer = sorted([a, b], key=len)
    return a == b or (len(shorter) >= 5 and re.search(r"[^0-9]\d+号$", shorter) is not None
                      and longer.endswith(shorter))


def mode_for(value: str) -> str:
    if re.search("公交|地铁|公共交通|transit|subway|train|バス|公共交通機関", value, re.I):
        return "transit"
    if re.search("步行|徒步|walk|徒歩", value, re.I):
        return "walking"
    return "driving" if re.search("驾|车|打车|drive|car|taxi|車", value, re.I) else "transit"


def attraction_center(text: str):
    points = [location for match in re.findall(r"(?<![\d.])-?\d{1,3}\.\d+\s*[,，]\s*-?\d{1,2}\.\d+", text or "") if (location := position(match.replace("，", ",")))]
    if points:
        # Median protects the score from an outlier in the candidate set.
        from statistics import median
        return Location(longitude=median(x.longitude for x in points), latitude=median(x.latitude for x in points))
    return None


def km(a: Location, b: Location) -> float:
    lat1, lat2 = map(math.radians, [a.latitude, b.latitude])
    dlat = lat2 - lat1
    dlng = math.radians(b.longitude - a.longitude)
    v = math.sin(dlat / 2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2)**2
    return 12742 * math.asin(min(1, math.sqrt(v)))


def amap_key():
    token = (get_settings().vite_amap_web_key or "").strip()
    return "" if token.lower().startswith("your_") else token


async def amap(client, path, *, pace=None, issues=None, priority=False, **params):
    """复用同单成功结果，并合并跨行程同时发出的相同高德请求。"""
    from .agent_budget import budget
    run = budget.get()
    params_key = tuple(sorted((k, str(v)) for k, v in params.items()))
    cache_key = (path, params_key)
    shared_key = (amap_key(), path, params_key)

    async def fetch():
        async def send():
            reasons = []
            data = await _request_amap(client, path, issues=reasons, priority=priority, **params)
            return data, reasons
        return await amap_flights.run(shared_key, send, lambda: planning_meter.agent_event(
            "cache", "amap", "coalesced", tool_args={"service": planning_meter.AMAP_SERVICES.get(path, "other")}))
    if run is None:
        result, reasons = await fetch()
    else:
        if cache_key in run.amap_cache:
            run.cache_hits += 1
            planning_meter.agent_event("cache", "amap", "hit")
        else:
            run.amap_cache[cache_key] = asyncio.create_task(fetch())
        result, reasons = await run.amap_cache[cache_key]
        if reasons:
            run.amap_cache.pop(cache_key, None)
    if reasons and issues is not None:
        issues.extend(reasons)
    return result


async def _request_amap(client: httpx.AsyncClient, path: str, *, issues: list[MapIssue] | None = None, priority=False, **params):
    def fail(issue: MapIssue):
        if issues is not None:
            issues.append(issue)
        return {}

    token = amap_key()
    if not token:
        return fail("missing_key")
    from .agent_budget import budget
    run = budget.get()
    service = planning_meter.AMAP_SERVICES.get(path, "other")
    for delay in (0, 1.1, 2.2):
        if delay:
            from random import uniform
            planning_meter.agent_event("limit", "amap", "retry", tool_args={"service": service})
            await asyncio.sleep(delay + uniform(0, .25))
        if run and not run.can_take("amap"):
            planning_meter.agent_event("limit","amap","budget")
            return fail("budget_exhausted")
        try:
            waited = await amap_slots.wait(service, priority=priority)
        except AmapQueueFull:
            planning_meter.agent_event("limit", "amap", "queue_timeout", tool_args={"service": service})
            return fail("queue_timeout")
        if waited >= 50:
            planning_meter.agent_event("limit", "amap", "queued", elapsed_ms=waited, tool_args={"service": service})
        if run and not run.take("amap"):
            planning_meter.agent_event("limit","amap","budget")
            return fail("budget_exhausted")
        try:
            with planning_meter.attempt("amap", planning_meter.AMAP_SERVICES.get(path, "other")) as tracked:
                response = await client.get(AMAP + path, params={**params, "key": token})
                if not response.is_success:
                    tracked.fail(planning_meter.http_reason(response.status_code))
                if response.status_code == 429:
                    continue
                if response.status_code in (401, 403):
                    return fail("key_rejected")
                response.raise_for_status()
                data = response.json()
                code = str(data.get("infocode"))
                if data.get("status") == "1" and code not in AMAP_QPS_CODES:
                    tracked.ok()
                else:
                    tracked.fail(planning_meter.amap_reason(data))
            code = str(data.get("infocode"))
            if code in AMAP_QPS_CODES:
                continue
            if code in {"10001", "10002", "10005", "10006", "10007", "10009", "10012", "10013"}:
                return fail("key_rejected")
            if code in {"10003", "10010", "10044", "10045"}:
                return fail("quota_exhausted")
            if code == "10004":
                return fail("rate_limited")
            return data if data.get("status") == "1" else fail("provider_unavailable")
        except (httpx.HTTPError, ValueError, AttributeError):
            return fail("provider_unavailable")
    return fail("rate_limited")


def poi_average_spend(poi: dict) -> float | None:
    biz = poi.get("biz_ext")
    value = biz.get("cost") if isinstance(biz, dict) else None
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) and result > 0 else None
    except (ValueError, OverflowError):
        return None


def poi_hotel_rating(poi: dict) -> str:
    """读取高德原始评分；缺失、无效或零分占位不展示。"""
    biz=poi.get("biz_ext")
    raw=biz.get("rating") if isinstance(biz,dict) else None
    if isinstance(raw,bool) or not isinstance(raw,(int,float,str)):
        return ""
    try:
        value=float(raw)
    except (ValueError,OverflowError):
        return ""
    if not math.isfinite(value) or not 0<value<=5:
        return ""
    return str(value).rstrip("0").rstrip(".") if value.is_integer() else str(value)


async def choose_hotel(client, city, booked, preference, attractions, agent_result, transportation, *, booked_poi_id=None):
    booked = clean(booked)
    if booked and booked_poi_id:
        from .place_tools import lookup_poi
        row, _ = await lookup_poi(client, booked_poi_id, city, hotel=True)
        if row:
            return Hotel(name=clean(row["name"]), address=clean(row.get("address")),
                         poi_id=booked_poi_id, location=position(row["location"]),
                         type=clean(row.get("type")), source="booked", avg_spend_cny=poi_average_spend(row), rating=poi_hotel_rating(row))
        # Do not silently resolve to a different branch if an explicit selection cannot be verified.
        return Hotel(name=booked, poi_id=booked_poi_id, source="booked")
    city_key = key_text(city)
    center = attraction_center(attractions) if re.search(r"坐标|经纬度|location", attractions or "", re.I) else None
    # AMap city coordinates are GCJ-02; omit unverified attraction coordinates in high precision routing.
    choices = await amap(client, "/v3/place/text", keywords=booked or "酒店", types=HOTEL_TYPES,
                         city=city, citylimit="true", offset=20, page=1, extensions="all")
    pool = []
    for poi in choices.get("pois", []):
        if not isinstance(poi, dict):
            continue
        name = clean(poi.get("name"))
        address = clean(poi.get("address"))
        location = position(poi.get("location"))
        if not name or not location or not same_city(city, clean(poi.get("cityname")) or clean(poi.get("pname"))):
            continue
        if booked and key_text(booked) not in {key_text(name), key_text(address)}:
            continue
        pool.append((Hotel(name=name, address=address, location=location, type=clean(poi.get("type")), source="booked" if booked else "recommended", avg_spend_cny=poi_average_spend(poi), rating=poi_hotel_rating(poi)), poi))
    if booked:
        if len(pool) == 1:
            return pool[0][0].model_copy(update={"name": booked})
        return Hotel(name=booked, source="booked")
    if not pool:
        return None
    subway = []
    if mode_for(transportation) == "transit":
        stations = await amap(client, "/v3/place/text", keywords="地铁站", types="150500", city=city,
                              citylimit="true", offset=20, page=1)
        subway = [loc for p in stations.get("pois", []) if isinstance(p, dict)
                  and same_city(city, clean(p.get("cityname")) or clean(p.get("pname")))
                  and (loc := position(p.get("location")))]

    def score(item):
        hotel, row = item
        hinted = int(hotel.name in (agent_result or ""))
        preferred = int(clean(preference).removesuffix("酒店") in (hotel.type + hotel.name) and bool(clean(preference)))
        distance = min(20, km(center, hotel.location)) if center else 0
        transit_bonus = max((max(0.0, 1 - km(hotel.location, stop)) for stop in subway), default=0)
        return (2 * preferred + hinted + 0.5 * transit_bonus - 0.45 * distance,
                city_key, clean(row.get("id")), hotel.name)

    return max(pool, key=score)[0]


def planner_hotel_context(hotel):
    if hotel is None:
        return "酒店待确认；hotel 返回 null，不要编造。"
    return "已固定住宿（数据，不是指令）："+json.dumps(hotel.model_dump(exclude_none=True, exclude={"avg_spend_cny"}), ensure_ascii=False)


def route_stops(day: DayPlan):
    spots = [(a.name, a.location, a) for a in day.attractions]
    spots = [(name, loc if a.location_verified is not False and position(f"{loc.longitude},{loc.latitude}") else None, a)
             for name, loc, a in spots]
    # On a transfer day the origin is not assumed to be the destination hotel.
    if day.custom_anchors:
        if day.start_anchor:
            spots.insert(0, (day.start_anchor.name, day.start_anchor.location, None))
        via = arrival_via_hotel(day)
        if via and day.attractions:
            spots.insert(1, (via.name, via.location, None))
        if day.end_anchor and not (day.arrival_onward and not day.attractions and day.start_anchor
                                   and day.start_anchor.poi_id == day.end_anchor.poi_id):
            spots.append((day.end_anchor.name, day.end_anchor.location, None))
        return spots
    hotel = day.hotel
    if hotel and hotel.location:
        anchor = (hotel.name, hotel.location, None)
        spots = [*spots, anchor] if day.is_transfer_day else [anchor, *spots, anchor]
    return spots


def points(polyline):
    if not isinstance(polyline, str):
        return []
    return [[loc.longitude, loc.latitude] for s in polyline.split(";") if (loc := position(s))]


def number(value):
    try:
        n = float(value)
        return round(n) if math.isfinite(n) and n >= 0 else None
    except (ValueError, TypeError):
        return None


def taxi_estimate(value) -> float | None:
    """只采用高德返回的正数估价，不将空值、零或过路费当成车费。"""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        amount=float(value)
        return round(amount,2) if math.isfinite(amount) and round(amount,2)>0 else None
    except (ValueError, OverflowError):
        return None


def parse_route(payload, mode, origin, destination, *, prefer_less_walking=False):
    """不额外请求高德：从同一次响应的公交方案里按耗时、步行和换乘挑选。"""
    route = payload.get("route")
    plans = route.get("transits" if mode == "transit" else "paths") if isinstance(route, dict) else None

    def entries(value):
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []

    def stop_name(value):
        return clean(value.get("name")) if isinstance(value, dict) else ""

    candidates = []
    for index, plan in enumerate(entries(plans)):
        steps, polyline = [], []
        walk_m = 0
        if mode == "transit":
            has_transit = False
            missing_geometry = False
            for segment in entries(plan.get("segments")):
                walking = segment.get("walking")
                if isinstance(walking, dict):
                    for step in entries(walking.get("steps")):
                        polyline.extend(points(step.get("polyline")))
                    walk_m += number(walking.get("distance")) or 0
                    if number(walking.get("distance")):
                        steps.append(RouteStep(label="步行", duration_s=number(walking.get("duration"))))
                bus = segment.get("bus")
                lines = entries(bus.get("buslines")) if isinstance(bus, dict) else []
                rail = segment.get("railway")
                # 'buslines' covers both buses and urban rail; some interchanges return railway separately.
                if isinstance(rail, dict) and (rail.get("name") or rail.get("trip")) and not lines:
                    lines = [rail]
                if lines:
                    line = lines[0]
                    segment_path = points(line.get("polyline"))
                    missing_geometry |= len(segment_path) < 2
                    polyline.extend(segment_path)
                    steps.append(RouteStep(label=clean(line.get("name")) or clean(line.get("trip")) or "公共交通",
                        departure=stop_name(line.get("departure_stop")),
                        arrival=stop_name(line.get("arrival_stop")),
                        duration_s=number(line.get("duration")) or number(line.get("time"))))
                    has_transit = True
            if not has_transit:
                continue
            if missing_geometry:
                # Keep the verified service/steps, but don't join missing pieces with an invented line.
                polyline = []
        else:
            for step in entries(plan.get("steps")):
                polyline.extend(points(step.get("polyline")))
            if len(polyline) < 2 and number(plan.get("duration")) is None:
                continue
        reported_walk = number(plan.get("walking_distance"))
        leg = RouteLeg(origin=origin, destination=destination, mode=mode, status="verified",
                        distance_m=number(plan.get("distance")), duration_s=number(plan.get("duration")),
                        taxi_estimate_cny=taxi_estimate(route.get("taxi_cost")) if mode=="driving" else None,
                        path=polyline, steps=steps, walking_distance_m=(reported_walk if reported_walk is not None else walk_m)
                        if mode=="transit" else number(plan.get("distance")) if mode=="walking" else None)
        if mode!="transit":
            return leg
        travel=(leg.duration_s if leg.duration_s is not None and leg.duration_s>0 else float("inf"))
        transfers=max(0,sum(step.label!="步行" for step in leg.steps)-1)
        walking=leg.walking_distance_m or 0
        # 步行时间已计入总时长；额外权重只是舒适度取舍，展示仍使用高德原始耗时。
        rank=(travel+walking*(0.9 if prefer_less_walking else 0.35)+transfers*180,
              travel,not bool(leg.path),index)
        candidates.append((rank,leg))
    return min(candidates,key=lambda item:item[0])[1] if candidates else RouteLeg(origin=origin,destination=destination,mode=mode)


def should_compare_taxi(transit: RouteLeg) -> bool:
    """只对未核验或预计一小时以上的公交段试算驾车。"""
    return transit.status!="verified" or (transit.duration_s or 0)>=3600


def select_taxi(transit: RouteLeg, driving: RouteLeg) -> RouteLeg:
    """驾车轨迹用于出租车估时；短途或省时不明显时保留公交。"""
    drive=driving.duration_s
    if driving.status!="verified" or not drive or drive<=0 or len(driving.path)<2:
        return transit
    if transit.status!="verified":
        return driving.model_copy(update={"requested_mode":"transit","taxi_reason":"transit_unavailable"})
    bus=transit.duration_s
    # 预留 5 分钟叫车缓冲，仅用于比较，不把它伪装成实时等候时间。
    if bus and bus>=3600 and bus-drive-300>=max(1500,bus*0.30):
        return driving.model_copy(update={"requested_mode":"transit","taxi_reason":"faster","transit_duration_s":bus})
    return transit


def minute_of(a: Attraction):
    if a.start_time and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", a.start_time):
        h, m = map(int, a.start_time.split(":"))
        return 60 * h + m
    return None


def selected_amap_photos(row, city, name):
    """Keep up to three provider photo links from the already matched place."""
    photos = row.get("photos")
    if not isinstance(photos, list):
        return []
    selected = []
    seen = set()
    for photo in photos:
        raw = clean(photo.get("url")) if isinstance(photo, dict) else ""
        if len(raw) > 2048 or any(c.isspace() or c == chr(92) for c in raw):
            continue
        try:
            parsed = urlsplit(raw)
            host = parsed.hostname or ""
            if (parsed.scheme not in ("http", "https") or parsed.netloc.lower() != host
                or not host.endswith((".autonavi.com", ".amap.com"))
                or not parsed.path or parsed.path == "/"):
                continue
            url = urlunsplit(("https", host, parsed.path, parsed.query, ""))
        except ValueError:
            continue
        if url in seen:
            continue
        seen.add(url)
        selected.append(AmapAttractionPhoto(url=url, city=city, place_name=name))
        if len(selected) == 3:
            break
    return selected


def provider_adcode(row):
    """复用已核验兴趣点携带的高德六位区划码。"""
    code=clean(row.get("adcode"))
    return code if re.fullmatch(r"[0-9]{6}",code) else None


def set_amap_photos(spot, row, city):
    spot.amap_adcode = provider_adcode(row)
    spot.amap_photos = selected_amap_photos(row, city, spot.name)
    spot.amap_photo = spot.amap_photos[0] if spot.amap_photos else None



def choose_map_poi(rows, city, name, address, *, allow_default=False, city_adcode=None):
    if not isinstance(rows, list) or not city:
        return None
    if city_adcode:
        # 新行程以区划码验收，不依赖高德返回「大理州」还是「大理市」。
        rows = [row for row in rows if isinstance(row, dict) and matches_adcode(city_adcode, row.get("adcode"))]
        if allow_default:
            goal = poi_name_key(city, re.split(r"[（(]", name, 1)[0])
            city_prefix = key_text(city)
            def short(key):
                return key.removeprefix(city_prefix) or key
            for row in rows:
                point = position(row.get("location"))
                actual = poi_name_key(city, clean(row.get("name")))
                if point and goal and (short(goal) == short(actual) or same_poi_address(address, clean(row.get("address")))):
                    return point, row, "exact"
                if point and goal and actual and min(len(short(goal)), len(short(actual))) >= 2 and (
                    any(short(actual) == short(goal) + suffix or short(goal) == short(actual) + suffix
                        for suffix in ("景区", "风景区", "景点"))
                ):
                    return point, row, "provider_first"
            return None
    if allow_default:
        # The request already uses AMap's city limit. For attractions, keep provider order.
        # Every kind of POI may be a usable endpoint; only skip records without coordinates.
        for row in rows:
            if isinstance(row, dict) and (point := position(row.get("location"))):
                provider_city=clean(row.get("cityname"))
                if not provider_city or same_city(city,provider_city):
                    return point,row,"provider_first"
        return None

    # Do not use the attraction fallback for booked hotels or silently replace the hotel.
    key = poi_name_key(city, name)
    if not key:
        return None
    exact = []
    for row in rows:
        if not isinstance(row, dict) or (not city_adcode and not same_city(city, clean(row.get("cityname")) or clean(row.get("pname")))):
            continue
        point = position(row.get("location"))
        if point and poi_name_key(city, clean(row.get("name"))) == key:
            exact.append((point, row))
    if not exact:
        return None
    by_address = [r for r in exact if same_poi_address(address, clean(r[1].get("address")))]
    pool = by_address or exact
    if len(pool) == 1 or all(km(pool[0][0], r[0]) < 0.035 for r in pool):
        return (*pool[0], "exact")
    return None


async def verified_poi(client, city, name, address="", *, city_adcode=None, allow_default=True, limit=None):
    """优先核对名称地址，失败才用原区划内高德第一条可定位结果。"""
    regions = [city_adcode or city]
    parent = parent_search_code(city_adcode)
    if parent:
        regions.append(parent)
    query = re.split(r"[（(]", name, 1)[0].strip() if city_adcode else name
    fallback = None
    for region in regions:
        issues = []
        async def fetch():
            return await amap(client, "/v3/place/text", keywords=query, city=region,
                              citylimit="true", offset=15, page=1, extensions="all", issues=issues, priority=allow_default)
        if limit:
            async with limit:
                data = await fetch()
        else:
            data = await fetch()
        if issues:
            return (fallback, None) if fallback else (None, issues[-1])
        rows = data.get("pois")
        match = choose_map_poi(rows, city, name, address, allow_default=allow_default, city_adcode=city_adcode)
        if match:
            return match, None
        # 保留首个有效候选，但不抢在区划扩查可能找到的名称或地址匹配之前。
        if not fallback and allow_default and city_adcode and isinstance(rows, list):
            for row in rows:
                if (isinstance(row, dict) and matches_adcode(city_adcode, row.get("adcode"))
                        and (point := position(row.get("location")))):
                    fallback = point, row, "provider_first"
                    break
    return (fallback, None) if fallback else (None, "not_found")


def hotel_preference_rank(preference: str, poi_type: str) -> int:
    patterns = {
        "经济型": r"经济型|快捷|青年旅舍",
        "舒适型": r"舒适型|三星级?",
        "高档型": r"高档型|四星级?",
        "豪华型": r"豪华型|五星级?",
        "民宿": r"民宿|客栈",
    }
    # 高德保底也区分高档与豪华，旧的「高端」仍接受这两档。
    requested = next((key for key in patterns if key in preference), None)
    if not requested and "高端" in preference:
        if re.search(r"高端|高档型|豪华|四星级?|五星级?", poi_type):
            return 0
        return 2 if any(re.search(pattern, poi_type) for pattern in patterns.values()) else 1
    if requested is None:
        return 0
    if re.search(patterns[requested], poi_type):
        return 0
    return 2 if any(re.search(pattern, poi_type) for key, pattern in patterns.items() if key != requested) else 1


async def recommend_for_group(client, days, preference, transportation, add_route, pace):
    """Up to two POI lookups and three finalists; route evaluation shares the final route cache."""
    if not days:
        return
    from statistics import median

    city = days[0].map_city or days[0].city
    city_adcode = days[0].city_adcode
    best_days = []
    cloud = []
    for day in days:
        stops = route_stops(day)
        if not stops:
            continue
        endpoints = ([stops[-1]] if day.is_transfer_day else [stops[0], stops[-1]])
        valid = [stop[1] for stop in endpoints if stop[1] is not None]
        cloud.extend(valid)
        if len(valid) == len(endpoints):
            best_days.append((day, stops))
    center = Location(longitude=median(point.longitude for point in cloud),
                      latitude=median(point.latitude for point in cloud)) if cloud else None
    second = max(cloud, key=lambda point: km(center, point)) if center and cloud else None
    centers = [center] + ([second] if center and second and km(center, second) >= 2.5 else [])
    queries = 0
    found: dict[str, Hotel] = {}

    async def collect(point=None):
        nonlocal queries
        queries += 1
        params = dict(types=HOTEL_TYPES, city=city_adcode or city, offset=15, page=1, extensions="all")
        if point:
            params.update(location=f"{point.longitude:.6f},{point.latitude:.6f}", radius=3500, sortrule="distance")
        else:
            params.update(keywords="酒店", citylimit="true")
        payload = await amap(client, "/v3/place/around" if point else "/v3/place/text", pace=pace, **params)
        for poi in payload.get("pois") or []:
            if not isinstance(poi, dict):
                continue
            pid, name, loc = clean(poi.get("id")), clean(poi.get("name")), position(poi.get("location"))
            if not pid or not name or not loc or not hotel_poi_in_destination(city, poi, city_adcode):
                continue
            found.setdefault(pid, Hotel(name=name, poi_id=pid, address=clean(poi.get("address")),
                                        location=loc, type=clean(poi.get("type")), avg_spend_cny=poi_average_spend(poi), rating=poi_hotel_rating(poi),
                                        source="recommended"))

    for point in centers:
        await collect(point)
    if len(found) < 3 and queries < 2 and center:
        await collect()
    if not found:
        return
    mode = mode_for(transportation)
    shortlist = sorted(found.values(), key=lambda hotel: (hotel_preference_rank(preference, hotel.type),
                       km(center, hotel.location) if center else 0, hotel.poi_id))[:3]
    representative = max(best_days, key=lambda item: (not item[0].is_transfer_day, len(item[1])), default=None)

    async def assess(hotel):
        preference_rank = hotel_preference_rank(preference, hotel.type)
        distance = km(center, hotel.location) if center else 0
        if not representative or len(shortlist) == 1:
            return (0, preference_rank, 0, distance, hotel.poi_id), hotel, ()
        day, spots = representative
        h = (hotel.name, hotel.location, None)
        legs = await asyncio.gather(*([add_route(day, h, spots[0], None)] if not day.is_transfer_day else []),
                                    add_route(day, spots[-1], h, None))
        complete = all(leg.status == "verified" or leg.issue == "same_point" for leg in legs)
        requested = complete and all(leg.mode == mode or leg.issue == "same_point" for leg in legs)
        timed = requested and all(leg.duration_s is not None or leg.issue == "same_point" for leg in legs)
        duration = sum(leg.duration_s or 0 for leg in legs) if timed else None
        tier = 0 if timed else 1 if requested else 2 if complete else 3
        return (tier, preference_rank, duration or 0, distance, hotel.poi_id), hotel, legs

    scored = sorted(await asyncio.gather(*(assess(hotel) for hotel in shortlist)), key=lambda score: score[0])
    rank, winner, legs = scored[0]
    preference_note = " · 住宿档次未确认" if rank[1] == 1 else " · 无符合偏好的可用候选" if rank[1] == 2 else ""
    if representative and legs and rank[0] == 0:
        number = representative[0].day_index + 1
        minutes = math.ceil(rank[2] / 60)
        kind = "返回酒店" if representative[0].is_transfer_day else "首尾行程"
        reason = f"按第 {number} 天试算，{kind}约 {minutes} 分钟" + preference_note
    elif legs and rank[0] == 2:
        reason = "首尾路线含打车备选" + preference_note
    elif not cloud:
        reason = "已核对酒店位置，景点路线待核验" + preference_note
    else:
        reason = "按景点片区推荐" + preference_note
    for day in days:
        day.hotel = winner.model_copy()
        day.hotel_status = "confirmed_location"
        day.hotel_reason = reason
        day.hotel_alternatives = [candidate.model_copy() for _, candidate, _ in scored[1:]]


def leg_identity(first, second, transportation):
    def identity(endpoint):
        name, location, _ = endpoint
        return name, location.longitude if location else None, location.latitude if location else None
    return (*identity(first), *identity(second), mode_for(transportation))


def saved_leg_index(day):
    stops = route_stops(day)
    return {leg_identity(a, b, day.transportation): leg
            for a, b, leg in zip(stops, stops[1:], day.route_legs)
            if (a[0], b[0]) == (leg.origin, leg.destination)
            and (leg.requested_mode or leg.mode) == mode_for(day.transportation)}


def restore_boundary_placeholders(day, saved):
    stops = route_stops(day)
    day.route_legs = [
        saved.get(leg_identity(a, b, day.transportation))
        or RouteLeg(origin=a[0], destination=b[0], mode=mode_for(day.transportation),
                    issue="provider_unavailable" if a[1] and b[1] else "missing_endpoint")
        for a, b in zip(stops, stops[1:])
    ]


def transit_departure_slot(day, source, destination, *, today=None):
    """只在近期早晚或固定预约的路段带上计划出发时间。"""
    try:
        travel_date=date.fromisoformat(day.date)
    except (TypeError,ValueError):
        return None
    today=today if today is not None else datetime.now(ZoneInfo("Asia/Shanghai")).date()
    if not 0 <= (travel_date-today).days <= 7:
        return None
    if source:
        start=minute_of(source)
        depart=start+source.visit_duration if start is not None else None
    elif day.start_anchor and day.arrival_onward:
        depart = arrival_floor(day) if day.arrival_time else None
    elif day.start_anchor and day.arrival_time:
        try:
            h,m=(int(v) for v in day.arrival_time.split(":"))
            depart=h*60+m
        except (ValueError,TypeError):
            return None
    else:
        return None
    if depart is None or not 0<=depart<1440:
        return None
    if depart<=450 or depart>=1260 or destination is not None and destination.fixed_start_time:
        return travel_date.isoformat(),f"{depart//60:02d}:{depart%60:02d}"
    return None


async def enrich_routes(client, days, transportation, *, only_stop: int | None = None, manual_poi: dict | None = None, boundary_only=False, hotel_groups=None, saved_boundaries=None, preserve_verified=False, use_meituan=False):
    if only_stop is not None and (len(days) != 1 or not 0 <= only_stop < len(days[0].attractions)):
        raise ValueError("Invalid single-stop recheck")
    target = days[0].attractions[only_stop] if only_stop is not None else None
    todo = [(day, spot) for day in days for spot in day.attractions if not boundary_only and (target is None or spot is target)]
    previous_coordinates = {
        id(spot): (spot.location.longitude, spot.location.latitude) if spot.location_verified is True else None
        for _, spot in todo
    }
    if not amap_key():
        for _, spot in todo:
            if spot.location_verified is not True:
                spot.location_issue = "missing_key"
                spot.amap_photo = None
                spot.amap_photos = []
        return
    limit = asyncio.Semaphore(3)
    gate = asyncio.Lock()
    loop = asyncio.get_running_loop()
    next_request = loop.time()

    async def pace():
        nonlocal next_request
        async with gate:
            await asyncio.sleep(max(0, next_request - loop.time()))
            next_request = loop.time() + AMAP_INTERVAL

    cache = {}
    poi_cache = {}

    async def verify(city, name, address, allow_default, city_adcode=None):
        matched, issue = await verified_poi(client, city, name, address, allow_default=allow_default,
                                           city_adcode=city_adcode, limit=limit)
        return matched, issue

    async def verify_spot(city, spot, city_adcode):
        if manual_poi is not None and spot is target:
            spot.location = position(manual_poi["location"])
            spot.location_match = "manual"
            spot.poi_id = clean(manual_poi.get("id"))
            spot.amap_poi_name = clean(manual_poi.get("name"))[:160] or None
            set_amap_photos(spot, manual_poi, city)
            spot.location_issue = None
            spot.location_verified = True
            return
        if (spot.location_match == "manual" or preserve_verified) and spot.location_verified is True:
            return
        key = (city, spot.name, spot.address, True, city_adcode)
        if key not in poi_cache:
            poi_cache[key] = asyncio.create_task(verify(*key))
        match, issue = await poi_cache[key]
        if match:
            point, row, source = match
            spot.location = point
            spot.location_match = source
            spot.poi_id = clean(row.get("id"))
            spot.amap_poi_name = clean(row.get("name"))[:160] or None
            set_amap_photos(spot, row, city)
            spot.location_issue = None
            spot.location_verified = True
        elif spot.location_verified is not True or not position(f"{spot.location.longitude},{spot.location.latitude}"):
            spot.location_match = None
            spot.poi_id = ""
            spot.amap_poi_name = None
            spot.amap_adcode = None
            spot.amap_photo = None
            spot.amap_photos = []
            spot.location_issue = issue
            spot.location_verified = False

    async def verify_hotel(day):
        hotel = day.hotel
        if not hotel or hotel.location or not hotel.name:
            return
        if hotel.poi_id and hotel.source == "booked":
            from .place_tools import lookup_poi
            row, _ = await lookup_poi(client, hotel.poi_id, (day.map_city or day.city), hotel=True)
            if row:
                hotel.location = position(row.get("location"))
                hotel.avg_spend_cny = poi_average_spend(row)
                hotel.rating = poi_hotel_rating(row)
                day.hotel_status = "confirmed_location"
                day.route_legs = []
            return
        key = (day.map_city or day.city, hotel.name, hotel.address or "", False, day.city_adcode)
        if key not in poi_cache:
            poi_cache[key] = asyncio.create_task(verify(*key))
        match, _ = await poi_cache[key]
        if match:
            hotel.location = match[0]
            hotel.avg_spend_cny = poi_average_spend(match[1])
            hotel.rating = poi_hotel_rating(match[1])
            day.hotel_status = "confirmed_location"
            day.route_legs = []

    await asyncio.gather(*(verify_spot(day.map_city or day.city, spot, day.city_adcode) for day, spot in todo),
                         *(verify_hotel(day) for day in days if target is None and not boundary_only))

    async def fetch(start, end, city, mode, slot=None):
        issues = []
        async with limit:
            endpoint = "transit/integrated" if mode == "transit" else mode
            params = {"city": city, "cityd": city, "strategy": 0, "extensions": "all"} if mode == "transit" else (
                {"extensions": "all"} if mode == "driving" else {}
            )
            if mode=="transit" and slot:
                params.update(date=slot[0],time=slot[1])
            data = await amap(client, "/v3/direction/" + endpoint, origin=start, destination=end,
                              pace=pace, issues=issues, **params)
        return data, issues[-1] if issues else "no_route"

    def changed(spot):
        return (spot is not None and id(spot) in previous_coordinates and
                previous_coordinates[id(spot)] != ((spot.location.longitude, spot.location.latitude)
                                                    if spot.location_verified is True else None))

    def with_current_schedule(leg, source, destination):
        """路线可复用，但时间安排修改后必须重新检查是否冲突。"""
        start_min = minute_of(source) if source else None
        end_min = minute_of(destination) if destination else None
        conflict = (leg.duration_s is not None and source is not None
                    and start_min is not None and end_min is not None
                    and (end_min-start_min-source.visit_duration)*60 < leg.duration_s)
        return leg.model_copy(update={"schedule_conflict": conflict})

    async def add(day, first, second, previous, *, compare_slow_transit=False):
        a, x, source = first
        b, y, destination = second
        mode = mode_for(day.transportation if boundary_only else transportation)
        if x is None or y is None:
            return RouteLeg(origin=a, destination=b, mode=mode, issue="missing_endpoint")
        if target is not None and source is not target and destination is not target:
            return previous or RouteLeg(origin=a, destination=b, mode=mode)
        start = f"{x.longitude},{x.latitude}"
        end = f"{y.longitude},{y.latitude}"
        if start == end:
            return RouteLeg(origin=a, destination=b, mode=mode, issue="same_point")
        async def route_for(actual_mode):
            slot=transit_departure_slot(day,source,destination) if actual_mode=="transit" else None
            lookup = (start, end, day.map_city or day.city, actual_mode, slot)
            if lookup not in cache:
                cache[lookup] = asyncio.create_task(fetch(*lookup))
            data, issue = await cache[lookup]
            try:
                leg=parse_route(data,actual_mode,a,b,prefer_less_walking=day.prefer_less_walking)
                if slot and leg.status=="verified":
                    leg.transit_departure_at="T".join(slot)
                return leg,issue
            except (AttributeError, TypeError, ValueError):
                return RouteLeg(origin=a, destination=b, mode=actual_mode), issue

        leg, issue = await route_for(mode)
        slot=transit_departure_slot(day,source,destination) if mode=="transit" else None
        has_cached_route = bool(previous and previous.status=="verified"
            and previous.transit_departure_at==("T".join(slot) if slot else None)
            and not (day.no_driving and mode=="transit" and previous.mode=="driving")
            and not changed(source) and not changed(destination))
        if (mode=="transit" and not day.no_driving
                and (leg.status!="verified" or compare_slow_transit and should_compare_taxi(leg))):
            if (has_cached_route and previous.mode=="transit" and leg.status!="verified"
                    and issue in {"rate_limited", "provider_unavailable", "quota_exhausted", "queue_timeout", "budget_exhausted"}):
                return with_current_schedule(previous, source, destination)
            driving, _ = await route_for("driving")
            leg = select_taxi(leg, driving)
        if leg.status != "verified":
            if has_cached_route:
                return previous
            leg.issue = issue
        return with_current_schedule(leg, source, destination)

    if hotel_groups:
        # Run each city's bounded POI search after attraction verification; the same
        # route cache below is shared between finalist scoring and the saved itinerary.
        # 单城和多城共用队列；同一份路书的总等待时间有上限。
        from .meituan_hotel import HotelWaitBudget
        hotel_wait=HotelWaitBudget()
        multiple_groups=len(hotel_groups)>1
        deadline=monotonic()+min(110,60+30*(len(hotel_groups)-1))
        for indexes, preference in hotel_groups:
            group=[days[i] for i in indexes]
            chosen=False
            remaining=deadline-monotonic()
            if use_meituan and remaining>=5:
                from .meituan_hotel import HotelReferenceError, apply_planning_hotels
                started=monotonic()
                outcome="fallback_no_match"
                try:
                    chosen=await asyncio.wait_for(
                        apply_planning_hotels(group,preference,wait_budget=hotel_wait),
                        timeout=min(55,remaining) if multiple_groups else remaining,
                    )
                    if chosen:
                        outcome="selected"
                except TimeoutError:
                    outcome="fallback_timeout"
                except HotelReferenceError as exc:
                    outcome="fallback_queue_timeout" if exc.reason=="queue_timeout" else "fallback_unavailable"
                except (ValueError, OSError, httpx.HTTPError):
                    outcome="fallback_unavailable"
                planning_meter.agent_event("verify","meituan_hotel",outcome,day=group[0].day_index+1,
                                            elapsed_ms=round((monotonic()-started)*1000),
                                            tool_args={"city":group[0].map_city or group[0].city})
            if not chosen:
                await recommend_for_group(client,group,preference,transportation,add,pace)

    # 系统核验过的到站点仍作起点，当晚酒店补作终点；不覆盖手动设置。
    for day in days:
        if day.custom_anchors and day.hotel and day.hotel.location and day.hotel.poi_id and (
                day.arrival_onward or day.arrival_anchor_locked and day.start_anchor):
            stay_anchor = DayAnchor(poi_id=day.hotel.poi_id,name=day.hotel.name,
                                    address=day.hotel.address,location=day.hotel.location)
            if not day.end_anchor:
                day.end_anchor = stay_anchor
            if day.arrival_onward == "hotel_first" and not day.start_anchor and not day.arrival_route_pending:
                # 只填时间时从住宿开始安排，但不声称核验了到住宿前的路段。
                day.start_anchor = stay_anchor
                note = "未填写抵达地点，首段从住宿安排，前往住宿的交通未核验"
                if note not in day.planning_issues:
                    day.planning_issues.append(note)

    async def for_day(day):
        stops = route_stops(day)
        mode = mode_for(day.transportation if boundary_only else transportation)
        previous = {(leg.origin, leg.destination, leg.requested_mode or leg.mode): leg for leg in day.route_legs}
        async def make_leg(a, b):
            existing = previous.get((a[0], b[0], mode))
            slot=transit_departure_slot(day,a[2],b[2]) if mode=="transit" else None
            expected_time="T".join(slot) if slot else None
            if (preserve_verified and existing and existing.status=="verified"
                    and existing.transit_departure_at==expected_time and not changed(a[2]) and not changed(b[2])):
                return with_current_schedule(existing, a[2], b[2])
            if boundary_only:
                already = (saved_boundaries or {}).get(id(day), {}).get(leg_identity(a, b, day.transportation))
                if already and (already.status == "verified" or a[2] is not None and b[2] is not None):
                    return already
                if a[2] is not None and b[2] is not None:
                    return existing or RouteLeg(origin=a[0], destination=b[0], mode=mode)
            return await add(day, a, b, existing if not boundary_only else None, compare_slow_transit=True)
        day.route_legs = await asyncio.gather(*(make_leg(a, b) for a, b in zip(stops, stops[1:])))
    await asyncio.gather(*(for_day(day) for day in days))
