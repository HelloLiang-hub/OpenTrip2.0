"""仅供隔离联调：实际 API 和数据库，供应商用确定性模拟响应。"""
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from cryptography.fernet import Fernet
import httpx

if os.environ.get("OPENTRIP_TEST_ISOLATED")!="1":
    raise SystemExit("只允许在隔离 QA 环境启动")
origin="http://127.0.0.1:18765"
work=Path(tempfile.mkdtemp(prefix="opentrip2-cloudqa-"))
key=work/"settings.key"
key.write_bytes(Fernet.generate_key())
key.chmod(0o600)
os.environ.update(OPENTRIP_AUTH_ENABLED="true",OPENTRIP_ORIGIN=origin,OPENTRIP_ALLOW_LOCAL_HTTP="1",
                  OPENTRIP_CLUB_DATA=str(work/"data"),OPENTRIP_SETTINGS_KEY_FILE=str(key),TAVILY_API_KEY="fixture-not-real")
from app.club import store
store.initialize()
with store.connection(True) as con:
    for ident,name,role in [("qa_admin","openqa","admin"),("qa_guest","openqaguest","user")]:
        con.execute("INSERT INTO users(id,username,password_hash,role,created) VALUES(?,?,?,?,?)",
            (ident,name,store.password_hash("QA-local-only-24680"),role,store.now()))

from app.agents import trip_planner_agent as planner
from app.services import stay_routing
from test_agent_v2 import Model, fake_provider
from app.api.main import app
import uvicorn
from app.api.routes import map as map_routes, trip
from app.services.destination_cities import Destination

city = Destination("秦皇岛市", "130300", "河北省")
map_routes.search_cities = AsyncMock(return_value=[city])
trip.validate_city = AsyncMock(return_value=city)

def fixture_model():
    model = Model()
    model.city = city.name
    return model

planner.get_llm = fixture_model
planner.search_tavily_guides=AsyncMock(return_value="测试模式：海滨景点公开资料。")
stay_routing.get_settings=lambda:SimpleNamespace(vite_amap_web_key="fixture-not-real")
stay_routing.AMAP_INTERVAL=0
http_client=httpx.AsyncClient
class Offline(http_client):
    def __init__(self,*args,**kwargs):
        kwargs.setdefault("transport",httpx.MockTransport(fake_provider))
        super().__init__(*args,**kwargs)
planner.httpx.AsyncClient=Offline
uvicorn.run(app,host="127.0.0.1",port=18765,log_level="warning")
