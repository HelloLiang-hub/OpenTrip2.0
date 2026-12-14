import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from app.models.schemas import Attraction, DayPlan, Location, RouteLeg
from app.services import stay_routing as routes


def test_selected_photo_is_from_same_city_and_provider_first_remains_marked():
    async def run():
        def spot(name):
            return Attraction(name=name, address="测试街道", location=Location(longitude=108.94, latitude=34.25),
                              visit_duration=60, description="测试",
                              amap_photo={"city":"西安","place_name":name,"url":"https://store.is.autonavi.com/not-from-provider"})
        a, b, c, d = map(spot, ("已核对景点", "同名景点", "没有照片", "异地景点"))
        day = DayPlan(date="2027-01-01", city="西安", day_index=0, description="测试",
                      transportation="步行", accommodation="自理", attractions=[a, b, c, d])
        seen = []
        def respond(req):
            if req.url.path != "/v3/place/text":
                return httpx.Response(200, json={"status":"1","route":{"paths":[]}})
            assert req.url.params["extensions"] == "all"
            assert req.url.params["citylimit"] == "true"
            name = req.url.params["keywords"]
            seen.append(name)
            record = dict(name=name, cityname="西安市", address="另一条街", location="108.95,34.26",
                          photos=[{"url":"https://autonavi.com.evil.invalid/no"},
                                  {"url":"https://name@store.is.autonavi.com/no"},
                                  {"url":"http://store.is.autonavi.com/showpic/actual"}])
            if name == b.name:
                records = [record, {**record, "location":"108.96,34.26"}]
            elif name == c.name:
                records = [{**record, "photos":None}]
            elif name == d.name:
                records = [{**record, "location":"[]"}]
            else:
                records = [record]
            return httpx.Response(200, json={"status":"1","pois":records})

        with patch.object(routes, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="fake")):
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                await routes.enrich_routes(client, [day], "步行")
        assert len(seen) == 4
        assert a.amap_photo.url == "https://store.is.autonavi.com/showpic/actual"
        assert a.amap_photo.city == "西安" and a.amap_photo.place_name == a.name
        assert a.location_verified and c.location_verified
        assert b.amap_photo and b.location_verified and b.location_match == "provider_first"
        assert b.location.longitude == 108.95
        assert c.amap_photo is None and d.amap_photo is None
        assert not d.location_verified and d.location_issue == "not_found"

    asyncio.run(run())


def test_provider_rate_limit_retried_before_rejecting_match():
    async def run():
        calls = 0
        def respond(_req):
            nonlocal calls
            calls += 1
            return httpx.Response(200,json=({"status":"0","infocode":"10021"} if calls==1 else {"status":"1","pois":[]}))
        with patch.object(routes, "get_settings", lambda: SimpleNamespace(vite_amap_web_key="fake")):
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                result = await routes.amap(client,"/v3/place/text",keywords="测试景点")
        assert calls == 2 and result["status"] == "1"
    asyncio.run(run())


def test_provider_label_and_complete_street_number_matching():
    assert routes.poi_name_key("苏州市", "苏州博物馆(本馆)") == "苏州博物馆"
    assert routes.poi_name_key("苏州", "苏州博物馆西馆") != "苏州博物馆"
    assert routes.poi_name_key("苏州", "虎丘山风景名胜区") == routes.poi_name_key("苏州", "虎丘山风景区")
    assert routes.poi_name_key("苏州", "西园戒幢律寺") == "西园寺"
    assert routes.poi_name_key("成都", "西园戒幢律寺") != "西园寺"
    assert routes.same_poi_address("苏州市姑苏区东北街178号", "东北街178号")
    assert not routes.same_poi_address("苏州市姑苏区东北街178号", "姑苏区")
    assert not routes.same_poi_address("苏州市姑苏区东北街178号", "东北街204号")


def test_attractions_keep_provider_order_without_filtering_and_hotels_remain_strict():
    first = dict(name="古德寺", cityname="武汉市", address="甲街1号", location="114.30,30.60", id="first")
    second = {**first, "address":"乙水街2号","location":"114.32,30.62","id":"second"}
    unrelated = {**first, "name":"古德寺停车场","id":"unrelated"}
    crosscity = {**first, "cityname":"西安市","id":"crosscity"}
    choose=routes.choose_map_poi
    missing = {**first,"location":"[]","id":"unusable"}
    selected = choose([missing,unrelated,crosscity,first,second],"武汉","古德寺","",allow_default=True)
    assert selected[1]["id"] == "unrelated" and selected[2] == "provider_first"
    assert choose([first,second],"武汉","古德寺","") is None
    assert choose([first,second],"武汉","古德寺","武汉市乙水街2号",allow_default=True)[1]["id"] == "first"
    assert choose([first,second],"武汉","古德寺","武汉市乙水街2号")[1]["id"] == "second"
    entrance = {**first,"name":"武汉市江汉路步行街东入口","id":"entrance"}
    assert choose([entrance],"武汉","江汉路步行街","",allow_default=True)[1]["id"] == "entrance"
    assert choose([missing],"武汉","古德寺","",allow_default=True) is None


