import asyncio
from unittest.mock import AsyncMock

import pytest

from app.agents import trip_planner_agent as agent
from app.models.schemas import ArrivalArrangement, Attraction, CityStay, DayAnchor, DayPlan, Hotel, Location, Meal, RouteLeg, TripPlan, TripRequest
from app.services import place_tools
from app.services.arrival_planning import arrival_ready, constrain_arrival_day
from app.services.stay_routing import route_stops


CITY = "青岛市"
STATION = {"id":"station", "name":"青岛站", "location":"120.31,36.07", "type":"交通设施服务;火车站;火车站", "adcode":"370202"}
LODGING = {"id":"inn", "name":"某某民宿", "location":"120.32,36.08", "typecode":"100200", "type":"住宿服务;旅馆招待所;旅馆招待所", "adcode":"370202"}


def anchor(row):
    lng, lat = map(float, row["location"].split(","))
    return DayAnchor(poi_id=row["id"], name=row["name"], location=Location(longitude=lng,latitude=lat))


def make_day(onward="direct", *, time="15:20", same=False):
    start = anchor(LODGING if same else STATION)
    end = anchor(LODGING)
    return DayPlan(date="2026-12-20",day_index=0,city=CITY,description="首日",
                   transportation="公共交通",accommodation="经济型",custom_anchors=True,start_anchor=start,
                   end_anchor=end,arrival_onward=onward,arrival_time=time,arrival_buffer_minutes=0 if same else 15,
                   hotel=Hotel(name=end.name,poi_id=end.poi_id,location=end.location),
                   attractions=[Attraction(name="栈桥", address="",location=Location(longitude=120.33,latitude=36.06),
                                           start_time="09:00",visit_duration=60,description="海边步道")])


def check_legs(day, minutes):
    names=[s[0] for s in route_stops(day)]
    day.route_legs=[RouteLeg(origin=a,destination=b,mode="transit",status="verified",duration_s=m*60)
                    for a,b,m in zip(names,names[1:],minutes)]


@pytest.mark.parametrize("code", sorted(place_tools.STAY_TYPE_CODES))
def test_stay_categories(code):
    assert place_tools.compact(dict(LODGING,typecode=code))["stay_candidate"] is True


def test_virtual_or_accessory_not_treated_as_stay():
    assert not place_tools.is_stay_place(dict(LODGING,typecode="980100"))
    assert not place_tools.is_stay_place(dict(LODGING,name="某某民宿停车场"))


def test_direct_plan_starts_after_arrival_and_real_transfer():
    day = make_day()
    check_legs(day,[25, 20])
    assert [name for name,_,_ in route_stops(day)] == ["青岛站","栈桥","某某民宿"]
    assert arrival_ready(day) == (16 * 60, False)
    assert constrain_arrival_day(day) == (False, True)
    assert day.attractions[0].start_time == "16:00"


def test_hotel_first_uses_both_legs_and_preserves_fixed_booking():
    day = make_day("hotel_first")
    check_legs(day,[15,30,30])
    assert [name for name,_,_ in route_stops(day)] == ["青岛站","某某民宿","栈桥","某某民宿"]
    assert arrival_ready(day) == (16 * 60 + 40, False)
    day.attractions[0].fixed_start_time = day.attractions[0].locked = True
    day.attractions[0].start_time = "16:00"
    constrain_arrival_day(day)
    assert day.attractions[0].start_time == "16:00"
    assert "schedule_conflict" in agent.day_issues(day, request())


def test_late_hotel_arrival_does_not_duplicate_stay_or_add_sightseeing():
    day = make_day("hotel_first",time="21:30",same=True)
    check_legs(day,[10,10])
    assert constrain_arrival_day(day)[0] is True
    assert not day.attractions
    assert [name for name,_,_ in route_stops(day)] == ["某某民宿"]


def test_no_arrangement_keeps_legacy_hotel_start():
    day = make_day()
    day.arrival_onward = day.start_anchor = day.end_anchor = None
    day.custom_anchors = False
    assert constrain_arrival_day(day) == (False, False)
    assert [name for name,_,_ in route_stops(day)] == ["某某民宿","栈桥","某某民宿"]
    assert CityStay(city=CITY,days=1).arrival is None


def test_arrival_suggestions_use_real_poi_categories_and_region(monkeypatch):
    wrong = dict(LODGING,id="wrong",adcode="330523")
    read=AsyncMock(return_value=({"pois":[LODGING,wrong]},None))
    monkeypatch.setattr(place_tools,"_read",read)
    rows, issue = asyncio.run(place_tools.suggestions(None,CITY,"某某",False,arrival=True,city_adcode="370200"))
    assert issue is None
    assert [p["id"] for p in rows] == ["inn"]
    assert rows[0]["stay_candidate"]
    assert read.call_args.args[-1] == "/v3/place/text"
    assert "types" not in read.call_args.kwargs
    assert read.call_args.kwargs["extensions"] == "all"


