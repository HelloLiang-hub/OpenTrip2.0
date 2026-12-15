"""Offline acceptance tests through the LangGraph and the real FastAPI trip routes."""
import asyncio
import json
from importlib.util import find_spec
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from app.agents import trip_planner_agent as planner
from app.api.routes import trip
from app.api.main import app
from app.models.schemas import TripRequest
from app.services import itinerary_edits, stay_routing
from app.services.agent_budget import RunBudget, budget


INPUT={"cities":[{"city":"阿那亚","days":1,"booked_hotel":"固定酒店"}],
       "travel_days":1,"start_date":"2026-12-15","end_date":"2026-12-15","transportation":"公共交通",
       "accommodation":"经济型","required_stops":[{"name":"必去礼堂","day":1,"time":"09:00"}],
       "no_driving":True,"preferences":["少走路"]}
LOC={"必去礼堂":"119.11,39.01","海岸":"119.12,39.02","艺术馆":"119.13,39.03","固定酒店":"119.10,39.00","备选馆":"119.14,39.04"}

def fixture_poi(name):
    if name not in LOC:
        return {}
    return {"id":f"P{list(LOC).index(name)}","name":name,"location":LOC[name],"address":"海滨路",
            "cityname":"秦皇岛市","adcode":"130302","type":"旅馆" if name=="固定酒店" else "景点"}

def fake_provider(request):
    q=request.url.params
    p=request.url.path
    assert request.url.host=="restapi.amap.com"
    if p=="/v3/place/text":
        assert q["city"] in {"秦皇岛","秦皇岛市","130300"}
        item=fixture_poi(q["keywords"])
        result={"pois":[item] if item else []}
    elif p=="/v3/config/district":
        result={"districts":[{"name":"秦皇岛市","adcode":"130300","level":"city","districts":[]}]}
    elif p=="/v3/place/detail":
        v=next((x for x in LOC if fixture_poi(x)["id"]==q["id"]),None)
        result={"pois":[fixture_poi(v)] if v else []}
    elif p=="/v3/direction/transit/integrated":
        far=q["origin"]==LOC["必去礼堂"] and q["destination"]==LOC["海岸"]
        result={"route":{"transits":[{"distance":"2000","duration":"4200" if far else "540","segments":[
            {"walking":{"distance":"1400" if far else "280", "duration":"320","steps":[]},
             "bus":{"buslines":[{"name":"测试公交","polyline":q["origin"]+";"+q["destination"]}]}}]}]}}
    elif p=="/v3/weather/weatherInfo":
        result={"forecasts":[]}
    else:
        result={"pois":[]}
    return httpx.Response(200,json={"status":"1","infocode":"10000",**result})

def spot(name,time):
    return {"name":name,"start_time":time,"visit_duration":40,"description":"测试","location":{"longitude":1,"latitude":1}}

class Model:
    def __init__(self):
        self.tool_results=[]
        self.invocations=0
        self.city="阿那亚"
    def agent_turn(self,msg,tools):
        self.invocations+=1
        text=msg[-1]["content"]
        if "只修复指定" in text and tools:
            return {"role":"assistant","tool_calls":[{"id":"tool_01","type":"function","function":{
                "name":"compare_routes","arguments":json.dumps({"city":self.city,"origin":"必去礼堂","destination":"艺术馆"},ensure_ascii=False)}}]}
        if msg[-1]["role"]=="tool":
            self.tool_results.append(json.loads(text))
            data={"attractions":[spot("必去礼堂","09:00"),spot("艺术馆","10:00"),spot("海岸","11:00")]}
        else:
            data={"days":[{"description":"海滨一日","attractions":[spot("必去礼堂","09:00"),spot("海岸","10:00"),spot("艺术馆","11:00")]}],"overall_suggestions":"测试"}
        if "days" in data:
            data["departure_suggestions"]=[{"title":"防滑步行鞋","detail":"海岸有礁石","group":"on_the_road"}]
        return {"role":"assistant","content":json.dumps(data,ensure_ascii=False)}

