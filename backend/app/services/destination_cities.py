"""国内规划目的地：高德区划身份、候选搜索和提交校验。"""
import asyncio
import re
from dataclasses import asdict, dataclass
from time import monotonic

_METROS = {"11", "12", "31", "50"}
_MAINLAND = set("11 12 13 14 15 21 22 23 31 32 33 34 35 36 37 41 42 43 44 45 46 50 51 52 53 54 61 62 63 64 65".split())


@dataclass(frozen=True)
class Destination:
    name: str
    adcode: str
    province: str
    parent: str = ""

    def public(self):
        return asdict(self)


def _code(value):
    code = str(value or "")
    return code if re.fullmatch(r"[0-9]{6}", code) and code[:2] in _MAINLAND else ""


def _name(value):
    return str(value or "").strip()


def matches_adcode(selected, candidate):
    """直辖市和地级市允许下辖区，县和县级市只接受选中的县级区划。"""
    city, poi = _code(selected), _code(candidate)
    if not city or not poi:
        return False
    if city[:2] in _METROS and city.endswith("0000"):
        return city[:2] == poi[:2]
    if city.endswith("00") and not city.endswith("0000"):
        return city[:4] == poi[:4]
    return city == poi


def parent_search_code(selected):
    """县或县级市若需要放宽检索，可查所属地级市，但验收仍用县级编号。"""
    code = _code(selected)
    if not code or code.endswith("00") or code[2:4] == "90":
        return None
    return code[:4] + "00"


def city_results(rows, provinces=None, upper=None):
    """保留市、县和自治县作为目的地；不返回普通省、市辖区或景点。"""
    provinces = provinces or {}
    result = {}
    def walk(rows, province="", parent=""):
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            code, name, level = _code(row.get("adcode")), _name(row.get("name")), row.get("level")
            current_province = name if level == "province" and code else province
            if code:
                area = current_province or provinces.get(code[:2], "")
                if level == "province" and code[:2] in _METROS and code.endswith("0000"):
                    result[code] = Destination(name, code, name)
                elif (level in {"city", "district"} and name.endswith("市") and code[:2] not in _METROS
                      or level == "district" and not code.endswith("00") and name.endswith("县")):
                    # 县、自治县沿用县级区划码，不把直辖市的市辖区放进来。
                    upper_city = (parent or (upper or {}).get(code[:4] + "00", "")) if not code.endswith("00") else ""
                    if upper_city == area:
                        upper_city = ""
                    result[code] = Destination(name, code, area, upper_city)
            walk(row.get("districts"), current_province, name if level == "city" else parent)
    walk(rows)
    return list(result.values())


class CityDirectoryUnavailable(Exception):
    """区划服务暂不可用；不能把无法校验误报成城市无效。"""


# 单实例下复用官方区划目录，停止输入后才查询；避免每个表单反复消耗高德额度。
_catalog = None
_catalog_lock = asyncio.Lock()
_resolved = {}
TTL = 6 * 3600


async def _district(client, query, depth):
    from .stay_routing import amap
    data = await amap(client, "/v3/config/district", keywords=query, subdistrict=depth, extensions="base")
    if not data or not isinstance(data.get("districts"), list):
        raise CityDirectoryUnavailable()
    return data["districts"]


async def _directory(client):
    global _catalog
    if _catalog and monotonic() < _catalog[0]:
        return _catalog[1:]
    async with _catalog_lock:
        if _catalog and monotonic() < _catalog[0]:
            return _catalog[1:]
        rows = await _district(client, "中国", 2)
        provinces = {}
        upper = {}
        def collect(items):
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict):
                    continue
                code = _code(item.get("adcode"))
                if code and item.get("level") == "province":
                    provinces[code[:2]] = _name(item.get("name"))
                if code and item.get("level") == "city":
                    upper[code] = _name(item.get("name"))
                collect(item.get("districts"))
        collect(rows)
        listed = city_results(rows, provinces, upper)
        if not listed:
            raise CityDirectoryUnavailable()
        _catalog = monotonic() + TTL, listed, provinces, upper
        return _catalog[1:]


def _short_name(name):
    return _name(name).removesuffix("市").removesuffix("县")


async def search_cities(client, query):
    """优先复用官方目录，需查县时补查区划，不放行省或普通市辖区。"""
    listed, provinces, upper = await _directory(client)
    term = query.strip()
    if not term:
        return []
    # 有行政后缀按原样搜，避免同名市与县相互替换。
    q = term.removesuffix("省")
    cached = [entry[1] for entry in _resolved.values() if entry[0] > monotonic()]
    available = list({city.adcode: city for city in [*listed, *cached]}.values())
    exact = [city for city in available if city.name == term or
             (not term.endswith(("市", "县", "区", "省")) and _short_name(city.name) == term)]
    if exact:
        return exact[:12]
    province = [city for city in listed if city.province.removesuffix("省") == q]
    if province:
        return province[:24]
    found = [city for city in available if q in city.name]
    if found:
        return found[:12]
    candidates = [term]
    if len(term) >= 2 and not term.endswith(("市", "县", "区", "省", "州", "盟", "旗")):
        # 高德有时要求县名带后缀；裸词查不到时只补查一次。
        candidates.append(term + "县")
    for keyword in candidates:
        rows = await _district(client, keyword, 1)
        choices = [city for city in city_results(rows, provinces, upper) if q in city.name]
        if choices:
            for city in choices:
                if len(_resolved) >= 600 and city.adcode not in _resolved:
                    _resolved.pop(next(iter(_resolved)))
                _resolved[city.adcode] = (monotonic() + TTL, city)
            return choices[:12]
    return []

async def validate_city(client, selected, name):
    """按官方区划码校验提交值，防止伪造城市名称或提交整个省份。"""
    code = _code(selected)
    if not code:
        return None
    listed, provinces, upper = await _directory(client)
    cached = _resolved.get(code)
    city = next((x for x in listed if x.adcode == code), None)
    if city is None:
        if cached and cached[0] > monotonic():
            city = cached[1]
        else:
            rows = await _district(client, code, 0)
            city = next((x for x in city_results(rows, provinces, upper) if x.adcode == code), None)
    submitted = _name(name)
    return city if city and submitted in {city.name, _short_name(city.name)} else None
