from datetime import date

import pytest

from backend.app.services.meituan_hotel import PREFS, preference_match, query_text
from backend.app.services.stay_routing import hotel_preference_rank


@pytest.mark.parametrize("tier", ["经济型", "舒适型", "高档型", "豪华型"])
def test_form_tiers_use_exact_meituan_label(tier):
    start = date(2027, 1, 1)
    query = query_text("三亚市", "亚龙湾", start, start.replace(day=3), PREFS[tier])
    assert PREFS[tier] == tier and f"美团原档次标注为「{tier}」" in query
    assert preference_match(tier, tier) and hotel_preference_rank(tier, tier) == 0
    for other in {"经济型", "舒适型", "高档型", "豪华型"} - {tier}:
        assert not preference_match(tier, other)
        assert hotel_preference_rank(tier, other) == 2


def test_legacy_high_end_and_homestay_remain_supported():
    assert PREFS["高端酒店"] == "高端型"
    assert preference_match("高端型", "高档型")
    assert preference_match("高端型", "豪华型")
    assert hotel_preference_rank("高端酒店", "豪华型") == 0
    assert PREFS["民宿"] == "民宿" and preference_match("民宿", "客栈")


def test_meituan_hotel_uses_one_name_only_search_and_keeps_first_city_poi(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.services import meituan_hotel
    card = {"name": "三亚亚龙湾迎宾馆", "meituan_address": "龙海路14号"}
    rows = [
        {"id": "OTHER", "name": card["name"], "cityname": "海口市", "location": "110.3,20"},
        {"id": "EMPTY", "name": card["name"], "cityname": "三亚市", "location": ""},
        {"id": "FIRST", "name": "迎宾馆主入口", "cityname": "三亚市", "address": "吉阳区",
         "typecode": "150900", "location": "109.6,18.2"},
        {"id": "LATER", "name": card["name"], "cityname": "三亚市", "address": "龙海路14号",
         "typecode": "100101", "location": "109.61,18.21"},
    ]
    search = AsyncMock(return_value={"pois": rows})
    monkeypatch.setattr(meituan_hotel, "amap", search)
    result = asyncio.run(meituan_hotel.locate_candidate(None, card, SimpleNamespace(attractions=[]), "三亚市"))
    assert result["poi_id"] == "FIRST" and result["name"] == card["name"]
    search.assert_awaited_once_with(None, "/v3/place/text", keywords=card["name"], city="三亚市",
                                    citylimit="true", offset=8, page=1, extensions="all")


@pytest.mark.parametrize("name,address", [
    ("三亚亚龙湾迎宾馆", "龙海路14号"),
    ("三亚亚龙湾海景国际度假酒店", "亚龙湾国家旅游度假区龙海路1号"),
])
def test_meituan_name_only_search_accepts_both_sanya_replay_cases(monkeypatch,name,address):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.services import meituan_hotel
    # 复用真实对照测试中的首条结果名与地址，坐标为测试值。
    search = AsyncMock(return_value={"pois": [
        {"id":"MATCH","name":name,"address":address,"cityname":"三亚市","location":"109.61,18.21"}
    ]})
    monkeypatch.setattr(meituan_hotel, "amap", search)
    result = asyncio.run(meituan_hotel.locate_candidate(None, {"name":name}, SimpleNamespace(attractions=[]), "三亚市"))
    assert result["map_name"] == name and result["address"] == address and result["poi_id"] == "MATCH"
    assert search.await_count == 1


def test_meituan_requests_and_parses_at_most_three_hotels():
    from backend.app.services.meituan_hotel import parse_cards
    q = query_text("三亚市", "亚龙湾", date(2027,1,1), date(2027,1,3), "豪华型")
    assert "最多返回 3 家" in q and "五家" not in q
    raw = "\n".join(
        f"- [**测试酒店第{i}家**](https://hotel.meituan.com/abc{i}) 美团豪华型 美团真实评分4.5\n地址：酒店路{i}号"
        for i in range(1,6)
    )
    result = parse_cards(raw)
    assert [r["name"] for r in result] == [f"测试酒店第{i}家" for i in range(1,4)]
    assert result[-1]["meituan_address"] == "酒店路3号"