@pytest.fixture
def faked(monkeypatch):
    monkeypatch.setattr(stay_routing,"get_settings",lambda:SimpleNamespace(vite_amap_web_key="test-not-real"))
    monkeypatch.setattr(stay_routing,"AMAP_INTERVAL",0)
    original=httpx.AsyncClient
    class Offline(original):
        def __init__(self,*args,**kw):
            kw.setdefault("transport",httpx.MockTransport(fake_provider))
            super().__init__(*args,**kw)
    monkeypatch.setattr(planner.httpx,"AsyncClient",Offline)
    model=Model()
    monkeypatch.setattr(planner,"get_llm",lambda:model)
    from unittest.mock import AsyncMock
    monkeypatch.setattr(planner,"search_tavily_guides",AsyncMock(return_value="官方攻略测试摘录"))
    monkeypatch.setattr(planner,"get_settings",lambda:SimpleNamespace(tavily_api_key="test-not-real"))
    return model

def test_real_graph_self_repairs_and_preserves_fixed_data(faked):
    plan=asyncio.run(planner.AgentTripPlanner().plan_trip(TripRequest.model_validate(INPUT)))
    day=plan.days[0]
    assert find_spec("hello_agents") is None
    assert plan.city=="阿那亚" and day.map_city=="秦皇岛"
    assert day.hotel.name=="固定酒店"
    assert day.attractions[0].locked and day.attractions[0].start_time=="09:00"
    assert [p.name for p in day.attractions]==["必去礼堂","艺术馆","海岸"]
    assert all(p.location_verified and p.location.longitude>110 for p in day.attractions)
    assert all(not p.schedule_conflict for p in day.route_legs)
    assert plan.agent_changes and faked.tool_results[0]["duration_s"]==540
    assert faked.invocations==3
    assert [(x.title,x.group) for x in plan.departure_suggestions]==[("防滑步行鞋","on_the_road")]

def test_http_submit_preview_atomic_reject_stale_and_undo(faked,monkeypatch,tmp_path):
    monkeypatch.setattr(trip,"_tasks",{})
    monkeypatch.setattr(trip,"_TASKS_DATA_DIR",tmp_path)
    faked.city="秦皇岛市"
    selected={**INPUT,"cities":[{**INPUT["cities"][0],"city":"秦皇岛市","city_adcode":"130300"}]}
    with TestClient(app) as c:
        assert c.post("/api/trip/plan",json=INPUT).status_code==422
        response=c.post("/api/trip/plan",json=selected)
        assert response.status_code==200,response.text
        tid=response.json()["task_id"]
        with c.websocket_connect(f"/api/trip/ws/{tid}") as connection:
            for _ in range(18):
                event=connection.receive_json()
                if event["status"] in {"failed","completed"}:
                    break
        assert event["status"]=="completed",event
        base="/api/trip/status/"+tid
        original=c.get(base).json()["result"]
        path=base+"/edit/0/preview"
        assert c.post(path,json={"index":0,"revision":0,"action":"down"}).status_code==422
        p=c.post(path,json={"index":1,"revision":0,"action":"replace","poi_id":"P4"})
        assert p.status_code==200,p.text
        assert c.get(base).json()["result"]==original
        result=c.post(base+"/edit/commit",json={"token":p.json()["token"]})
        assert result.status_code==200,result.text
        assert result.json()["data"]["days"][0]["attractions"][1]["name"]=="备选馆"
        assert result.json()["data"]["days"][0]["hotel"]==original["data"]["days"][0]["hotel"]
        assert c.post(path,json={"index":1,"revision":0,"action":"up"}).status_code==409
        assert c.post(path,json={"index":1,"revision":1,"action":"replace","poi_id":"P2"}).status_code==422
        undo=c.post(base+"/edit/undo?revision=1")
        assert undo.status_code==200,undo.text
        assert undo.json()["data"]["days"]==original["data"]["days"]

