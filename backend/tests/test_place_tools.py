import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from app.models.schemas import Attraction, DayPlan, Location, RouteLeg
from app.services import place_tools as places
from app.services import stay_routing as routes


def test_suggestions_are_city_scoped_debounced_backend_cache_and_nearby_is_specific():
    async def run():
        calls = []

        def respond(req):
            p = req.url.params
            calls.append(req.url.path)
            if req.url.path.endswith("place/text"):
                assert (p["city"], p["types"], p["citylimit"]) == ("武汉", "100000", "true")
                assert p["extensions"] == "all"
                return httpx.Response(200, json={"status": "1", "pois": [
                    {"id": [], "name": "仅关键字"}, {"id": "HOTEL1", "name": "酒店分店", "address": "江汉路1号", "biz_ext": {"cost": "184.5"}},
                    {"id": "HOTEL1", "name": "重复"},
                ]})
            assert p["location"] == "114.200000,30.600000" and p["types"] == "150900" and p["radius"] == "1200"
            return httpx.Response(200, json={"status": "1", "pois": [
                {"id": "PARK1", "name": "停车场", "distance": "80", "location": "114.201,30.6"},
            ]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            a, b = await asyncio.gather(*(places.suggestions(client, "武汉", "酒店", True) for _ in range(2)))
            nearby, issue = await places.nearby(client, "武汉", Location(longitude=114.2, latitude=30.6), "parking")
        assert a == b and a[1] is None and [p["id"] for p in a[0]] == ["HOTEL1"]
        assert issue is None and nearby[0]["distance_m"] == 80
        assert a[0][0]["avg_spend_cny"] == 184.5
        assert calls == ["/v3/place/text", "/v3/place/around"]

    with patch.object(routes, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="testing-v3")), patch.object(places, "AMAP_INTERVAL", 0):
        asyncio.run(run())


def test_selected_hotel_is_verified_by_id_not_substituted():
    async def run():
        def respond(req):
            assert req.url.path == "/v3/place/detail"
            poi = req.url.params["id"]
            city = "武汉市" if poi == "HOTEL1" else "南京市"
            return httpx.Response(200, json={"status": "1", "pois": [
                {"id": poi, "name": "酒店分店", "cityname": city, "typecode": "100101",
                 "address": "江汉路1号", "location": "114.2,30.6"},
            ]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            a = await routes.choose_hotel(client, "武汉", "酒店分店", "", "", "", "步行", booked_poi_id="HOTEL1")
            b = await routes.choose_hotel(client, "武汉", "酒店分店", "", "", "", "步行", booked_poi_id="OTHER")
        assert a.source == "booked" and a.poi_id == "HOTEL1" and a.location.longitude == 114.2
        assert b.source == "booked" and b.poi_id == "OTHER" and b.location is None

    with patch.object(routes, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="testing-v3")), patch.object(places, "AMAP_INTERVAL", 0):
        asyncio.run(run())


def test_manual_location_survives_refresh_and_only_adjacent_legs_are_rebuilt():
    async def run():
        spots = [Attraction(name=str(i), address="", visit_duration=30, description="",
                            location=Location(longitude=114.2+i*0.01, latitude=30.6), location_verified=True)
                 for i in range(4)]
        old = [RouteLeg(origin=str(i), destination=str(i+1), mode="walking", status="verified", duration_s=100)
               for i in range(3)]
        day = DayPlan(date="2027-01-01", day_index=0, city="武汉", transportation="步行", description="",
                      accommodation="", attractions=spots, route_legs=old)
        calls = []

        def respond(req):
            calls.append(req.url.path)
            if req.url.path.startswith("/v3/place"):
                assert req.url.params["keywords"] != "1", "a confirmed user choice must survive refresh"
                return httpx.Response(200, json={"status": "1", "pois": []})
            polyline = req.url.params["origin"] + ";" + req.url.params["destination"]
            return httpx.Response(200, json={"status": "1", "route": {"paths": [
                {"duration": "200", "steps": [{"polyline": polyline}]},
            ]}})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            await routes.enrich_routes(client, [day], "步行", only_stop=1,
                                       manual_poi={"id": "SPOT1", "name": "侧门", "location": "114.31,30.61"})
            assert calls == ["/v3/direction/walking", "/v3/direction/walking"]
            assert day.route_legs[2] == old[2]
            assert day.route_legs[0].path[-1] == day.route_legs[1].path[0] == [114.31, 30.61]
            await routes.enrich_routes(client, [day], "步行")
        assert day.attractions[1].location_match == "manual" and day.attractions[1].poi_id == "SPOT1"

    with patch.object(routes, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="testing-v3")), patch.object(routes, "AMAP_INTERVAL", 0):
        asyncio.run(run())
