"""覆盖跨城美团冷却、大理市区划识别及高德兜底。"""
import asyncio
from collections import deque
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.models.schemas import Attraction, DayPlan, Location, RouteLeg
from backend.app.services import meituan_hotel as meituan, stay_routing as routing


def day(city, code, index, *, spot=True):
    return DayPlan(
        city=city, map_city=city, city_adcode=code, date=(date.today()+timedelta(days=5+index)).isoformat(),
        day_index=index, description="", transportation="步行", accommodation="高档型",
        attractions=[Attraction(name=city+"测试点", address="", description="", start_time="10:00",
                               visit_duration=60, location=Location(longitude=100.16+index,latitude=25.68),
                               location_verified=True)] if spot else [],
    )


def poi(code, name, identifier, label="大理白族自治州"):
    return {"adcode":code,"id":identifier,"name":name,"cityname":label,"address":"测试路",
            "location":"100.18,25.69","type":"住宿服务;宾馆酒店;宾馆酒店"}


def test_meituan_accepts_dali_county_adcode_but_not_other_counties(monkeypatch):
    picked=day("大理市","532901",0,spot=False)
    search=AsyncMock(return_value={"pois":[poi("532922","外县酒店","OTHER"),poi("532901","大理市酒店","DALI")]})
    monkeypatch.setattr(meituan,"amap",search)
    result=asyncio.run(meituan.locate_candidate(None,{"name":"高德测试酒店"},picked,picked.city))
    assert result["poi_id"]=="DALI"
    assert search.await_args.kwargs["city"]=="532901" and search.await_count==1


def test_amap_fallback_uses_county_code_not_prefecture_name(monkeypatch):
    picked=day("大理市","532901",0)
    search=AsyncMock(return_value={"pois":[poi("532922","外县酒店","OTHER"),poi("532901","大理市酒店","DALI")]})
    monkeypatch.setattr(routing,"amap",search)

    async def unused_route(*_):
        raise AssertionError("只剩一家，不必重复试算")

    asyncio.run(routing.recommend_for_group(None,[picked],"高档型","步行",unused_route,None))
    assert picked.hotel is not None and picked.hotel.poi_id=="DALI"
    assert all(x.kwargs["city"]=="532901" for x in search.await_args_list)


def test_auto_groups_wait_across_cities_and_manual_query_does_not_queue(monkeypatch):
    dali, kunming=day("大理市","532901",0),day("昆明市","530100",1)
    clock=[100.0]
    calls=[]
    events=[]

    async def wait(seconds):
        clock[0]+=seconds

    async def query(city, *args):
        calls.append((city,clock[0]))
        clock[0]+=20
        return [{"name":city+"酒店","tier":"高档型","rating":"4.8","masked_price":"","meituan_address":"",
                 "url":"https://hotel.meituan.com/test"}]

    async def locate(_,card,day,city):
        return {**card,"map_name":card["name"],"address":"","poi_id":day.city_adcode,"minutes":10,
                "location":{"longitude":100.16,"latitude":25.68}}

    async def run():
        monkeypatch.setattr(meituan,"LOCK",asyncio.Lock())
        monkeypatch.setattr(meituan,"CACHE",{})
        monkeypatch.setattr(meituan,"ATTEMPTS",deque())
        monkeypatch.setattr(meituan,"monotonic",lambda:clock[0])
        monkeypatch.setattr(meituan,"asyncio",SimpleNamespace(sleep=wait,gather=asyncio.gather,
                            wait_for=asyncio.wait_for,TimeoutError=asyncio.TimeoutError))
        monkeypatch.setattr(meituan,"metered_hotel_cards",query)
        monkeypatch.setattr(meituan,"locate_candidate",locate)
        monkeypatch.setattr(meituan.planning_meter,"agent_event",lambda *a,**kw:events.append((a,kw)))
        assert await meituan.apply_planning_hotels([dali],"高档型",wait_for_slot=True)
        with pytest.raises(meituan.HotelReferenceError,match="较频繁"):
            await meituan.hotel_reference([kunming],0,"高档型")
        assert await meituan.apply_planning_hotels([kunming],"高档型",wait_for_slot=True)
        assert (dali.hotel.source,kunming.hotel.source)==("meituan","meituan")

    asyncio.run(run())
    assert calls==[("大理市",100.0),("昆明市",130.0)]
    queue=[kw for args,kw in events if args==("limit","hotel_search","queued")]
    assert len(queue)==1 and queue[0]["day"]==2 and queue[0]["elapsed_ms"]==10_000