def test_budget_caps_physical_attempts_and_reuses_in_flight(monkeypatch):
    observed=[]
    monkeypatch.setattr(stay_routing,"get_settings",lambda:SimpleNamespace(vite_amap_web_key="test"))
    def handler(req):
        observed.append(req.url)
        return httpx.Response(200,json={"status":"1"})
    async def run():
        run=RunBudget(caps={"amap":1,"tavily":0,"model":0})
        t=budget.set(run)
        try:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                a,b=await asyncio.gather(*(stay_routing.amap(client,"/v3/place/text",city="青岛") for _ in range(2)))
                issues=[]
                assert not await stay_routing.amap(client,"/v3/place/text",city="上海",issues=issues)
            assert a==b and len(observed)==1 and run.cache_hits==1 and issues==["budget_exhausted"]
        finally:
            budget.reset(t)
    asyncio.run(run())

def test_explicit_no_driving_does_not_fall_back_to_car(monkeypatch):
    from app.models.schemas import Attraction,DayPlan
    monkeypatch.setattr(stay_routing,"get_settings",lambda:SimpleNamespace(vite_amap_web_key="test-not-real"))
    monkeypatch.setattr(stay_routing,"AMAP_INTERVAL",0)
    seen=[]
    def responder(req):
        seen.append(req.url.path)
        assert "driving" not in req.url.path
        return httpx.Response(200,json={"status":"1","infocode":"10000","route":{"transits":[]}})
    async def run():
        day=DayPlan(date="2026-12-15",day_index=0,city="青岛",description="",transportation="公共交通",
                    accommodation="",no_driving=True,attractions=[
            Attraction(name="甲",address="",location=stay_routing.position("119.1,39.1"),location_verified=True,
                       start_time="09:00",description="",visit_duration=45),
            Attraction(name="乙",address="",location=stay_routing.position("119.3,39.3"),location_verified=True,
                       start_time="11:00",description="",visit_duration=45),
        ])
        async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as client:
            await stay_routing.enrich_routes(client,[day],day.transportation,preserve_verified=True)
        assert seen==["/v3/direction/transit/integrated"]
        assert day.route_legs[0].status=="unavailable" and not day.route_legs[0].path
    asyncio.run(run())

def test_rescheduling_same_way_reuses_route_but_refreshes_conflict(faked):
    import asyncio
    from app.models.schemas import DayPlan, RouteLeg
    day=DayPlan(date="2026-12-15",day_index=0,city="秦皇岛",description="",transportation="公共交通",accommodation="",
                attractions=planner.read_spots([spot("必去礼堂","09:00"),spot("艺术馆","10:30")]),
                route_legs=[RouteLeg(origin="必去礼堂",destination="艺术馆",mode="transit",status="verified",duration_s=1200,schedule_conflict=True)])
    for a in day.attractions:
        a.location=stay_routing.position(LOC[a.name])
        a.location_verified=True
    async def run():
        def must_reuse(_):
            raise AssertionError("同路段不能重新调用")
        async with httpx.AsyncClient(transport=httpx.MockTransport(must_reuse)) as client:
            await stay_routing.enrich_routes(client,[day],day.transportation,preserve_verified=True)
        assert day.route_legs[0].status=="verified" and not day.route_legs[0].schedule_conflict
    asyncio.run(run())

def test_over_budget_tool_batch_returns_protocol_results_and_finishes():
    class Burst:
        def agent_turn(self, messages, tools, timeout=55):
            if tools:
                return {"role":"assistant","tool_calls":[{"id":f"burst_{i}","type":"function",
                    "function":{"name":"resolve_location" if i<12 else "compare_routes","arguments":'{"city":"阿那亚","place":"礼堂"}'}} for i in range(19)]}
            tool_rows=[m for m in messages if m["role"]=="tool"]
            assert [m["tool_call_id"] for m in tool_rows]==[f"burst_{i}" for i in range(19)]
            assert [json.loads(m["content"])["status"] for m in tool_rows]==["ok"]*10+["skipped_budget"]*2+["ok"]*5+["skipped_budget"]*2
            return {"role":"assistant","content":'{"days":[]}'}
    async def run():
        from unittest.mock import AsyncMock
        planner_run=planner.PlannerRun(None,Burst(),None,"")
        planner_run.call_tool=AsyncMock(return_value={"status":"ok"})
        ctx=budget.set(RunBudget())
        try:
            assert await planner_run.ask("测试",TripRequest.model_validate(INPUT),"draft",1)=={"days":[]}
            assert planner_run.call_tool.await_count==15
        finally:
            budget.reset(ctx)
    asyncio.run(run())

