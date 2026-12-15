"""新规划的目的地和天数上限，不影响历史请求反序列化。"""
from datetime import date, timedelta
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.app.api.routes import trip


@pytest.mark.parametrize(
    ("stays", "expected", "detail"),
    [([2, 2, 3], 200, None), ([7], 200, None), ([1, 1, 1, 1], 400, "3 个目的地"),
     ([3, 3, 2], 400, "7 天"), ([8], 400, "7 天")],
)
def test_new_plan_limits(stays, expected, detail, monkeypatch, tmp_path):
    """超过上限时不查区划、不创建规划任务。"""
    calls = []

    async def validate_city(client, code, name):
        calls.append(code)
        return SimpleNamespace(name=name)

    async def run_planning(task_id, request):
        return None

    monkeypatch.setattr(trip, "validate_city", validate_city)
    monkeypatch.setattr(trip, "_run_trip_planning", run_planning)
    monkeypatch.setattr(trip, "_TASKS_DATA_DIR", tmp_path)
    monkeypatch.setattr(trip, "_tasks", {})
    monkeypatch.setattr(trip.club, "ENABLED", False)
    app = FastAPI()
    app.include_router(trip.router)
    cities = [("杭州市","330100"), ("安吉县","330523"), ("湖州市","330500"), ("绍兴市","330600")]
    start = date(2027,4,10)
    payload = {
        "cities": [{"city":name,"city_adcode":code,"days":days} for (name,code),days in zip(cities,stays)],
        "start_date":start.isoformat(), "end_date":(start+timedelta(days=sum(stays)-1)).isoformat(),
        "travel_days":sum(stays), "transportation":"公共交通", "accommodation":"经济型",
    }
    with TestClient(app) as client:
        result = client.post("/trip/plan", json=payload)
    assert result.status_code == expected
    if detail:
        assert detail in result.json()["detail"]
        assert calls == [] and trip._tasks == {}
    else:
        assert len(calls) == len(stays) and result.json()["task_id"]
    # 历史快照仍可按旧格式解析，供已有路书的局部编辑使用。
    assert trip.TripRequest.model_validate(payload).travel_days == sum(stays)
