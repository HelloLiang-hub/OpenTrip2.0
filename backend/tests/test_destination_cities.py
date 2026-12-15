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


@async_test
async def test_sanya_uses_first_locatable_city_result_for_unmatched_attraction(monkeypatch):
    rows = [
        {"name":"外市同名商场","adcode":"460108","location":"110.3,20"},
        {"name":"缺坐标的同城记录","adcode":"460202","location":[]},
        {"name":"中免集团·三亚国际免税城","address":"海棠北路118号","adcode":"460202","location":"109.75,18.36"},
        {"name":"三亚国际免税城二期","adcode":"460202","location":"109.751,18.361"},
    ]
    search=AsyncMock(return_value={"pois":rows})
    monkeypatch.setattr(routing, "amap", search)
    match, issue = await routing.verified_poi(
        None,"三亚市","海棠湾国际免税城","三亚市海棠湾（具体地址待确认）",city_adcode="460200",
    )
    assert issue is None and match[1] == rows[2] and match[2] == "provider_first"
    assert search.await_count == 1
    # 严格查询不使用景点兜底。
    assert await routing.verified_poi(
        None,"三亚市","海棠湾国际免税城",city_adcode="460200",allow_default=False,
    ) == (None,"not_found")


@async_test
async def test_county_still_prefers_verified_name_after_widening(monkeypatch):
    local = {"name":"无关候选","adcode":"532901","location":"100.1,25.7"}
    selected = {"name":"喜洲古镇","adcode":"532901","location":"100.15,25.85"}
    search=AsyncMock(side_effect=[{"pois":[local]},{"pois":[selected]}])
    monkeypatch.setattr(routing, "amap", search)
    match, issue = await routing.verified_poi(None,"大理市","喜洲古镇",city_adcode="532901")
    assert issue is None and match[1] == selected and match[2] == "exact"


@async_test
async def test_county_fallback_cannot_take_a_different_county(monkeypatch):
    search=AsyncMock(return_value={"pois":[
        {"name":"其他县的候选","adcode":"532922","location":"100.2,25.5"},
        {"name":"区划不明的候选","location":"100.15,25.85"},
    ]})
    monkeypatch.setattr(routing, "amap", search)
    assert await routing.verified_poi(None,"大理市","喜洲古镇",city_adcode="532901") == (None,"not_found")


@async_test
async def test_county_search_retries_canonical_suffix_and_validates_code(monkeypatch):
    root = option("中国","100000","country",[
        option("浙江省","330000","province",[option("湖州市","330500","city")]),
        option("重庆市","500000","province",[
            option("丰都县","500230","district"), option("渝中区","500103","district")]),
    ])
    anji=option("安吉县","330523","district")
    district=AsyncMock(side_effect=[[root],[],[anji],[]])
    monkeypatch.setattr(cities,"_district",district)
    chosen,=await cities.search_cities(None,"安吉")
    assert (chosen.name,chosen.adcode,chosen.province,chosen.parent)==("安吉县","330523","浙江省","湖州市")
    assert [call.args[1] for call in district.await_args_list]==["中国","安吉","安吉县"]
    assert await cities.search_cities(None,"安吉县")==[chosen]
    assert await cities.validate_city(None,"330523","安吉县")==chosen
    assert await cities.validate_city(None,"330523","湖州市") is None
    assert (await cities.search_cities(None,"丰都县"))[0].adcode=="500230"
    assert await cities.search_cities(None,"渝中区")==[]


@async_test
async def test_county_city_collision_does_not_accept_wrong_explicit_suffix(monkeypatch):
    root = option("中国","100000","country",[
        option("浙江省","330000","province",[option("同名市","330500","city")]),
    ])
    county=option("同名县","330523","district")
    district=AsyncMock(side_effect=[[root],[county]])
    monkeypatch.setattr(cities,"_district",district)
    choice,=await cities.search_cities(None,"同名县")
    assert choice.adcode=="330523"
    assert await cities.validate_city(None,"330523","同名市") is None


@async_test
async def test_anji_poi_expansion_cannot_take_other_huzhou_county(monkeypatch):
    good={"name":"云上草原","adcode":"330523","cityname":"湖州市","location":"119.65,30.5"}
    wrong={"name":"云上草原","adcode":"330522","cityname":"湖州市","location":"119.95,31.0"}
    search=AsyncMock(side_effect=[{"pois":[]},{"pois":[wrong,good]}])
    monkeypatch.setattr(routing,"amap",search)
    match,issue=await routing.verified_poi(None,"安吉县","云上草原",city_adcode="330523")
    assert issue is None and match[1]==good
    assert [c.kwargs["city"] for c in search.await_args_list]==["330523","330500"]
