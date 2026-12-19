import asyncio
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException
from openai import OpenAI
from starlette.requests import Request

from backend.app.agents.trip_planner_agent import trace_node
from backend.app.club import planning_meter as meter, store
from backend.app.club.routes import trip_usage
from backend.app.models.schemas import Attraction, DayPlan, Location
from backend.app.services import llm_service, meituan_hotel, stay_routing
from backend.app.services.attraction_research import search_tavily_guides


class PlanningMeterTest(unittest.IsolatedAsyncioTestCase):
    async def test_meituan_attempt_cache_and_vendor(self):
        """美团只计实际查询，缓存和失败原因独立展示。"""
        with TemporaryDirectory() as temp:
            root=Path(temp)
            with patch.object(store,"DATA",root), patch.object(store,"DB",root/"opentrip.db"):
                store.initialize()
                with store.connection(True) as db:
                    db.execute("INSERT INTO users(id,username,password_hash,role,created) VALUES('owner','owner','test','admin',0)")
                self.assertEqual(store.reserve_task({"id":"owner"},"hotel-task","test-1",
                                                    {"request_payload":{"city":"威海"}})[0],"created")
                day=DayPlan(date=(date.today()+timedelta(days=2)).isoformat(),day_index=0,city="威海",
                            description="",transportation="步行",accommodation="高端酒店",
                            attractions=[Attraction(name="火炬八街",address="文化西路",description="",
                                visit_duration=60,location=Location(longitude=122.1,latitude=37.5),
                                location_verified=True,start_time="10:00")])
                cli=AsyncMock(side_effect=["酒店资料暂无", meituan_hotel.HotelReferenceError("private-token-value","timeout")])
                with patch.object(meituan_hotel,"query_cli",cli), patch.object(meituan_hotel,"CACHE",{}), patch.object(meituan_hotel,"ATTEMPTS",meituan_hotel.deque()):
                    with meter.scope("hotel-task"):
                        result=await meituan_hotel.hotel_reference([day],0,"高端酒店")
                        self.assertFalse(result["cached"])
                        self.assertTrue((await meituan_hotel.hotel_reference([day],0,"高端酒店"))["cached"])
                        with self.assertRaises(meituan_hotel.HotelReferenceError):
                            await meituan_hotel.metered_hotel_cards("威海","raw secret-token",None,1)
                        meter.agent_event("tool","resolve_location","ok")
                        meter.agent_event("tool","lookup_guides","ok")
                        meter.agent_event("verify","meituan_hotel","fallback_timeout")
                self.assertEqual(cli.await_count,2)
                detail=meter.read("hotel-task")
                row=detail["services"][0]
                self.assertEqual((row["provider"],row["service"],row["attempts"],row["ok"]),("meituan","hotel_search",2,1))
                self.assertEqual(row["failures"],[{"code":"timeout","count":1}])
                events=detail["agent_events"]
                self.assertEqual([event["provider"] for event in events],["meituan","meituan","meituan","amap","tavily","meituan"])
                self.assertEqual(events[0]["tool_args"]["area"],"火炬八街")
                self.assertEqual(events[1]["phase"],"cache")
                self.assertNotIn("private-token-value",str(detail))
                self.assertNotIn("raw secret-token",str(detail))
                self.assertEqual(meter.usage_statistics("day",store.day(),"meituan")["totals"]["attempts"],2)

    async def test_workflow_replay_boundaries_and_meituan_queue(self):
        """通过原有 SQLite 计量读取节点状态和两种住宿排队结果。"""
        with TemporaryDirectory() as temp:
            root=Path(temp)
            with patch.object(store,"DATA",root), patch.object(store,"DB",root/"opentrip.db"):
                store.initialize()
                with store.connection(True) as db:
                    db.execute("INSERT INTO users(id,username,password_hash,role,created) VALUES('owner','owner','test','admin',0)")
                self.assertEqual(store.reserve_task({"id":"owner"},"workflow-task","one",
                    {"request_payload":{"city":"威海"}})[0],"created")

                async def verify(state):
                    meter.agent_event("limit","hotel_search","queue_skipped",day=1)
                    meter.agent_event("verify","meituan_hotel","fallback_queue_timeout",day=1)
                    for _ in range(180):
                        meter.agent_event("service","amap","ok")
                    return {"plan":state}

                async def failed(_):
                    raise RuntimeError("private upstream response")

                async def cancelled(_):
                    raise asyncio.CancelledError

                with meter.scope("workflow-task"):
                    self.assertEqual(await trace_node("verify",verify)({"example":1}),{"plan":{"example":1}})
                    with self.assertRaises(RuntimeError):
                        await trace_node("repair",failed)({})
                    with self.assertRaises(asyncio.CancelledError):
                        await trace_node("finish",cancelled)({})
                detail=meter.read("workflow-task")
                phases=[(item["phase"],item["outcome"]) for item in detail["agent_events"] if item["action"]=="workflow_node"]
                self.assertEqual(phases,[("verify","started"),("verify","ok"),("repair","started"),
                    ("repair","failed"),("finish","started"),("finish","cancelled")])
                self.assertEqual([(item["provider"],item["outcome"]) for item in detail["agent_events"] if item["provider"]=="meituan"],
                    [("meituan","queue_skipped"),("meituan","fallback_queue_timeout")])
                self.assertEqual(sum(x["action"]!="workflow_node" for x in detail["agent_events"]),180)
                self.assertNotIn("private upstream response",str(detail))
                self.assertEqual(detail["services"],[])

    async def test_real_request_boundaries_and_admin_access(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(store, "DATA", root), patch.object(store, "DB", root / "opentrip.db"):
                store.initialize()
                with store.connection(True) as db:
                    for who in ("owner", "other"):
                        db.execute("INSERT INTO users(id,username,password_hash,role,created) VALUES(?,?,?,'user',0)",
                                   (who, who, "test"))
                    db.execute("INSERT INTO trips VALUES('legacy','owner','old','青岛','','','completed','{}',1,1)")
                payload = {"request_payload":{"city":"青岛"}}
                self.assertEqual(store.reserve_task({"id":"owner"}, "plan-1", "one", payload)[0], "created")
                self.assertEqual(store.reserve_task({"id":"owner"}, "duplicate", "one", payload)[0], "duplicate")
                self.assertEqual(store.reserve_task({"id":"other"}, "plan-2", "two", payload)[0], "created")
                self.assertFalse(meter.read("legacy")["tracked"])
                self.assertEqual(meter.read("plan-1")["services"], [])
                self.assertIsNone(meter.read("duplicate"))

                hits = []
                def chat(request):
                    hits.append(request.url.path)
                    if len(hits) == 1:
                        return httpx.Response(429, headers={"Retry-After":"0.01"},
                                              json={"error":{"message":"retry"}})
                    return httpx.Response(200,json={"id":"mock", "object":"chat.completion","created":1,
                        "model":"example-model","choices":[{"index":0,"finish_reason":"stop",
                        "message":{"role":"assistant","content":"ok"}}],
                        "usage":{"prompt_tokens":12,"completion_tokens":7,"total_tokens":19}})
                amap_hits = []
                async def amap_handler(request):
                    amap_hits.append(request.url.path)
                    if "transit" in request.url.path:
                        return httpx.Response(200,json={"status":"0","infocode":"10045","info":"sensitive-provider-text"})
                    return httpx.Response(200,json={"status":"1","infocode":"10000"})
                async with httpx.AsyncClient(transport=httpx.MockTransport(amap_handler)) as http:
                    # A call outside the scoped task must not land under any trip.
                    with patch.object(stay_routing, "amap_key", return_value="synthetic-not-logged"):
                        await stay_routing.amap(http, "/v3/place/text")
                        with meter.scope("plan-1"):
                            llm = llm_service.DirectOpenAILLM("default", "synthetic-not-logged", "https://example.test/v1", 3)
                            llm._client.close()
                            llm._client = OpenAI(api_key="synthetic-not-logged",base_url="https://example.test/v1",
                                http_client=httpx.Client(transport=httpx.MockTransport(chat), event_hooks={
                                    "request":[llm_service._record_request], "response":[meter.model_response]}))
                            try:
                                out = await asyncio.to_thread(llm.invoke, [], stream=False, model="example-model")
                                self.assertEqual(out,"ok")
                            finally:
                                llm._client.close()
                            self.assertEqual(await stay_routing.amap(http, "/v3/direction/transit/integrated"), {})
                            await stay_routing.amap(http, "/v3/direction/driving")
                        with meter.scope("plan-2"):
                            await stay_routing.amap(http, "/v3/place/around")
                hits_search = []
                def search(request):
                    hits_search.append(request.url.path)
                    if len(hits_search) == 1:
                        return httpx.Response(429)
                    return httpx.Response(200, json={"results":[{
                        "url":"https://example.test/guide","title":"Guide","content":"Sample guide"}]})
                with meter.scope("plan-2"):
                    with self.assertRaisesRegex(ValueError,"额度"):
                        await search_tavily_guides("青岛","synthetic-not-logged",transport=httpx.MockTransport(search))
                    await search_tavily_guides("青岛","synthetic-not-logged",transport=httpx.MockTransport(search))
                req = Request({"type":"http","headers":[]})
                req.state.club_user={"role":"user"}
                with self.assertRaises(HTTPException) as denied:
                    await trip_usage("plan-1", req)
                self.assertEqual(denied.exception.status_code,403)
                req.state.club_user={"role":"admin"}
                with store.connection(True) as conn:
                    conn.execute("UPDATE trips SET status='failed' WHERE id='plan-1'")
                data = await trip_usage("plan-1", req)
                self.assertEqual(data["status"], "failed")
                self.assertTrue(data["tracked"])
                summary={item["service"]: item for item in data["services"]}
                self.assertEqual(len(hits),2)
                self.assertEqual(set(summary),{"transit","driving","example-model"})
                self.assertEqual((summary["transit"]["attempts"],summary["transit"]["ok"]), (1,0))
                self.assertEqual(summary["transit"]["failures"],[{"code":"amap_10045","count":1}])
                self.assertNotIn("sensitive-provider-text",str(data))
                self.assertEqual((summary["driving"]["attempts"],summary["driving"]["ok"]), (1,1))
                model=summary["example-model"]
                self.assertEqual((model["attempts"],model["ok"],model["input_tokens"],model["output_tokens"]), (2,1,12,7))
                self.assertEqual(model["failures"],[{"code":"http_429","count":1}])
                second = {x["service"]: x for x in meter.read("plan-2")["services"]}
                self.assertEqual(set(second), {"nearby","basic_search"})
                self.assertEqual((second["basic_search"]["attempts"],second["basic_search"]["ok"]), (2,1))
                self.assertEqual(second["basic_search"]["failures"],[{"code":"http_429","count":1}])
                self.assertNotIn("synthetic",str(data))
                self.assertFalse(meter.active())
