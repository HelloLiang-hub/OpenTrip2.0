"""出发待办的生成保底、真实路由持久化和所有权回归。"""
import json

from fastapi.testclient import TestClient

from backend.app.api.main import app
from backend.app.api.routes import trip
from backend.app.club import store as club
from backend.app.services.departure_checklist import build_departure_checklist, normalize_departure_suggestions

BASE="https://travel.test"
PATH="/api/trip/status/ready/departure-checklist"
PLAN={
    "city":"安吉县",
    "days":[{"attractions":[{"reservation_required":True}],"transportation":"自驾","is_transfer_day":True}],
    "weather_info":[{"day_weather":"小雨"}],
    "departure_suggestions":[{"title":"防滑登山鞋","detail":"竹海台阶如有湿滑留意脚下","group":"on_the_road"}],
}


def test_clean_model_and_plan_specific_context():
    raw=[None, {"title":" 防滑  \n 登山鞋 ","group":"unknown","detail":"适合步行"},
         {"title":"防滑登山鞋","group":"essentials"},{"title":{}},{"title":"☂"}]
    assert len(normalize_departure_suggestions(raw))==1
    items, source=build_departure_checklist(PLAN)
    titles={x["title"] for x in items}
    assert source=="agent"
    assert {"身份证件","景点预约凭证","便携雨具","驾驶及车辆证件","核对跨城到站信息","防滑登山鞋"} <= titles
    assert items == build_departure_checklist(PLAN)[0]
    old, source=build_departure_checklist({})
    assert source=="basic" and len(old)>=6


def test_checklist_loads_and_persists_locally_without_changing_plan(tmp_path,monkeypatch):
    monkeypatch.setattr(club,"ENABLED",False)
    monkeypatch.setattr(trip,"_TASKS_DATA_DIR",tmp_path)
    task={"status":"completed","result":{"data":PLAN}}
    monkeypatch.setattr(trip,"_tasks",{"ready":task,"unfinished":{"status":"processing"}})
    client=TestClient(app)
    items=client.get(PATH).json()["items"]
    assert not (tmp_path/"departure_checks.sqlite3").exists()
    item=items[0]["id"]
    assert not items[0]["checked"]
    assert client.patch(f"{PATH}/{item}",json={"checked":"true"}).status_code==422
    assert client.patch(f"{PATH}/unknown",json={"checked":True}).status_code==404
    assert client.patch(f"{PATH}/{item}",json={"checked":True}).json()["items"][0]["checked"]
    assert TestClient(app).get(PATH).json()["items"][0]["checked"]
    assert (tmp_path/"departure_checks.sqlite3").stat().st_mode & 0o777==0o600
    assert not client.patch(f"{PATH}/{item}",json={"checked":False}).json()["items"][0]["checked"]
    assert client.get(PATH.replace("ready","unfinished")).status_code==404
    assert task["result"]["data"]==PLAN


def test_checklist_requires_owner_and_tracks_trip_deletion(tmp_path,monkeypatch):
    monkeypatch.setattr(club,"ENABLED",True)
    monkeypatch.setattr(club,"ORIGIN",BASE)
    monkeypatch.setattr(club,"DATA",tmp_path)
    monkeypatch.setattr(club,"DB",tmp_path/"club.sqlite3")
    monkeypatch.setattr(trip,"_tasks",{"ready":{"status":"completed","result":{"data":PLAN}}})
    club.initialize()
    with club.connection(True) as con:
        for ident,role in [("owner","user"),("other","admin")]:
            con.execute("INSERT INTO users(id,username,password_hash,role,created) VALUES(?,?,?,?,?)",(ident,ident,"unused",role,1))
            con.execute("INSERT INTO sessions VALUES(?,?,?)",(club.digest(ident),ident,club.now()+3600))
        con.execute("INSERT INTO trips VALUES(?,?,?,?,?,?,?,?,?,?)",
                    ("ready","owner",None,"安吉县","","","completed",json.dumps({}),1,1))
    def browser(token=None):
        return TestClient(app,base_url=BASE,headers={"Origin":BASE},cookies={club.COOKIE:token} if token else {})
    assert browser().get(PATH).status_code==401
    assert browser("other").get(PATH).status_code==404
    owner=browser("owner")
    first=owner.get(PATH).json()["items"][0]["id"]
    assert browser("other").patch(f"{PATH}/{first}",json={"checked":True}).status_code==404
    assert owner.patch(f"{PATH}/{first}",json={"checked":True}).status_code==200
    item = {"group": "essentials", "title": "自定义待办"}
    assert browser("other").post(PATH, json=item).status_code == 404
    assert browser("other").put(f"{PATH}/{first}", json=item).status_code == 404
    assert browser("other").delete(f"{PATH}/{first}").status_code == 404
    assert owner.post(PATH, json=item).status_code == 200
    with club.connection(True) as con:
        con.execute("DELETE FROM trips WHERE id='ready'")
        assert con.execute("SELECT COUNT(*) FROM trip_departure_checks").fetchone()[0]==0
        assert con.execute("SELECT COUNT(*) FROM trip_departure_items").fetchone()[0]==0
    assert owner.get(PATH).status_code==404


def test_checklist_crud_preserves_checks_and_prevents_regenerating_removed_items(tmp_path, monkeypatch):
    monkeypatch.setattr(club, "ENABLED", False)
    monkeypatch.setattr(trip, "_TASKS_DATA_DIR", tmp_path)
    task = {"status": "completed", "result": {"data": PLAN}}
    monkeypatch.setattr(trip, "_tasks", {"ready": task})
    client = TestClient(app)
    generated = client.get(PATH).json()["items"]
    first = generated[0]["id"]
    assert client.patch(f"{PATH}/{first}", json={"checked": True}).status_code == 200

    content = {"title": " 备用充电线 ", "detail": " 放到日用包 ", "group": "on_the_road"}
    changed = client.put(f"{PATH}/{first}", json=content).json()["items"][0]
    assert changed == {"id": first, "title": "备用充电线", "detail": "放到日用包",
                       "group": "on_the_road", "checked": True}
    new_content = {"title": "提早出门", "detail": "", "group": "documents"}
    created = client.post(PATH, json=new_content).json()["items"][-1]
    assert created["title"] == "提早出门" and not created["checked"]
    assert client.patch(f"{PATH}/{created['id']}", json={"checked": True}).status_code == 200
    assert TestClient(app).get(PATH).json()["items"][-1]["checked"] is True

    assert client.post(PATH, json={**new_content, "title": " \t "}).status_code == 422
    assert client.post(PATH, json={**new_content, "group": "invalid"}).status_code == 422
    assert client.delete(f"{PATH}/{first}").status_code == 200
    assert client.patch(f"{PATH}/{first}", json={"checked": True}).status_code == 404
    assert client.put(f"{PATH}/{first}", json=content).status_code == 404
    assert client.delete(f"{PATH}/{created['id']}").status_code == 200
    for item in client.get(PATH).json()["items"]:
        assert client.delete(f"{PATH}/{item['id']}").status_code == 200
    assert TestClient(app).get(PATH).json()["items"] == []
    assert task["result"]["data"] == PLAN
