"""Authenticated acceptance tests. Use only isolated test storage with club settings."""
import asyncio
import contextlib
from datetime import date
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.app.api.main import app
from backend.app.api.routes import trip
from backend.app.club import store, secrets_file
from backend.app.services.destination_cities import Destination

assert os.environ.get("OPENTRIP_TEST_ISOLATED") == "1", "Refusing to test against live data"
assert store.ENABLED and store.LOCAL_HTTP and str(store.DATA).startswith("/tmp/") and not store.DB.exists()

ADMIN = {"username":"demo_admin","password":"synthetic-admin-12345"}
A = {"username":"guest_one","password":"synthetic-guest-12345"}
B = {"username":"guest_two","password":"synthetic-guest-67890"}

class ClubAcceptance(unittest.TestCase):
    def test_club_lifecycle(self):
        stage = []
        async def fake_plan(task_id, request):
            stage.append(task_id)
            await asyncio.sleep(0.06)
            await trip._update_task_state(task_id,status="completed",stage="completed",progress=100,result={
                "success":True,"plan_id":task_id,"data":{"city":request.city,"start_date":request.start_date,
                "end_date":request.end_date,"days":[],"weather_info":[],"overall_suggestions":"only owner can see"}
            })
        trip._run_trip_planning = fake_plan
        store.DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
        with sqlite3.connect(store.DB) as old:
            old.executescript(store.SCHEMA.replace(",\n code_ciphertext BLOB",""))
            old.execute("INSERT INTO invites(id,digest,label,expires,max_uses,created) VALUES(?,?,?,?,?,?)",
                        ("legacy",store.digest("synthetic-legacy-code"),"old invite",store.now()+3600,1,1))
        with contextlib.ExitStack() as stack:
            async def city_fixture(client, code, name):
                return Destination("青岛市","370200","山东省") if (code,name) == ("370200","青岛市") else None
            stack.enter_context(patch.object(trip,"validate_city",city_fixture))
            admin = stack.enter_context(TestClient(app,base_url=store.ORIGIN,headers={"Origin":store.ORIGIN}))
            a = stack.enter_context(TestClient(app,base_url=store.ORIGIN,headers={"Origin":store.ORIGIN}))
            b = TestClient(app,base_url=store.ORIGIN,headers={"Origin":store.ORIGIN})
            public = TestClient(app,base_url=store.ORIGIN,headers={"Origin":store.ORIGIN})
            with store.connection(True) as db:
                db.execute("INSERT INTO users(id,username,password_hash,role,created) VALUES(?,?,?,'admin',?)",
                           ("root",ADMIN["username"],store.password_hash(ADMIN["password"]),store.now()))
            self.assertEqual(public.get("/api/trip/history").status_code,401)
            self.assertEqual(public.get("/api/auth/session").json(),{"enabled":True,"user":None})
            self.assertEqual(admin.post("/api/auth/login",headers={"Origin":"https://other.example"},json=ADMIN).status_code,403)
            result=admin.post("/api/auth/login",json=ADMIN)
            self.assertEqual(result.status_code,200,result.text)
            self.assertIn("HttpOnly",result.headers["set-cookie"])
            # Invite use is atomic, no role can be supplied from the client.
            one = admin.post("/api/admin/invites",json={"label":"first","max_uses":1}).json()
            two = admin.post("/api/admin/invites",json={"label":"second","max_uses":2}).json()
            self.assertEqual(one["record"]["id"],one["id"])
            self.assertEqual(one["record"]["uses"],0)
            self.assertEqual(one["record"]["code"],one["code"])
            self.assertNotIn("digest",one["record"])
            invites_resp = admin.get("/api/admin/invites")
            self.assertEqual(invites_resp.status_code,200)
            self.assertEqual(invites_resp.headers["cache-control"],"no-store")
            self.assertEqual([x["id"] for x in invites_resp.json()],[two["id"],one["id"],"legacy"])
            self.assertEqual(invites_resp.json()[0]["code"],two["code"])
            self.assertEqual(invites_resp.json()[1]["code"],one["code"])
            self.assertIsNone(invites_resp.json()[2]["code"])
            self.assertEqual(invites_resp.json()[2]["revoked"],0)
            self.assertNotIn("digest",invites_resp.text)
            self.assertNotIn("code_ciphertext",invites_resp.text)
            with store.connection() as db:
                sealed = db.execute("SELECT code_ciphertext FROM invites WHERE id=?", (one["id"],)).fetchone()[0]
                self.assertNotIn(one["code"].encode(),sealed)
                self.assertEqual(secrets_file.cipher().decrypt(sealed).decode(),one["code"])
            with patch("backend.app.club.routes.cipher", side_effect=OSError):
                self.assertEqual(admin.get("/api/admin/invites").status_code,503)
                self.assertEqual(admin.post("/api/admin/invites",json={"label":"no key"}).status_code,503)
            self.assertEqual(len(admin.get("/api/admin/invites").json()),3)
            self.assertEqual(a.post("/api/auth/register",json={**A,"invite":one["code"],"role":"admin"}).status_code,422)
            self.assertEqual(a.post("/api/auth/register",json={**A,"invite":one["code"]}).status_code,200)
            self.assertEqual(b.post("/api/auth/register",json={**B,"invite":one["code"]}).status_code,400)
            self.assertEqual(b.post("/api/auth/register",json={**B,"invite":two["code"]}).status_code,200)
            self.assertEqual(admin.delete("/api/admin/invites/"+two["id"]).status_code,200)
            invite_records = {x["id"]:x for x in admin.get("/api/admin/invites").json()}
            self.assertEqual(invite_records[one["id"]]["uses"],1)
            self.assertEqual(invite_records[one["id"]]["used_by"][0]["username"],A["username"])
            self.assertEqual(invite_records[two["id"]]["revoked"],1)
            self.assertEqual(a.get("/api/auth/session").json()["user"]["role"],"user")
            self.assertEqual(a.get("/api/admin/users").status_code,403)
            self.assertEqual(a.get("/api/admin/invites").status_code,403)
            self.assertNotIn(one["code"],a.get("/api/admin/invites").text)
            self.assertEqual(a.get("/api/settings").status_code,403)
            self.assertEqual(a.put("/api/settings",json={"openai_api_key":"fake"}).status_code,403)
            self.assertEqual(a.get("/api/memory/list",params={"user_id":"root"}).status_code,404)
            self.assertEqual(a.get("/api/poi/image",params={"name":"公开景点"}).status_code,404)
            self.assertEqual(admin.put("/api/settings",json={"openai_api_key":"mock-secret-never-echo","openai_model":"mock"}).status_code,200)
            self.assertNotIn("mock-secret-never-echo",admin.get("/api/settings").text)
            self.assertEqual(secrets_file.load()["openai_api_key"],"mock-secret-never-echo")
            self.assertNotIn(b"mock-secret-never-echo",secrets_file.OVERRIDES.read_bytes())
            self.assertNotIn("openai",a.get("/api/settings/public").text)
            uid=a.get("/api/auth/session").json()["user"]["id"]
            self.assertEqual(admin.patch("/api/admin/users/"+uid,json={"quota":1}).status_code,200)
            payload={"cities":[{"city":"青岛市","city_adcode":"370200","days":1}],"start_date":"2027-04-10","end_date":"2027-04-10","travel_days":1,"transportation":"步行","accommodation":"经济型酒店"}
            blocked = a.post("/api/trip/plan",headers={"Idempotency-Key":"unique-acceptance-missing"},json=payload)
            self.assertEqual(blocked.status_code,503,blocked.text)
            self.assertIn("未扣生成额度",blocked.json()["detail"])
            self.assertEqual(admin.get("/api/admin/trips").json()["items"],[])
            self.assertEqual(admin.put("/api/settings",json={"tavily_api_key":"mock-search-test-only"}).status_code,200)
            q=a.post("/api/trip/plan",headers={"Idempotency-Key":"unique-acceptance-one"},json=payload)
            self.assertEqual(q.status_code,200,q.text)
            ident=q.json()["task_id"]
            again=a.post("/api/trip/plan",headers={"Idempotency-Key":"unique-acceptance-one"},json=payload)
            self.assertEqual(again.json()["task_id"],ident)
            self.assertEqual(b.get(f"/api/trip/status/{ident}").status_code,404)
            self.assertEqual(admin.get(f"/api/trip/status/{ident}").status_code,404)
            self.assertEqual(b.patch(f"/api/trip/status/{ident}/text/0",json={"spots":[]}).status_code,404)
            self.assertEqual(b.post(f"/api/trip/status/{ident}/map/0").status_code,404)
            self.assertEqual(b.put(f"/api/trip/status/{ident}/anchors/0",json={"mode":"default"}).status_code,404)
            self.assertEqual(b.post("/api/chat/ask",json={"plan_id":ident,"message":"测试"}).status_code,404)
            socket_url=store.ORIGIN.replace("http://","ws://")+"/api/trip/ws/"+ident
            with self.assertRaises(WebSocketDisconnect):
                with b.websocket_connect(socket_url,headers={"Origin":store.ORIGIN}) as ws:
                    ws.receive_json()
            with a.websocket_connect(socket_url,headers={"Origin":store.ORIGIN}) as ws:
                for i in range(8):
                    if ws.receive_json()["status"]=="completed": break
                else: self.fail("no completed event")
            self.assertEqual(a.get(f"/api/trip/status/{ident}").json()["status"],"completed")
            self.assertEqual(a.get("/api/trip/history").json()["items"][0]["plan_id"],ident)
            self.assertEqual(b.get("/api/trip/history").json()["items"],[])
            self.assertEqual(len(stage),1)
            self.assertEqual(a.post("/api/trip/plan",headers={"Idempotency-Key":"unique-acceptance-two"},json=payload).status_code,429)
            self.assertNotIn("only owner",admin.get("/api/admin/trips?user=guest_one").text)
            self.assertIn("only owner",admin.get(f"/api/admin/trips/{ident}").text)
            self.assertIn("trip.view",admin.get("/api/admin/audit").text)
            self.assertEqual(admin.patch("/api/admin/users/"+uid,json={"active":False}).status_code,200)
            self.assertEqual(a.get(f"/api/trip/status/{ident}").status_code,401)
            self.assertEqual(admin.patch("/api/admin/users/"+uid,json={"active":True}).status_code,200)
            self.assertIsNone(a.get("/api/auth/session").json()["user"])
        # A second application startup sees saved history, and a SQLite backup is independently readable.
        with TestClient(app,base_url=store.ORIGIN,headers={"Origin":store.ORIGIN}) as new_a:
            self.assertEqual(new_a.post("/api/auth/login",json=A).status_code,200)
            self.assertEqual(new_a.get("/api/trip/history").json()["items"][0]["plan_id"],ident)
        output=store.DATA/"restore-test.db"
        subprocess.run([sys.executable,"-m","backend.app.club.manage","backup",str(output)],check=True)
        with sqlite3.connect(output) as restored:
            self.assertEqual(restored.execute("SELECT owner FROM trips WHERE id=?",(ident,)).fetchone()[0],uid)
            self.assertEqual(restored.execute("SELECT count FROM usage WHERE owner=? AND day=? AND kind='plan'",(uid,store.day())).fetchone()[0],1)
            sql_dump="\n".join(restored.iterdump())
            self.assertNotIn(one["code"],sql_dump)
            self.assertNotIn(A["password"],sql_dump)

if __name__=="__main__":
    unittest.main()