def test_enrich_shares_wait_budget_and_also_queues_single_city(monkeypatch):
    choose=AsyncMock(return_value=True)
    monkeypatch.setattr(meituan,"apply_planning_hotels",choose)
    monkeypatch.setattr(routing,"amap_key",lambda:"synthetic")
    days=[day("大理市","532901",0,spot=False),day("昆明市","530100",1,spot=False)]
    asyncio.run(routing.enrich_routes(None,days,"步行",hotel_groups=[([0],"高档型"),([1],"高档型")],use_meituan=True))
    budgets=[c.kwargs["wait_budget"] for c in choose.await_args_list]
    assert len(budgets)==2 and budgets[0] is budgets[1] and budgets[0].remaining==15
    choose.reset_mock()
    asyncio.run(routing.enrich_routes(None,days[:1],"步行",hotel_groups=[([0],"高档型")],use_meituan=True))
    assert choose.await_args.kwargs["wait_budget"].remaining==15
    assert choose.await_args.kwargs["wait_budget"] is not budgets[0]

@pytest.mark.parametrize("elapsed,waiters,waited", [(22,0,8),(5,0,None),(22,1,None)])
def test_automatic_queue_only_waits_for_a_slot_within_budget(monkeypatch, elapsed, waiters, waited):
    """验证短冷却、长冷却和前面有人排队的三个边界。"""
    picked=day("大理市","532901",0)
    clock=[100.0+elapsed]
    calls=[]
    events=[]

    async def sleep(seconds):
        clock[0]+=seconds

    async def query(*_):
        calls.append(clock[0])
        return []

    async def run():
        monkeypatch.setattr(meituan,"LOCK",asyncio.Lock())
        monkeypatch.setattr(meituan,"CACHE",{})
        monkeypatch.setattr(meituan,"ATTEMPTS",deque([100.0]))
        monkeypatch.setattr(meituan,"_WAITING",set(object() for _ in range(waiters)))
        monkeypatch.setattr(meituan,"monotonic",lambda:clock[0])
        monkeypatch.setattr(meituan,"asyncio",SimpleNamespace(sleep=sleep,gather=asyncio.gather,timeout=asyncio.timeout))
        monkeypatch.setattr(meituan,"metered_hotel_cards",query)
        monkeypatch.setattr(meituan.planning_meter,"agent_event",lambda *a,**kw:events.append((a,kw)))
        budget=meituan.HotelWaitBudget()
        if waited is None:
            with pytest.raises(meituan.HotelReferenceError) as exc:
                await meituan.hotel_reference([picked],0,"高档型",wait_budget=budget)
            assert exc.value.reason=="queue_timeout" and budget.remaining==15 and calls==[]
            assert events[-1][0]==("limit","hotel_search","queue_skipped")
        else:
            await meituan.hotel_reference([picked],0,"高档型",wait_budget=budget)
            assert calls==[130.0] and budget.remaining==15-waited
            assert events[-1][0]==("limit","hotel_search","queued")
        assert not meituan.LOCK.locked() and len(meituan._WAITING)==waiters

    asyncio.run(run())


def test_queue_timeout_releases_waiter_without_calling_provider(monkeypatch):
    picked=day("昆明市","530100",0)

    async def run():
        lock=asyncio.Lock()
        await lock.acquire()
        monkeypatch.setattr(meituan,"LOCK",lock)
        monkeypatch.setattr(meituan,"CACHE",{})
        monkeypatch.setattr(meituan,"ATTEMPTS",deque())
        monkeypatch.setattr(meituan,"_WAITING",set())
        query=AsyncMock()
        monkeypatch.setattr(meituan,"metered_hotel_cards",query)
        budget=meituan.HotelWaitBudget(0.01)
        with pytest.raises(meituan.HotelReferenceError) as exc:
            await meituan.hotel_reference([picked],0,"高档型",wait_budget=budget)
        assert exc.value.reason=="queue_timeout"
        assert not meituan._WAITING and lock.locked() and query.await_count==0
        assert budget.remaining==0
        lock.release()

    asyncio.run(run())