def test_only_one_stop_and_two_adjacent_legs_are_recomputed():
    async def run():
        def spot(name, longitude, verified=True):
            return Attraction(name=name,address="",location=Location(longitude=longitude,latitude=30.6),
                              visit_duration=45,description="",location_verified=verified)
        a,b,c,d = (spot("起点",114.32),spot("目标景点",114.34,False),spot("第三站",114.36),spot("第四站",114.38))
        previous = RouteLeg(origin=c.name,destination=d.name,mode="walking",status="verified",
                            path=[[114.36,30.6],[114.38,30.6]],duration_s=1024)
        day = DayPlan(date="2027-01-01",city="武汉",day_index=0,description="",transportation="步行",
                      accommodation="自理",attractions=[a,b,c,d],route_legs=[previous])
        requests = []
        def respond(req):
            requests.append((req.url.path,req.url.params.get("keywords")))
            if req.url.path == "/v3/place/text":
                return httpx.Response(200,json={"status":"1","pois":[dict(name=b.name,cityname="武汉市",location="114.35,30.6",id="first")]})
            return httpx.Response(200,json={"status":"1","route":{"paths":[dict(duration="600",distance="800",steps=[{"polyline":req.url.params["origin"]+";"+req.url.params["destination"]}])]}})
        with patch.object(routes,"get_settings",lambda: SimpleNamespace(vite_amap_web_key="fake")):
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                await routes.enrich_routes(client,[day],"步行",only_stop=1)
        assert [q for p,q in requests if p == "/v3/place/text"] == [b.name]
        assert sum("direction" in p for p,_ in requests) == 2
        assert b.location_verified and b.poi_id == "first"
        assert [leg.duration_s for leg in day.route_legs] == [600,600,1024]
    asyncio.run(run())


def test_provider_failure_has_a_distinct_reason_without_showing_key():
    async def run():
        issues=[]
        with patch.object(routes,"get_settings",lambda: SimpleNamespace(vite_amap_web_key="fixture-key")):
            async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200,json={"status":"0","infocode":"10009"}))) as client:
                assert await routes.amap(client,"/v3/place/text",issues=issues) == {}
        assert issues == ["key_rejected"]
    asyncio.run(run())


def test_public_compound_gate_retains_its_provider_name_and_order():
    gate = dict(name="古德寺(西南门)", cityname="武汉市", address="古德寺路与新建后街交叉口北20米",
                location="114.307273,30.618239", id="public-gate")
    parking = {**gate, "name":"古德寺西南门停车场", "id":"parking"}
    selected = routes.choose_map_poi([gate, parking], "武汉", "古德寺", "", allow_default=True)
    assert selected[1]["name"] == "古德寺(西南门)" and selected[2] == "provider_first"
    assert routes.choose_map_poi([parking, gate],"武汉","古德寺","",allow_default=True)[1]["id"] == "parking"


def test_provider_outage_preserves_previously_verified_stops_and_line():
    async def run():
        left = Attraction(name="甲",address="",location=Location(longitude=114.3,latitude=30.6),
                          visit_duration=20,description="",location_verified=True)
        right = left.model_copy(update={"name":"乙","location":Location(longitude=114.4,latitude=30.6)})
        old = RouteLeg(origin="甲",destination="乙",mode="walking",status="verified",
                       path=[[114.3,30.6],[114.4,30.6]],duration_s=900)
        day = DayPlan(date="2027-01-01",city="武汉",day_index=0,description="",transportation="步行",
                      accommodation="自理",attractions=[left,right],route_legs=[old])
        respond=lambda req: httpx.Response(503)
        with patch.object(routes,"get_settings",lambda: SimpleNamespace(vite_amap_web_key="fixture")):
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                await routes.enrich_routes(client,[day],"步行")
        assert left.location_verified and right.location_verified
        assert day.route_legs==[old]
    asyncio.run(run())
