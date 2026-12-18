"""Small, quota-aware wrappers for the official AMap v3 place endpoints."""
import asyncio
import time
from collections import OrderedDict

from .stay_routing import hotel_poi_in_destination, AMAP_INTERVAL, HOTEL_TYPES, amap, amap_key, clean, number, poi_average_spend, poi_hotel_rating, position, same_city, provider_adcode, km

STAY_TYPE_CODES = frozenset({"100000","100100","100101","100102","100103","100104","100105","100200","100201"})
STAY_ACCESS_SUFFIXES = ("停车场","停车库","地下车库","入口","出口","大门","大堂","前台","接待处","充电站","公交站","接送点")

def is_stay_place(row):
    """分类只用于提示住宿；排除附属定位点和虚拟住宿。"""
    codes = set(clean(row.get("typecode")).split("|"))
    name = clean(row.get("name"))
    return bool(codes & STAY_TYPE_CODES and name
                and not name.rstrip("）)").endswith(STAY_ACCESS_SUFFIXES)
                and not any(part in name for part in ("-停车场","-大堂","-入口","-出口")))

NEARBY_TYPES = {"transit": "150500|150700", "parking": "150900", "food": "050000", "meal": "050100|050200"}
_cache = OrderedDict()
_request_locks = [asyncio.Lock() for _ in range(24)]
_gate = asyncio.Lock()
_next_request = 0.0


async def pace_place_tools():
    global _next_request
    async with _gate:
        await asyncio.sleep(max(0, _next_request - time.monotonic()))
        _next_request = time.monotonic() + AMAP_INTERVAL


async def _read(client, endpoint, **params):
    # The cache is scoped to the configured key and never caches provider errors.
    cache_key = (amap_key(), endpoint, tuple(sorted(params.items())))
    async with _request_locks[hash(cache_key) % len(_request_locks)]:
        entry = _cache.get(cache_key)
        if entry and entry[0] > time.monotonic():
            from ..club.planning_meter import agent_event
            agent_event("cache","amap","hit")
            _cache.move_to_end(cache_key)
            return entry[1]
        issues = []
        data = await amap(client, endpoint, pace=pace_place_tools, issues=issues, **params)
        result = (data, issues[-1] if issues else None)
        if not issues:
            _cache[cache_key] = (time.monotonic() + 90, result)
            _cache.move_to_end(cache_key)
            if len(_cache) > 200:
                _cache.popitem(last=False)
        return result



def _rows(payload, key):
    values = payload.get(key)
    return [row for row in values if isinstance(row, dict)] if isinstance(values, list) else []


def compact(row):
    point = position(row.get("location"))
    return {"id": clean(row.get("id")), "name": clean(row.get("name"))[:160],
            "address": clean(row.get("address"))[:200],
            "category": clean(row.get("type"))[:140],
            "typecode": clean(row.get("typecode"))[:140],
            "stay_candidate": is_stay_place(row),
            "location": point.model_dump() if point else None,
            "distance_m": number(row.get("distance"))}


async def suggestions(client, city, query, hotel, *, arrival=False, city_adcode=None):
    def options(rows, *, show_spend=False):
        results, seen = [], set()
        for row in rows:
            candidate = compact(row)
            if not candidate["id"] or not candidate["name"] or candidate["id"] in seen:
                continue
            if arrival and (not candidate["location"] or not hotel_poi_in_destination(city, row, city_adcode)):
                continue
            provider_city = clean(row.get("cityname"))
            if show_spend and provider_city and not same_city(city, provider_city):
                continue
            seen.add(candidate["id"])
            candidate["address"] = candidate["address"] or clean(row.get("district"))[:200]
            if show_spend and (cost := poi_average_spend(row)) is not None:
                candidate["avg_spend_cny"] = cost
            if show_spend and (rating := poi_hotel_rating(row)):
                candidate["rating"] = rating
            results.append(candidate)
        return results[:6]

    params = dict(city=city, citylimit="true", datatype="poi", keywords=query)
    if arrival:
        # 高德基础结果可能省略区划码；用完整字段核验同城或同县。
        data, issue = await _read(client, "/v3/place/text", city=city_adcode or city, citylimit="true",
                                  keywords=query, page=1, offset=10, extensions="all")
        return options(_rows(data, "pois")), issue
    if hotel:
        data, issue = await _read(client, "/v3/place/text", city=city, citylimit="true", keywords=query,
                                  types=HOTEL_TYPES, extensions="all", page=1, offset=8)
        results = options(_rows(data, "pois"), show_spend=True)
        if results or issue:
            return results, issue
        params["type"] = HOTEL_TYPES
    data, issue = await _read(client, "/v3/assistant/inputtips", **params)
    return options(_rows(data, "tips")), issue


async def lookup_poi(client, poi_id, city, *, hotel=False, city_adcode=None):
    data, issue = await _read(client, "/v3/place/detail", id=poi_id, extensions="all")
    for row in _rows(data, "pois"):
        if (clean(row.get("id")) != poi_id or not clean(row.get("name")) or not position(row.get("location"))
                or not hotel_poi_in_destination(city, row, city_adcode)):
            continue
        if hotel and not any(t.startswith("10") for t in clean(row.get("typecode")).split("|")):
            continue
        return row, None
    return None, issue or "not_found"


async def named_restaurants(client, city, name):
    """按攻略原店名查高德正餐门店，不从周边名单反向挑名字。"""
    data,_=await _read(client,"/v3/place/text",keywords=name,city=city,citylimit="true",
                       types=NEARBY_TYPES["meal"],offset=6,page=1,extensions="base")
    candidates=[]
    for row in _rows(data,"pois"):
        item=compact(row)
        if (item["id"] and item["name"] and item["address"] and item["location"]
                and same_city(city,clean(row.get("cityname")))):
            candidates.append(item)
    return candidates


async def nearby(client, city, center, kind):
    data, issue = await _read(client, "/v3/place/around", city=city,
                              location=f"{center.longitude:.6f},{center.latitude:.6f}", radius=1200,
                              types=NEARBY_TYPES[kind], sortrule="distance", offset=8, page=1, extensions="base")
    results = [compact(row) for row in _rows(data, "pois")]
    return [row for row in results if row["id"] and row["name"] and row["location"]][:5], issue


async def nearby_attractions(client, city, center, preferred_adcode=None):
    """真实坐标限定当天活动片区；同区优先，但仍允许附近跨界地点。"""
    data,issue=await _read(client,"/v3/place/around",city=city,citylimit="true",
        location=f"{center.longitude:.6f},{center.latitude:.6f}",radius=2500,types="110000",
        sortrule="distance",offset=12,page=1,extensions="base")
    ranked=[]
    for row in _rows(data,"pois"):
        candidate=compact(row)
        point=position(row.get("location"))
        provider_city=clean(row.get("cityname"))
        if not (candidate["id"] and candidate["name"] and point) or (provider_city and not same_city(city,provider_city)):
            continue
        distance=km(center,point)
        if distance>2.55:
            continue
        code=provider_adcode(row)
        ranked.append((bool(preferred_adcode and code!=preferred_adcode),distance,len(ranked),candidate))
    return [x[3] for x in sorted(ranked,key=lambda entry:entry[:3])],issue