def test_taxi_only_for_verified_material_savings():
    from app.models.schemas import RouteLeg
    from app.services.stay_routing import select_taxi, should_compare_taxi
    bus=RouteLeg(origin="甲",destination="乙",mode="transit",status="verified",duration_s=6480)
    car=RouteLeg(origin="甲",destination="乙",mode="driving",status="verified",duration_s=2100,
                 path=[[120.3,36.1],[120.4,36.1]])
    chosen=select_taxi(bus,car)
    assert chosen.taxi_reason=="faster" and chosen.transit_duration_s==6480
    assert chosen.mode=="driving" and chosen.path==car.path
    short=bus.model_copy(update={"duration_s":2400})
    assert not should_compare_taxi(short) and select_taxi(short,car).mode=="transit"
    assert select_taxi(bus,car.model_copy(update={"duration_s":5600})).mode=="transit"
    assert select_taxi(bus,car.model_copy(update={"path":[]})).mode=="transit"

def test_taxi_estimate_reads_amap_fare_not_tolls():
    from app.models.schemas import RouteLeg
    from app.services.stay_routing import parse_route, select_taxi
    payload={"route":{"taxi_cost":"74.5","paths":[{"duration":"2100","tolls":"6","distance":"16000",
        "steps":[{"polyline":"120.4,36.1;120.6,36.1"}]}]}}
    driving=parse_route(payload,"driving","甲","乙")
    chosen=select_taxi(RouteLeg(origin="甲",destination="乙",mode="transit",status="verified",duration_s=9800),driving)
    assert chosen.taxi_reason=="faster" and chosen.taxi_estimate_cny==74.5
    for bad in (None, [], {}, "0", "NaN", "Inf", -3, True):
        payload["route"]["taxi_cost"]=bad
        assert parse_route(payload,"driving","甲","乙").taxi_estimate_cny is None

def test_same_transit_response_can_avoid_unnecessary_taxi():
    from app.services.stay_routing import parse_route,should_compare_taxi
    def option(label,seconds,walking):
        return {"duration":str(seconds),"walking_distance":str(walking),"segments":[{"bus":{"buslines":[
            {"name":label,"polyline":"120.32,36.06;120.39,36.06"}]}}]}
    data={"route":{"transits":[option("绕行",4200,1500),option("直达地铁",2700,200)]}}
    chosen=parse_route(data,"transit","甲","乙")
    assert chosen.steps[0].label=="直达地铁" and not should_compare_taxi(chosen)
    data["route"]["transits"]=[option("少走",2900,100),option("稍快",2400,900)]
    assert parse_route(data,"transit","甲","乙",prefer_less_walking=True).steps[0].label=="少走"

def test_draft_validation_accepts_safe_provider_variants():
    from app.agents.trip_planner_agent import DraftOutputError, validated_draft
    output={"plan":{"days":[{"attractions":[{"name":"景点","time":"9:00—10:00"}],
           "meals":{"lunch":{"name":"午饭"}}}]}}
    _,days=validated_draft(output,1)
    assert days[0][1][0].start_time=="09:00"
    assert days[0][2][0]["type"]=="lunch"
    with pytest.raises(DraftOutputError) as error:
        validated_draft(output,2)
    assert error.value.category=="draft_day_count"


