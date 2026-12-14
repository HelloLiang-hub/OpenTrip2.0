"""本地按需住宿补查：美团选档次，高德按店名查地点并试算交通。"""
import asyncio
import json
import os
import re
import shutil
from collections import OrderedDict, deque
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic
from unicodedata import normalize
from urllib.parse import urlsplit, urlunsplit

import httpx
from ..models.schemas import Hotel, Location
from ..club import planning_meter
from .amap_service import route_for
from .stay_routing import HOTEL_TYPES, amap, clean, key_text, km, mode_for, position, same_city

CLI = Path("/opt/opentrip-meituan/node_modules/@meituan-travel/travel-cli/mttravel-bundle.cjs")
TOKEN = Path("/run/opentrip-meituan-token.json")
LOCK = asyncio.Lock()
CACHE = OrderedDict()
ATTEMPTS = deque()
CARD = re.compile(r"^\s*(?:[-*]\s*)?\[\*\*(?P<name>(?:\\.|[^\]\\])+)\*\*\]\((?P<url>[^()\s]+)\)\s+(?P<tail>[^\n]+)$")
ADDRESS = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?(?:街道门牌地址|完整街道地址|完整地址|酒店地址|详细地址|地址)(?:\*\*)?\s*[：:]\s*(?:\*\*)?([^\n]+?)\s*$")
GRADES = re.compile(r"美团(高档型|豪华型|高端型|舒适型|经济型|民宿|客栈)")
RATING = re.compile(r"美团真实评分\s*([1-5](?:\.\d{1,2})?)(?![\d.])")
PRICE = re.compile(r"[￥¥]\s*(?:\d{1,5}[Xx]{1,4}|[Xx]{1,5}|[<＜]\s*\d{1,5})\s*起\s*/\s*晚")
PREFS = {"经济型酒店":"经济型","舒适型酒店":"舒适型","高端酒店":"高端型","民宿":"民宿"}


class HotelReferenceError(Exception):
    """可安全展示的查询错误；原因只用于计量，不记录供应商原文。"""
    def __init__(self,message,reason="unexpected_response"):
        super().__init__(message)
        self.reason=reason


def enabled(origin):
    """本地专用的个人凭据默认不在其他部署启用。"""
    return (os.getenv("OPENTRIP_MEITUAN_LOCAL") == "1" and
            re.fullmatch(r"http://(?:localhost|127\.0\.0\.1):[0-9]{1,5}",origin) is not None and
            CLI.is_file() and TOKEN.is_file())


def source_link(raw):
    try:
        url=urlsplit(raw)
    except ValueError:
        return ""
    if url.scheme not in {"http","https"} or url.netloc not in {"dpurl.cn","www.meituan.com","hotel.meituan.com","www.dianping.com","m.dianping.com"}:
        return ""
    if not re.fullmatch(r"/[A-Za-z0-9._/-]{2,190}",url.path) or ".." in url.path:
        return ""
    return urlunsplit(("https",url.netloc,url.path,"",""))


def parse_cards(raw):
    """解析美团卡片及其地址，不读取正文报价。"""
    rows,seen=[],set()
    current=None
    def address_text(value):
        value=clean(value.strip().strip("*").strip())
        if (5<=len(value)<=120 and re.fullmatch(r"[\w \u3400-\u9fff·（）()、，,.\-—#]+",value)
                and not re.search("未提供|暂无|未知|不详|不确定|待核实|以详情为准",value)):
            return value
        return ""
    for line in raw.splitlines():
        card=CARD.fullmatch(line)
        if not card:
            if current is not None and (m:=ADDRESS.fullmatch(line)):
                value=address_text(m[1])
                if value:
                    last=current["meituan_address"]
                    current["meituan_address"]=value if last in ("",value) else ""
                    if last and last!=value:
                        current=None
            continue
        current=None
        if len(rows)>=6:
            break
        name=card["name"].replace(r"\(","(").replace(r"\)",")").strip()
        link=source_link(card["url"])
        tail=card["tail"]
        g,r,p=GRADES.search(tail),RATING.search(tail),PRICE.search(tail)
        if not link or not re.fullmatch(r"[\w \u3400-\u9fff·（）().,&\-]{4,90}",name) or (not g and not r) or key_text(name) in seen:
            continue
        seen.add(key_text(name))
        inline=re.search(r"(?:[｜|]\s*|\*\*)地址(?:\*\*)?\s*[:：]\s*([^｜|]+)$",tail)
        current={"name":name,"url":link,"tier":g[1] if g else "",
                 "rating":r[1] if r and float(r[1])<=5 else "", "masked_price":p[0] if p else "",
                 "meituan_address":address_text(inline[1]) if inline else ""}
        rows.append(current)
    return rows


