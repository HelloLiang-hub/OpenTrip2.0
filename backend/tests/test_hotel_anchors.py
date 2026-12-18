import asyncio
from collections import Counter
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.models.schemas import Attraction, DayAnchor, DayPlan, Hotel, Location, RouteLeg
from app.services import stay_routing as routing


def path_response(req):
    params = req.url.params
    start, end = params["origin"], params["destination"]
    return httpx.Response(200, json={"status": "1", "route": {"paths": [
        {"duration": "120", "distance": "510", "steps": [{"polyline": f"{start};{end}"}]}
    ]}})


def stop(index, longitude):
    return Attraction(name=f"景点{index}", address=f"地址{index}", description="", visit_duration=60,
                      location=Location(longitude=longitude, latitude=30), location_verified=True)


def new_day(i, city="武汉"):
    return DayPlan(date=date(2027, 1, i + 1).isoformat(), day_index=i, city=city, description="保留内容",
                   transportation="驾车", accommodation="经济型酒店",
                   attractions=[stop(i * 3 + j, round(114.1 + .04 * i + .002 * j, 4)) for j in range(3)])


def candidate(pid, city="武汉市", type_="经济型酒店", cost=None):
    return {"id": pid, "name": f"酒店{pid}", "cityname": city, "typecode": "100101",
            "type": type_, "address": "酒店路", "location": f"114.{200 + len(pid)},30.004",
            "biz_ext": {"cost": cost}}


def test_recommendation_has_bounded_search_and_reuses_winner_edges():
    async def run():
        counts = Counter()
        position_pair = Counter()
        days = [new_day(i) for i in range(3)]
        stops = {a.name: a for day in days for a in day.attractions}

        def respond(req):
            endpoint = req.url.path
            counts[endpoint] += 1
            p = req.url.params
            if endpoint.endswith("/place/text"):
                spot = stops[p["keywords"]]
                return httpx.Response(200, json={"status": "1", "pois": [{"id": spot.name, "name": spot.name,
                    "cityname": "武汉市", "location": f"{spot.location.longitude},30"}]})
            if endpoint.endswith("/place/around"):
                assert p["extensions"] == "all"
                return httpx.Response(200, json={"status": "1", "pois": [
                    candidate("A", cost="188.5"), candidate("BB", type_="宾馆酒店", cost="-1"),
                    candidate("CCC", type_="四星级酒店"), candidate("OUTSIDE", city="西安市")
                ]})
            assert endpoint.endswith("/direction/driving")
            position_pair[(p["origin"], p["destination"])] += 1
            return path_response(req)

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            await routing.enrich_routes(client, days, "驾车", hotel_groups=[([0, 1, 2], "经济型酒店")])
        assert all(day.hotel.poi_id == "A" and day.hotel.avg_spend_cny == 188.5 for day in days)
        assert all(day.hotel.estimated_cost == 0 for day in days)
        assert all(len(day.route_legs) == 4 for day in days)
        assert [hotel.poi_id for hotel in days[0].hotel_alternatives] == ["BB", "CCC"]
        assert days[0].hotel_alternatives[0].avg_spend_cny is None
        assert "第 1 天试算" in days[0].hotel_reason
        assert counts == {"/v3/place/text": 9, "/v3/place/around": 2, "/v3/direction/driving": 16}
        assert max(position_pair.values()) == 1

    with patch.object(routing, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="synthetic")), patch.object(routing, "AMAP_INTERVAL", 0):
        asyncio.run(run())