def test_draft_local_cleanup_preserves_escaped_text_and_skips_model():
    req=TripRequest.model_validate(INPUT)
    guide='沿海看 "礁石"，间隔标记 ,} 保留。'
    row={"date":req.start_date,"attractions":[dict(spot("必去礼堂","09:00"),description=guide)]}
    encoded=json.dumps(row,ensure_ascii=False)
    decoded,_=planner.readable_draft('JSON:\n{"days":['+encoded+',],}')
    assert planner.validated_draft(decoded,1)[1][0][1][0].description==guide

    async def run():
        # 外层元数据被截断，完整日期仍可直接保存，不请求模型。
        _,prefix=planner.readable_draft('{"days":['+encoded+'],"budget":')
        runner=planner.PlannerRun(None,None,None,"")
        _,days=await runner.recover_draft(req,{},{"prefix":prefix},None)
        assert days[0][1][0].description==guide
    asyncio.run(run())


def test_graph_fills_only_missing_date_and_preserves_guide(faked, monkeypatch):
    dates=["2026-12-15","2026-12-16"]
    guide="贴着海湾看礁石的层次。走到靠海平台先回望海岸，把步行时间留给开阔处。"
    row={"date":dates[0],"attractions":[dict(spot("必去礼堂","09:00"),description=guide)]}
    requests=[]

    def model(messages,tools):
        requests.append((messages,tools))
        if len(requests)==1:
            return {"content":'{"days":['+json.dumps(row,ensure_ascii=False)+',{"date":"2026-12-16"'}
        assert not tools
        payload=json.loads(messages[-1]["content"].split("\n")[-1])
        assert payload["dates_to_fill"]==[dates[1]]
        assert guide not in messages[-1]["content"] and "严格等于待补日期数" in messages[-1]["content"]
        return {"content":json.dumps({"days":[{"date":dates[1],"attractions":[spot("艺术馆","10:00")]}]},ensure_ascii=False)}

    monkeypatch.setattr(faked,"agent_turn",model)
    itinerary=TripRequest.model_validate({**INPUT,"travel_days":2,"end_date":dates[1],
                                          "cities":[{**INPUT["cities"][0],"days":2}]})
    plan=asyncio.run(planner.AgentTripPlanner().plan_trip(itinerary))
    assert len(requests)==2
    assert [d.date for d in plan.days]==dates
    assert plan.days[0].attractions[0].description==guide
    assert plan.days[0].hotel.name=="固定酒店" and plan.days[0].attractions[0].locked
    assert all(day.attractions[0].location_verified for day in plan.days)


def test_salvage_cannot_shift_ambiguous_dates():
    row={"attractions":[spot("必去礼堂","09:00")]}
    for first in (row,dict(row,date="2026-12-16"),dict(row,date=["2026-12-15"])):
        _,_,saved=planner.salvage_draft(None,[first],"2026-12-15",2)
        assert not saved


def test_final_draft_uses_collected_tools_without_conversation_replay():
    snapshots=[]
    def model(messages,tools):
        snapshots.append(messages[:])
        if tools:
            return {"role":"assistant","reasoning_content":"irrelevant long reasoning",
                    "tool_calls":[{"id":"loc","type":"function","function":{"name":"resolve_location",
                        "arguments":'{"city":"阿那亚","place":"必去礼堂"}'}}]}
        assert [m["role"] for m in messages]==["system","user"]
        assert "必去礼堂" in messages[-1]["content"] and "verified" in messages[-1]["content"]
        return {"content":'{"days":[]}'}

    async def run():
        from unittest.mock import AsyncMock
        runner=planner.PlannerRun(None,SimpleNamespace(agent_turn=model),None,"")
        runner.call_tool=AsyncMock(return_value={"status":"verified","name":"必去礼堂"})
        token=budget.set(RunBudget())
        try:
            assert await runner.ask("测试",TripRequest.model_validate(INPUT),"draft",1,draft_context={})=={"days":[]}
            assert runner.call_tool.await_count==1 and len(snapshots)==2
        finally:
            budget.reset(token)
    asyncio.run(run())
