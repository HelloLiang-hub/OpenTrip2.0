from unittest.mock import AsyncMock

import asyncio
from functools import wraps

import pytest

from backend.app.services import destination_cities as cities, stay_routing as routing


def async_test(test):
    @wraps(test)
    def run(*args, **kwargs):
        return asyncio.run(test(*args, **kwargs))
    return run


def option(name, code, level, children=None):
    return {"name":name,"adcode":code,"level":level,"districts":children or []}


@pytest.fixture(autouse=True)
def fresh_directory(monkeypatch):
    monkeypatch.setattr(cities, "_catalog", None)
    monkeypatch.setattr(cities, "_resolved", {})


@async_test
async def test_province_expands_but_never_submits_and_municipality_is_allowed(monkeypatch):
    sample = option("中国","100000","country",[
        option("浙江省","330000","province",[option("杭州市","330100","city"),option("宁波市","330200","city")]),
        option("北京市","110000","province",[option("东城区","110101","district")]),
        option("云南省","530000","province",[option("大理白族自治州","532900","city"),option("昆明市","530100","city")])])
    async def provider(client, query, depth):
        if query == "中国":
            return [sample]
        if query == "大理":
            return [option("大理白族自治州","532900","city",[option("大理市","532901","district")])]
        if query == "330000":
            return [sample["districts"][0]]
        return []
    monkeypatch.setattr(cities, "_district", provider)
    assert [c.name for c in await cities.search_cities(None,"浙江")] == ["杭州市","宁波市"]
    assert (await cities.search_cities(None,"北京"))[0].adcode == "110000"
    dali, = await cities.search_cities(None,"大理")
    assert (dali.adcode, dali.province, dali.parent) == ("532901","云南省","大理白族自治州")
    assert (await cities.validate_city(None,"532901","大理市")) == dali
    assert (await cities.validate_city(None,"330100","西湖")) is None
    assert (await cities.validate_city(None,"330000","浙江省")) is None


@pytest.mark.parametrize("selected,candidate,expected", [
    ("532901","532901",True), ("532901","532922",False), ("330100","330106",True),
    ("330100","330206",False), ("110000","110101",True), ("330000","330106",False),
])
def test_city_boundary(selected,candidate,expected):
    assert cities.matches_adcode(selected,candidate) == expected


@async_test
async def test_dali_county_retries_parent_but_never_accepts_other_county(monkeypatch):
    search = AsyncMock(side_effect=[{"pois":[]},{"pois":[
        {"name":"大理古城","cityname":"大理白族自治州","adcode":"532922","location":"100.2,25.5"},
        {"name":"大理古城","cityname":"大理白族自治州","adcode":"532901","location":"100.16,25.69"},
    ]}])
    monkeypatch.setattr(routing, "amap", search)
    match, issue = await routing.verified_poi(None,"大理市","大理古城",city_adcode="532901")
    assert issue is None and match[1]["adcode"] == "532901"
    assert [c.kwargs["city"] for c in search.await_args_list] == ["532901","532900"]


@async_test
async def test_west_lake_uses_hangzhou_code_and_expected_name(monkeypatch):
    search = AsyncMock(return_value={"pois":[
        {"name":"西湖街道", "adcode":"330106","location":"120.1,30.2"},
        {"name":"西湖风景名胜区","adcode":"330106","location":"120.15,30.25"},
    ]})
    monkeypatch.setattr(routing, "amap", search)
    match, issue = await routing.verified_poi(None,"杭州市","西湖（杨公堤一带）",city_adcode="330100")
    assert issue is None and match[1]["name"] == "西湖风景名胜区"
    assert search.await_args.kwargs["city"] == "330100"
    assert search.await_args.kwargs["keywords"] == "西湖"


@async_test
async def test_quota_is_not_an_empty_search_and_does_not_widen(monkeypatch):
    async def exhausted(*args, issues, **kwargs):
        issues.append("quota_exhausted")
        return {}
    search=AsyncMock(side_effect=exhausted)
    monkeypatch.setattr(routing, "amap", search)
    assert await routing.verified_poi(None,"大理市","喜洲古镇",city_adcode="532901") == (None,"quota_exhausted")
    assert search.await_count == 1


@async_test
@pytest.mark.parametrize("code,expected,attempts", [("10021","rate_limited",3),("10044","quota_exhausted",1)])
async def test_provider_retry_vs_daily_limit(monkeypatch, code, expected, attempts):
    from types import SimpleNamespace
    import httpx
    monkeypatch.setattr(routing, "amap_key", lambda: "fake-not-real")
    monkeypatch.setattr(routing, "amap_slots", SimpleNamespace(wait=AsyncMock(return_value=0)))
    # 不让测试为了退避实际睡数秒。
    monkeypatch.setattr(routing.asyncio, "sleep", AsyncMock())
    send = AsyncMock(return_value=httpx.Response(200, json={"status":"0","infocode":code}, request=httpx.Request("GET","https://restapi.amap.com/v3/place/text")))
    issues = []
    assert await routing._request_amap(SimpleNamespace(get=send), "/v3/place/text", issues=issues, keywords="西湖") == {}
    assert issues == [expected] and send.await_count == attempts