def preference_match(wanted,tier):
    if wanted=="高端型":
        return tier in {"高端型","高档型","豪华型"}
    if wanted=="民宿":
        return tier in {"民宿","客栈"}
    return wanted!="不限" and wanted==tier


def phrase(value, size):
    return re.sub(r"[^\w \u3400-\u9fff·（）().,&\-]","",clean(value))[:size]


def stay_area(days):
    """用同城首尾景点计算地理中心，取最近的已定位景点作片区描述。"""
    usable=[[s for s in d.attractions if s.location_verified and not s.dining] for d in days]
    ends=[s for d,ss in zip(days,usable) if ss for s in ([ss[-1]] if d.is_transfer_day else [ss[0],ss[-1]])]
    if not ends:
        raise HotelReferenceError("当天景点还未定位，暂时不能确定住宿片区。")
    center=Location(longitude=median(s.location.longitude for s in ends),
                    latitude=median(s.location.latitude for s in ends))
    names=[]
    for s in sorted(ends,key=lambda s:km(center,s.location)):
        name=phrase(s.name,45)
        if name and name not in names:
            names.append(name)
        if len(names)==2:
            break
    return center,"、".join(names)


def query_text(city,area,start,end,pref):
    return (f"只查住宿，不下单。{city}，优先在{area}附近这一个活动片区找五家不同的酒店；没有五家就按实际返回，不凑数。"
            f"{start.isoformat()}入住，{end.isoformat()}离店；2位成人、1间作为查询参考，住宿偏好{pref}。"
            "只返回同城的完整酒店分店名，以及原有美团酒店卡片（详情链接、美团档次、美团真实评分、原样脱敏起价）。"
            "每家保留原始 Markdown 酒店卡片（链接及档次评分），卡片紧接下一行必须写‘地址：<该店在美团的完整地址>’。有门牌号就给门牌号，没有门牌号可给准确方位；无地址就写‘地址：未提供’。不要把地址集中到末尾，不要猜测。"
            "不要预订，不要编造或还原精确报价。")


