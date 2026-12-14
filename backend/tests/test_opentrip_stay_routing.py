import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.models.schemas import Attraction, DayPlan, Hotel, Location, TripRequest
from app.services import stay_routing as routes

def poi(id, name, city, coords, type="经济型酒店"):
    return dict(id=id,name=name,cityname=city,location=coords,address=name + "地址",type=type)

@patch.object(routes, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="fixture"))
def test_booked_hotel_is_never_replaced():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200,json={
            "status":"1", "pois":[poi("1","已订酒店","西安市","108.9,34.2"),poi("2","另一个酒店","西安","108.8,34.2")]
        }))) as client:
            good = await routes.choose_hotel(client,"西安","已订酒店","舒适型酒店","","","步行")
            missing = await routes.choose_hotel(client,"西安","不存在的酒店","舒适型酒店","","","步行")
        assert good.source == "booked" and good.location and good.name == "已订酒店"
        assert missing.location is None and missing.name == "不存在的酒店"
    asyncio.run(run())

@patch.object(routes, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="fixture"))
def test_selects_valid_hotel_near_attractions_and_not_in_other_city():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200,json={
            "status":"1", "pois":[poi("1","地铁边酒店","西安","108.9,34.2"),poi("2","远处酒店","西安","109.3,34.3"),
                                  poi("3","外地酒店","成都","108.9,34.2"),poi("4","无坐标","西安","[]")]
        }))) as client:
            hotel = await routes.choose_hotel(client,"西安","","经济型酒店","景点坐标 108.901,34.201","地铁边酒店 外地酒店","步行")
        assert hotel.name == "地铁边酒店" and hotel.source == "recommended" and not hotel.price_range
    asyncio.run(run())

def day(transfer=False):
    a = Attraction(name="景点一",address="一街",location=Location(longitude=108.9,latitude=34.2),visit_duration=90,start_time="09:30",description="介绍")
    b = a.model_copy(update={"name":"景点二","start_time":"11:10","location":Location(longitude=109,latitude=34.2)})
    return DayPlan(date="2026-12-15", city="西安", day_index=0, is_transfer_day=transfer,description="行程",
        transportation="公共交通",accommodation="酒店",hotel=Hotel(name="已订酒店",location=Location(longitude=108.8,latitude=34.2)),
        attractions=[a,b])

@patch.object(routes, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="fixture"))
def test_uses_real_transit_shape_and_checks_time_with_round_trip():
    async def run():
        seen = []
        def respond(req):
            if req.url.path.endswith("/place/text"):
                name = req.url.params["keywords"]
                loc = "108.9,34.2" if name == "景点一" else "109,34.2"
                return httpx.Response(200,json={"status":"1", "pois":[poi(name,name,"西安",loc)]})
            seen.append(req.url)
            return httpx.Response(200,json={"status":"1","route":{"transits":[{
                "duration":"1200","distance":"3200","segments":[
                    {"bus":{"buslines":[{"name":"地铁 2 号线","polyline":"108.9,34.2;109,34.2","departure_stop":{"name":"甲"},"arrival_stop":{"name":"乙"}}]}}
                ]
            }]}})
        normal,transfer = day(),day(True)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            await routes.enrich_routes(client,[normal,transfer],"公共交通")
        assert len(normal.route_legs) == 3
        assert normal.route_legs[0].origin == normal.route_legs[-1].destination == "已订酒店"
        assert transfer.route_legs[0].origin == "景点一"
        assert normal.route_legs[1].schedule_conflict and normal.route_legs[1].path
        assert normal.route_legs[1].steps[0].label == "地铁 2 号线"
        assert all(url.path.endswith("/transit/integrated") and url.params.get("city") == "西安" for url in seen)
        assert len(seen) == 3
    asyncio.run(run())

def test_missing_transit_does_not_return_driving_or_fake_line():
    leg = routes.parse_route({}, "transit", "甲", "乙")
    assert leg.mode == "transit" and leg.status == "unavailable" and not leg.path and leg.duration_s is None

@pytest.mark.parametrize("mode",["walking","driving"])
def test_parses_walking_and_driving(mode):
    data = {"route":{"paths":[{"duration":"601","distance":"950","steps":[{"polyline":"108.9,34.2;108.91,34.21"}]}]}}
    leg = routes.parse_route(data,mode,"甲","乙")
    assert leg.mode == mode and leg.status == "verified" and len(leg.path) == 2 and leg.duration_s == 601

def test_original_single_city_request_still_resolves_dates():
    req = TripRequest(city="西安", start_date="2026-12-12",end_date="2026-12-13",travel_days=2,transportation="公共交通",accommodation="经济型酒店")
    assert req.cities[0].city == "西安" and req.cities[0].booked_hotel == ""