def test_arrival_search_requires_provider_full_fields_to_find_railway_station(monkeypatch):
    station = {"id":"harbin-station", "name":"哈尔滨站", "cityname":"哈尔滨市",
               "location":"126.63,45.76", "typecode":"150200"}
    async def amap_fixture(_client, endpoint, **params):
        assert endpoint == "/v3/place/text" and params["city"] == "230100"
        other = dict(station, id="other-city", name="其他城市车站", adcode="230200")
        hit = dict(station, adcode="230103") if params["extensions"] == "all" else station
        return {"pois":[hit, other]}, None

    monkeypatch.setattr(place_tools, "_read", amap_fixture)
    rows, issue = asyncio.run(place_tools.suggestions(None, "哈尔滨市", "哈尔滨站", False,
                                                     arrival=True, city_adcode="230100"))
    assert issue is None
    assert [row["name"] for row in rows] == ["哈尔滨站"]
    assert not rows[0]["stay_candidate"]


def request(*stays):
    stays=stays or (CityStay(city=CITY,days=1),)
    from datetime import date,timedelta
    n=sum(s.days for s in stays)
    return TripRequest(cities=stays,start_date="2026-12-20",end_date=(date(2026,12,20)+timedelta(days=n-1)).isoformat(),
                       travel_days=n,transportation="公共交通",accommodation="经济型")


def test_planner_reuses_confirmed_arrival_hotel_for_city_only(monkeypatch):
    a=CityStay(city=CITY,days=2,city_adcode="370200",arrival=ArrivalArrangement(poi_id="inn",time="15:20",use_as_stay=True))
    b=CityStay(city="济南市",days=1,city_adcode="370100",arrival=ArrivalArrangement(period="evening",onward="direct"))
    req=request(a,b)
    run=agent.PlannerRun(None,None,None,"")
    run.search=AsyncMock(return_value="示例")
    run.ask=AsyncMock(return_value={"days":[
        {"attractions":[{"name":"栈桥","start_time":"16:30"}]},
        {"attractions":[{"name":"小鱼山","start_time":"09:00"}]},
        {"attractions":[]},
    ]})
    monkeypatch.setattr(agent,"preferred_weather",AsyncMock(return_value=[]))
    monkeypatch.setattr(agent,"lookup_poi",AsyncMock(return_value=(LODGING,None)))
    routes=AsyncMock()
    monkeypatch.setattr(agent,"enrich_routes",routes)
    async def plan():
        state={"request":req}
        state.update(await run.prepare(state))
        state.update(await run.draft(state))
        return await run.verify(state)
    out=asyncio.run(plan())["plan"]
    assert out.days[0].start_anchor.poi_id == out.days[0].hotel.poi_id == "inn"
    assert out.days[0].arrival_onward == "hotel_first"
    assert out.days[1].arrival_onward is None
    assert out.days[1].hotel.poi_id == "inn"
    assert out.days[2].hotel is None and out.days[2].arrival_period == "evening"
    assert routes.call_args_list[0].kwargs["hotel_groups"] == [([2],"经济型")]


def test_arrival_day_discards_lunch_in_model_draft():
    day = make_day(time="13:00")
    check_legs(day,[40,20])
    day.meals = [Meal(type=kind,name=kind) for kind in ("breakfast","lunch","dinner")]
    assert arrival_ready(day) == (13*60+55,False)
    constrain_arrival_day(day)
    assert [m.type for m in day.meals] == ["dinner"]


@pytest.mark.parametrize(("arrival","visit","food_preference","expected"), [
    ("16:00","19:30",False,["晚餐"]),
    ("16:00","19:30",True,["晚餐"]),
    ("16:00","20:15",False,[]),
    ("16:00","20:15",True,[]),
    (None,"20:15",False,["午餐"]),
])
def test_restaurant_hints_respect_arrival_window(monkeypatch, arrival, visit, food_preference, expected):
    day = make_day(time=arrival)
    if arrival is None:
        day.arrival_onward = None
    day.attractions[0].location_verified = True
    day.attractions[0].start_time = visit
    nearby = AsyncMock(return_value=([{"name":"测试餐厅","id":"food","address":"示例街"}],None))
    monkeypatch.setattr(agent,"nearby",nearby)
    req = request()
    if food_preference:
        req.preferences = ["美食"]
    plan = TripPlan(city=day.city,start_date=day.date,end_date=day.date,days=[day],overall_suggestions="")
    run = agent.PlannerRun(None,None,None,"")
    run.enrich_selected_meals = AsyncMock()
    result = asyncio.run(run.finish({"request":req,"plan":plan,"notes":[]}))
    assert [hint["meal"] for hint in result["plan"].days[0].food_hints] == expected
    assert nearby.await_count == len(expected)
