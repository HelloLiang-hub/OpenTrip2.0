"""Small REST adapters for the existing map and POI endpoints."""
import asyncio

import httpx

from ..models.schemas import POIInfo, WeatherInfo
from .stay_routing import amap, clean, parse_route, position


async def weather_for(city, client):
    data = await amap(client, "/v3/weather/weatherInfo", city=city, extensions="all", output="JSON")
    forecasts = data.get("forecasts") or []
    casts = forecasts[0].get("casts", []) if forecasts and isinstance(forecasts[0], dict) else []
    return [WeatherInfo(date=c["date"], city=city, day_weather=clean(c.get("dayweather")),
                        night_weather=clean(c.get("nightweather")), day_temp=clean(c.get("daytemp")),
                        night_temp=clean(c.get("nighttemp")), wind_direction=clean(c.get("daywind")),
                        wind_power=clean(c.get("daypower"))) for c in casts if isinstance(c,dict) and c.get("date")]


async def route_for(client, origin, destination, city, mode, city_end=None, *, prefer_less_walking=False):
    endpoint = "transit/integrated" if mode == "transit" else mode
    params = {"city":city,"cityd":city_end or city,"extensions":"all","strategy":0} if mode == "transit" else (
        {"extensions":"all"} if mode == "driving" else {})
    data = await amap(client, "/v3/direction/"+endpoint, origin=origin, destination=destination, **params)
    return parse_route(data,mode,origin,destination,prefer_less_walking=prefer_less_walking)


class AmapService:
    def search_poi(self, keywords, city, citylimit=True):
        async def work():
            async with httpx.AsyncClient(timeout=6) as c:
                data = await amap(c, "/v3/place/text", keywords=keywords, city=city,
                                  citylimit="true" if citylimit else "false", offset=12, page=1)
            return [POIInfo(id=clean(x.get("id")),name=clean(x.get("name")),type=clean(x.get("type")),
                            address=clean(x.get("address")),location=point)
                    for x in (data.get("pois") or []) if isinstance(x,dict) and (point:=position(x.get("location")))]
        return asyncio.run(work())

    def get_poi_detail(self, poi_id):
        async def work():
            async with httpx.AsyncClient(timeout=6) as c:
                d = await amap(c, "/v3/place/detail", id=poi_id, extensions="all")
            return next(iter(d.get("pois") or []), {})
        return asyncio.run(work())

    def get_weather(self, city):
        async def work():
            async with httpx.AsyncClient(timeout=6) as c:
                return await weather_for(city,c)
        return asyncio.run(work())

    def plan_route(self, origin_address, destination_address, origin_city=None, destination_city=None, route_type="walking"):
        if route_type not in {"walking","driving","transit"}:
            return {}
        async def work():
            async with httpx.AsyncClient(timeout=6) as c:
                async def locate(s, city):
                    if position(s):
                        return s
                    d = await amap(c, "/v3/geocode/geo", address=s, **({"city":city} if city else {}))
                    for row in d.get("geocodes") or []:
                        if isinstance(row,dict) and position(row.get("location")):
                            return row["location"]
                a,b = await asyncio.gather(locate(origin_address, origin_city),locate(destination_address,destination_city))
                if not a or not b or (route_type=="transit" and not origin_city):
                    return {}
                leg = await route_for(c,a,b,origin_city,route_type,destination_city)
            return {"distance":leg.distance_m or 0,"duration":leg.duration_s or 0} if leg.status=="verified" else {}
        return asyncio.run(work())

def get_amap_service():
    return AmapService()

def reset_amap_service():
    # No provider client or API key is held between calls.
    pass
