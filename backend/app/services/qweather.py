"""和风逐日预报，失败可回落到高德。凭据只用于服务端签名。"""
import asyncio
import base64
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from time import monotonic, time

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from ..club import planning_meter
from ..models.schemas import WeatherInfo
from .amap_service import weather_for
from .stay_routing import amap, clean, position, same_city

CHINA_TIME = timezone(timedelta(hours=8))
CACHE_TTL = 3600
_cache = {}
_locks = [asyncio.Lock() for _ in range(16)]
_WIND = dict(zip(("n","nne","ne","ene","e","ese","se","sse","s","ssw","sw","wsw","w","wnw","nw","nnw"),
                 ("北","东北偏北","东北","东北偏东","东","东南偏东","东南","东南偏南","南","西南偏南","西南","西南偏西","西","西北偏西","西北","西北偏北")))


def local_today():
    """按国内行程使用北京时间划分预报窗口。"""
    return datetime.now(CHINA_TIME).date()


def qweather_credentials():
    """仅接受和风专属 HTTPS 域名，不跟随其它域名或重定向。"""
    host = os.getenv("QWEATHER_HOST", "").strip().lower().removeprefix("https://").rstrip("/")
    ids = tuple(os.getenv("QWEATHER_" + key, "").strip()
                for key in ("DEVELOPER_ID", "PROJECT_ID", "KEY_ID"))
    pem = os.getenv("QWEATHER_PRIVATE_KEY", "").strip().replace("\\n", "\n")
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.qweatherapi\.com", host) or not pem:
        return None
    if not all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", v) for v in ids):
        return None
    return host, ids, pem