async def query_cli(city, query):
    """临时 HOME 仅包含美团凭据，不继承地图、模型等配置。"""
    with TemporaryDirectory(prefix="ot-meituan-") as root:
        folder=Path(root)/".config"/"meituan-travel"
        folder.mkdir(parents=True,mode=0o700)
        config=folder/"config.json"
        shutil.copyfile(TOKEN,config)
        config.chmod(0o600)
        p=await asyncio.create_subprocess_exec(
            "node",str(CLI),city,query,cwd=root,
            env={"HOME":root,"TMPDIR":root,"PATH":"/usr/local/bin:/usr/bin:/bin","LANG":"C.UTF-8"},
            stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async def collect():
                out=bytearray()
                while chunk:=await p.stdout.read(8192):
                    out.extend(chunk)
                    if len(out)>160_000:
                        raise HotelReferenceError("美团返回内容超出试用范围。","response_too_large")
                if await p.wait()!=0:
                    raise HotelReferenceError("美团暂未返回结果，请检查本地授权。","meituan_cli_failed")
                return out.decode("utf-8",errors="replace")
            return await asyncio.wait_for(collect(),timeout=125)
        except asyncio.TimeoutError as exc:
            raise HotelReferenceError("美团响应较慢，现有行程没有变动。","timeout") from exc
        finally:
            if p.returncode is None:
                try:
                    p.kill()
                except ProcessLookupError:
                    pass
                await p.wait()


async def metered_hotel_cards(city,query,args,day):
    """按一次实际 CLI 查询计量；缓存、锁和限流在调用前处理。"""
    start=monotonic()
    outcome="failed"
    try:
        with planning_meter.attempt("meituan","hotel_search") as meter:
            try:
                raw=await query_cli(city,query)
                if not raw.strip():
                    raise HotelReferenceError("美团未返回可读结果。","invalid_response")
                cards=parse_cards(raw)
                meter.ok()
            except HotelReferenceError as exc:
                meter.fail(exc.reason)
                raise
            except OSError:
                meter.fail("meituan_cli_unavailable")
                raise
        outcome="ok" if cards else "unavailable"
        return cards
    finally:
        planning_meter.agent_event("service","hotel_search",outcome,day=day,
                                    elapsed_ms=round((monotonic()-start)*1000),tool_args=args)


def same_branch(card,map_name,city):
    """核对分店，允许同城前缀、标点及同一分店的店名词序差异。"""
    city_key=key_text(city)
    def parts(value):
        value=normalize("NFKC",value)
        root,_,branch=value.partition("(")
        def strip_city(text):
            text=key_text(text)
            return text.removeprefix(city_key).removeprefix("市") if city_key and text.startswith(city_key) else text
        return strip_city(root),strip_city(branch)
    source,source_branch=parts(card["name"])
    target,target_branch=parts(map_name)
    if not source or not target or source_branch!=target_branch:
        return False
    # 只有分店后缀一致时才容许主体词序有差异，例如“海景花园／花园海景”。
    return source==target or (len(source_branch)>=5 and len(source)>=7 and
                              source[:3]==target[:3] and sorted(source)==sorted(target))


async def locate_candidate(client,card,day,city):
    """有美团地址时优先用「店名 地址」查询，无结果再用店名。"""
    async def search(keyword):
        data=await amap(client,"/v3/place/text",keywords=keyword,types=HOTEL_TYPES,
                        city=city,citylimit="true",offset=8,page=1,extensions="all")
        rows=data.get("pois") or []
        if not rows:
            return None,False
        row=rows[0]
        # 只检查高德首条；查到别家时丢弃美团候选，不用其他地点补位。
        if not isinstance(row,dict) or not same_city(city,clean(row.get("cityname")) or clean(row.get("pname"))):
            return None,True
        ident,loc=clean(row.get("id")),position(row.get("location"))
        map_name,address=clean(row.get("name")),clean(row.get("address"))
        if ident and loc and map_name and same_branch(card,map_name,city):
            return (ident,loc,map_name,address),True
        return None,True

    source_address=card.get("meituan_address")
    match,has_results=await search(f'{card["name"]} {source_address}') if source_address else (None,False)
    if not has_results:
        match,_=await search(card["name"])
    if match is None:
        return None
    ident,loc,map_name,address=match
    base={**card,"map_name":map_name,"address":address,"poi_id":ident,
          "location":loc.model_dump(),"minutes":None}
    points=[a.location for a in day.attractions if a.location_verified and not a.dining]
    if not points:
        return base
    def xy(x): return f"{x.longitude},{x.latitude}"
    pairs=[(points[-1],loc)] if day.is_transfer_day or day.start_anchor else [(loc,points[0]),(points[-1],loc)]
    mins=0
    for a,b in pairs:
        if km(a,b)<0.02:
            continue
        leg=await route_for(client,xy(a),xy(b),city,mode_for(day.transportation),prefer_less_walking=day.prefer_less_walking)
        if leg.status!="verified" or leg.duration_s is None:
            return base
        mins+=leg.duration_s
    return {**base,"minutes":(mins+59)//60}


async def hotel_reference(days, index, preference):
    """按需返回参考卡片；限流、缓存，不修改酒店选择和路线。"""
    day=days[index]
    city=phrase(day.map_city or day.city,40)
    if not city:
        raise HotelReferenceError("行程没有可查的城市。")
    group=lambda d:(d.city,d.map_city)
    left=right=index
    while left>0 and group(days[left-1])==group(day): left-=1
    while right+1<len(days) and group(days[right+1])==group(day): right+=1
    start,end=date.fromisoformat(days[left].date),date.fromisoformat(days[right].date)
    if end<=start: end=start+timedelta(days=1)
    if start<date.today():
        raise HotelReferenceError("这个住宿日期已过去，暂不能查询。")
    center,area=stay_area(days[left:right+1])
    pref=PREFS.get(preference,"不限")
    query=query_text(city,area,start,end,pref)
    args=json.dumps({"city":city,"area":area,"check_in":start.isoformat(),"check_out":end.isoformat(),
                     "tier":pref},ensure_ascii=False)
    day_number=day.day_index+1
    key=(query,center.longitude,center.latitude,day.transportation,day.prefer_less_walking,
         tuple((a.poi_id,a.location.longitude,a.location.latitude) for a in day.attractions if a.location_verified))
    if (entry:=CACHE.get(key)) and monotonic()-entry[0]<600:
        planning_meter.agent_event("cache","hotel_search","hit",day=day_number,tool_args=args)
        return {**entry[1],"cached":True}
    if LOCK.locked():
        planning_meter.agent_event("limit","hotel_search","budget",day=day_number,tool_args=args)
        raise HotelReferenceError("正在查询另一份住宿，请稍后再试。")
    async with LOCK:
        now=monotonic()
        while ATTEMPTS and now-ATTEMPTS[0]>=86400:
            ATTEMPTS.popleft()
        if len(ATTEMPTS)>=20 or (ATTEMPTS and now-ATTEMPTS[-1]<30):
            planning_meter.agent_event("limit","hotel_search","budget",day=day_number,tool_args=args)
            raise HotelReferenceError("住宿参考查询较频繁，请稍后再试。")
        ATTEMPTS.append(now)
        cards=await metered_hotel_cards(city,query,args,day_number)
        cards.sort(key=lambda r:not preference_match(pref,r["tier"]))
        async def assess(client,card):
            try:
                return await asyncio.wait_for(locate_candidate(client,card,day,city),timeout=18)
            except (ValueError,httpx.HTTPError,asyncio.TimeoutError):
                return None
        async with httpx.AsyncClient(timeout=5) as client:
            # 一次向美团要五家，先核对全部，再从可信候选中挑三家。
            checked=[v for v in await asyncio.gather(*(assess(client,c) for c in cards[:5])) if v]
        checked.sort(key=lambda r:(r["minutes"] is None,not preference_match(pref,r["tier"]),
                                   r["minutes"] or 0,-float(r["rating"] or 0)))
        unique={}
        for r in checked:
            r["matches_preference"]=preference_match(pref,r["tier"])
            unique.setdefault(r["poi_id"],r)
        checked=list(unique.values())[:3]
        reply={"items":checked,"city":city,"area":area,"check_in":start.isoformat(),"check_out":end.isoformat(),
               "preference":pref,"cached":False}
        CACHE[key]=(monotonic(),reply)
        while len(CACHE)>32:
            CACHE.popitem(last=False)
        return reply


async def apply_planning_hotels(days, preference):
    """用已核对的美团候选设置酒店；第一名作默认，其余保留为备选。"""
    if not days or any(d.hotel and d.hotel.source in {"booked","manual"} for d in days):
        return False
    # 优先以有定位的完整游览日试算酒店首尾，不用直线半径淘汰。
    def score(day):
        valid=sum(a.location_verified is True and not a.dining for a in day.attractions)
        return (valid>0,not day.is_transfer_day and not day.start_anchor,valid)
    index=max(range(len(days)),key=lambda i:score(days[i]))
    report=await hotel_reference(days,index,preference)
    hotels=[]
    for row in report["items"]:
        hotels.append(Hotel(name=row["map_name"],poi_id=row["poi_id"],address=row["address"],
                            location=Location.model_validate(row["location"]),source="meituan",
                            source_url=row["url"],rating=row["rating"],price_range=row["masked_price"],
                            type=row["tier"]))
    if not hotels:
        return False
    minutes=report["items"][0]["minutes"]
    note=f"按第 {days[index].day_index+1} 天试算，住宿相关路段约 {minutes} 分钟" if minutes is not None else "分店已定位，通勤以实际路线为准"
    for day in days:
        day.hotel=hotels[0].model_copy(deep=True)
        day.hotel_alternatives=[h.model_copy(deep=True) for h in hotels[1:]]
        day.hotel_status="confirmed_location"
        day.hotel_reason=note
    return True