def test_saved_anchor_api_changes_only_edges_and_persists():
    from app.api.main import app
    from app.api.routes import trip

    day, other = new_day(0), new_day(1, "西安")
    day.route_legs = [RouteLeg(origin=a.name, destination=b.name, mode="driving", status="verified", duration_s=321)
                      for a, b in zip(day.attractions, day.attractions[1:])]
    original = day.model_dump(mode="json")
    calls = []

    def respond(req):
        calls.append((req.url.path, dict(req.url.params)))
        if req.url.path.endswith("/place/detail"):
            pid = req.url.params["id"]
            row = candidate("H1", cost="108") if pid == "H1" else {
                "id": pid, "name": "测试车站", "location": "114.31,30.02", "cityname": "武汉市", "typecode": "150200"
            }
            return httpx.Response(200, json={"status": "1", "pois": [row]})
        return path_response(req)

    async_client = httpx.AsyncClient
    with (TemporaryDirectory() as temp, patch.object(trip, "_TASKS_DATA_DIR", Path(temp)), patch.object(trip, "_tasks", {}),
          patch.object(routing, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="synthetic")), patch.object(routing, "AMAP_INTERVAL", 0),
          patch.object(trip.httpx, "AsyncClient", lambda **kw: async_client(transport=httpx.MockTransport(respond), **kw)), TestClient(app) as client):
        task = trip._create_task_state("fixture")
        task["status"] = "completed"
        task["result"] = {"success": True, "data": {"city": "武汉", "days": [original, other.model_dump(mode="json")]}}
        trip._tasks["fixture"] = task
        expected = {"0": [[spot.name, spot.address, "", str(spot.visit_duration)] for spot in day.attractions]}
        endpoint = "/api/trip/status/fixture/anchors/0"
        result = client.put(endpoint, json={"mode": "hotel", "hotel_id": "H1", "same_city": True, "expected": expected})
        assert result.status_code == 200, result.text
        saved = result.json()["days"][0]["day"]
        assert saved["hotel"]["avg_spend_cny"] == 108 and saved["hotel"]["source"] == "manual"
        assert [leg["duration_s"] for leg in saved["route_legs"]] == [120,321,321,120]
        assert [path for path, _ in calls] == ["/v3/place/detail", "/v3/direction/driving", "/v3/direction/driving"]
        calls.clear()
        result = client.put(endpoint, json={"mode": "custom", "start_id": "STATION", "expected": expected})
        assert result.status_code == 200, result.text
        saved = result.json()["days"][0]["day"]
        assert saved["custom_anchors"] and saved["start_anchor"]["name"] == "测试车站"
        assert saved["end_anchor"] is None and saved["hotel"]["name"] == "酒店H1"
        assert [leg["duration_s"] for leg in saved["route_legs"]] == [120,321,321]
        assert [path for path, _ in calls] == ["/v3/place/detail", "/v3/direction/driving"]
        assert (Path(temp) / "fixture.json").is_file()
        result = client.put(endpoint, json={"mode": "hotel", "hotel_id": "H1", "expected": {"0": []}})
        assert result.status_code == 409
        with patch.object(trip, "_persist_task_state", side_effect=OSError("mock full disk")):
            rejected = client.put(endpoint, json={"mode": "default", "expected": expected})
        assert rejected.status_code == 500
        assert task["result"]["data"]["days"][0]["custom_anchors"]
        assert task["result"]["data"]["days"][1] == other.model_dump(mode="json")


def test_average_spend_is_optional_and_not_a_room_price():
    assert routing.poi_average_spend({"biz_ext":{"cost":"145.50"}}) == 145.5
    for bad in (None, [], -1, 0, "NaN", "188元起", True):
        assert routing.poi_average_spend({"biz_ext":{"cost":bad}}) is None


@pytest.mark.parametrize("explicit", [False, True])
def test_arrival_route_switch_hotel_keeps_only_explicit_start(explicit):
    from app.api.main import app
    from app.api.routes import trip

    day = new_day(0)
    old = DayAnchor(poi_id="old",name="原住宿",location=Location(longitude=114.3,latitude=30))
    station = DayAnchor(poi_id="station",name="火车站",location=Location(longitude=114.4,latitude=30))
    day.hotel = Hotel(name=old.name,poi_id=old.poi_id,location=old.location)
    day.custom_anchors = True
    day.arrival_onward, day.arrival_time = "hotel_first", "15:00"
    day.arrival_anchor_locked = explicit
    day.start_anchor, day.end_anchor = (station if explicit else old), old
    expected = {"0": [[spot.name,spot.address,"",str(spot.visit_duration)] for spot in day.attractions]}

    def respond(req):
        if req.url.path.endswith("/place/detail"):
            return httpx.Response(200,json={"status":"1","pois":[candidate("new")]})
        return path_response(req)

    transport = httpx.MockTransport(respond)
    async_client = httpx.AsyncClient
    with (TemporaryDirectory() as temp, patch.object(trip, "_TASKS_DATA_DIR", Path(temp)),
          patch.object(trip, "_tasks", {}), patch.object(routing, "AMAP_INTERVAL", 0),
          patch.object(routing, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="synthetic")),
          patch.object(trip.httpx, "AsyncClient", lambda **kw: async_client(transport=transport, **kw)),
          TestClient(app) as client):
        task = trip._create_task_state("fixture")
        task.update(status="completed", result={"success":True,"data":{"city":day.city,"days":[day.model_dump(mode="json")]}})
        trip._tasks["fixture"] = task
        r = client.put("/api/trip/status/fixture/anchors/0",json={"mode":"hotel","hotel_id":"new","expected":expected})
        assert r.status_code == 200, r.text
        fixed = r.json()["days"][0]["day"]
        assert fixed["end_anchor"]["poi_id"] == "new"
        assert fixed["start_anchor"]["poi_id"] == ("station" if explicit else "new")
        assert fixed["arrival_time"] == "15:00"
        assert fixed["route_legs"][0]["status"] == "verified"
        assert fixed["route_legs"][0]["destination"] == ("酒店new" if explicit else day.attractions[0].name)
        assert all("原住宿" not in (leg["origin"],leg["destination"]) for leg in fixed["route_legs"])