def signed_token(ids, pem, now=None):
    """用 Ed25519 创建短期 JWT，不把私钥发送给和风。"""
    issuer, project, key_id = ids
    key = load_pem_private_key(pem.encode(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("invalid Ed25519 signing key")
    now = int(time() if now is None else now)
    def packed(value):
        return base64.urlsafe_b64encode(value).rstrip(b"=")
    head = packed(json.dumps({"alg":"EdDSA","kid":key_id}, separators=(",",":")).encode())
    body = packed(json.dumps({"iss":issuer,"sub":project,"iat":now-30,"exp":now+570},
                             separators=(",",":")).encode())
    unsigned = head + b"." + body
    return (unsigned + b"." + packed(key.sign(unsigned))).decode()


def _object(value):
    return value if isinstance(value, dict) else {}


def _number(value, low, high):
    if isinstance(value, (float,int)) and not isinstance(value,bool) and math.isfinite(value) and low <= value <= high:
        return value
    return None


def _forecast_day(row, city, sources, fetched_at):
    """以白天时段的当地日期归并，避免 UTC 前一晚被算到前一天。"""
    daytime, night = _object(row.get("daytime")), _object(row.get("nighttime"))
    stamp = clean(daytime.get("forecastStartTime"))
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z","+00:00"))
        if parsed.tzinfo is not None and parsed.utcoffset() == timedelta(0):
            parsed = parsed.astimezone(CHINA_TIME)
    except ValueError:
        return None
    high = _number(_object(row.get("temperatureMax")).get("value"), -90, 65)
    low = _number(_object(row.get("temperatureMin")).get("value"), -90, 65)
    desc = clean(_object(daytime.get("condition")).get("text"))
    if high is None or low is None or high < low or not desc:
        return None
    wind = _object(daytime.get("wind"))
    compass = clean(_object(wind.get("direction")).get("compass")).lower()
    force = _number(wind.get("scale"), 0, 20)
    rain = _number(_object(daytime.get("precipitation")).get("probability"),0,1)
    return WeatherInfo(date=parsed.date().isoformat(), city=city, day_weather=desc,
                       night_weather=clean(_object(night.get("condition")).get("text")),
                       day_temp=round(high),night_temp=round(low),
                       wind_direction=(_WIND[compass]+"风") if compass in _WIND else "",
                       wind_power=str(force) if force is not None else "",
                       precipitation_probability=round(100*rain) if rain is not None else None,
                       uv_index=_number(row.get("uvIndexMax"),0,20),
                       provider="qweather",attributions=sources, fetched_at=fetched_at)


async def _get_qweather(client, city, ck):
    """用已核对的高德城市中心取预报，每城按小时缓存和风结果。"""
    host, ids, pem = ck
    cache_key=(host, ids, city)
    lock=_locks[hash(cache_key) % len(_locks)]
    async with lock:
        hit=_cache.get(cache_key)
        if hit and hit[0] > monotonic() and hit[1] == local_today():
            return hit[2]
        try:
            token = signed_token(ids,pem)
        except (ValueError,TypeError):
            return []
        district = await amap(client,"/v3/config/district",keywords=city,subdistrict=0,extensions="base")
        rows = district.get("districts") or []
        centers = {tuple((pt.latitude,pt.longitude)) for r in rows if isinstance(r,dict)
                   and r.get("level") in ("city","province","district") and same_city(city,clean(r.get("name")))
                   and (pt:=position(r.get("center")))}
        if len(centers)!=1:
            return []
        lat,lon = next(iter(centers))
        try:
            with planning_meter.attempt("qweather","weather") as tracked:
                response = await client.get(f"https://{host}/weather/v1/daily/{lat:.2f}/{lon:.2f}",
                    params={"days":10,"localTime":"true","lang":"zh"},headers={"Authorization":"Bearer "+token},
                    timeout=6, follow_redirects=False)
                response.raise_for_status()
                data = _object(response.json())
                days = data.get("days")
                if not isinstance(days,list) or not days:
                    tracked.fail("unexpected_response")
                    return []
                attrs = _object(data.get("metadata")).get("attributions")
                sources = list(dict.fromkeys(v for v in attrs if isinstance(v,str))) if isinstance(attrs,list) else []
                fetched = datetime.now(CHINA_TIME).isoformat(timespec="seconds")
                forecast = [_forecast_day(r,city,sources,fetched) for r in days[:10] if isinstance(r,dict)]
                result = [d for d in forecast if d is not None]
                if not result:
                    tracked.fail("invalid_response")
                    return []
                tracked.ok()
        except (httpx.HTTPError, ValueError, TypeError):
            return []
        if len(_cache)>=128:
            _cache.pop(next(iter(_cache)))
        _cache[cache_key]=(monotonic()+CACHE_TTL,local_today(),result)
        return result


async def preferred_weather(client, city, dates):
    """同一天只选一个来源，未覆盖的近日期用高德补齐。"""
    today = local_today()
    wanted = set(dates)
    qwindow = {(today+timedelta(days=i)).isoformat() for i in range(10)}
    awindow = {(today+timedelta(days=i)).isoformat() for i in range(4)}
    credentials = qweather_credentials()
    q = await _get_qweather(client,city,credentials) if credentials and wanted & qwindow else []
    missing = wanted - {w.date for w in q}
    # 未配置和风时保留原高德查询，兼容依赖该响应的城市识别。
    a = await weather_for(city,client) if not credentials or missing & awindow else []
    fetched = datetime.now(CHINA_TIME).isoformat(timespec="seconds")
    fallback={w.date:w.model_copy(update={"provider":"amap","fetched_at":fetched}) for w in a}
    fallback.update({w.date:w for w in q})
    return sorted(fallback.values(),key=lambda w:w.date)


async def refresh_for_days(client, days):
    """旧路书只刷新天气，按城市合并请求并严格匹配行程日期。"""
    groups = {}
    for d in days:
        groups.setdefault(d.map_city or d.city,[]).append(d)
    forecast = {}
    today = local_today().isoformat()
    for city, group in groups.items():
        dates = {d.date for d in group if d.date>=today}
        if dates:
            forecast[city] = {w.date:w for w in await preferred_weather(client,city,dates)}
    return [forecast[d.map_city or d.city][d.date].model_copy(update={"city":d.city})
            for d in days if d.date in forecast.get(d.map_city or d.city,{})]

