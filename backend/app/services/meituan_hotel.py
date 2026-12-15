"""本地按需住宿补查：美团选档次，高德按店名查地点并试算交通。"""
import asyncio
import json
import os
import re
import shutil
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic
from urllib.parse import urlsplit, urlunsplit

import httpx
from ..models.schemas import Hotel, Location
from ..club import planning_meter
from .amap_service import route_for
from .stay_routing import amap, clean, hotel_poi_in_destination, key_text, km, mode_for, position

CLI = Path("/opt/opentrip-meituan/node_modules/@meituan-travel/travel-cli/mttravel-bundle.cjs")
TOKEN = Path("/run/opentrip-meituan-token.json")
LOCK = asyncio.Lock()
CACHE = OrderedDict()
ATTEMPTS = deque()
HOTEL_QUERY_INTERVAL = 30
HOTEL_PLAN_WAIT_SECONDS = 15
_WAITING = set()
HOTEL_DAILY_LIMIT = 20
CARD = re.compile(r"^\s*(?:[-*]\s*)?\[\*\*(?P<name>(?:\\.|[^\]\\])+)\*\*\]\((?P<url>[^()\s]+)\)\s+(?P<tail>[^\n]+)$")
ADDRESS = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?(?:街道门牌地址|完整街道地址|完整地址|酒店地址|详细地址|地址)(?:\*\*)?\s*[：:]\s*(?:\*\*)?([^\n]+?)\s*$")
GRADES = re.compile(r"美团(高档型|豪华型|高端型|舒适型|经济型|民宿|客栈)")
RATING = re.compile(r"美团真实评分\s*([1-5](?:\.\d{1,2})?)(?![\d.])")
PRICE = re.compile(r"[￥¥]\s*(?:\d{1,5}[Xx]{1,4}|[Xx]{1,5}|[<＜]\s*\d{1,5})\s*起\s*/\s*晚")
HOTEL_CANDIDATE_LIMIT = 3
MEITUAN_HOTEL_TIERS = ("经济型", "舒适型", "高档型", "豪华型")
# 旧行程仍保留原有档次语义，不把旧「高端」硬改成某一档。
PREFS = {tier: tier for tier in (*MEITUAN_HOTEL_TIERS, "民宿")}
PREFS.update({"经济型酒店": "经济型", "舒适型酒店": "舒适型", "高端酒店": "高端型", "高端型": "高端型"})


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
        if len(rows)>=HOTEL_CANDIDATE_LIMIT:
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
    """按美团原档次传参，不用高端、星级等近义词代替。"""
    tier_hint = (
        f"住宿偏好：优先推荐美团原档次标注为「{pref}」的酒店；请按原卡片档次标注，不要改写或合并档次。"
        if pref in MEITUAN_HOTEL_TIERS else
        "住宿偏好：民宿或客栈；保留原卡片类型。" if pref == "民宿" else
        f"住宿偏好{pref}。"
    )
    return (f"只查住宿，不下单。{city}，优先在{area}附近这一个活动片区查不同酒店，最多返回 {HOTEL_CANDIDATE_LIMIT} 家；不足就按实际返回，不凑数。"
            f"{start.isoformat()}入住，{end.isoformat()}离店；2位成人、1间作为查询参考。{tier_hint}"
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


async def locate_candidate(client,card,day,city):
    """按美团酒店全名搜索一次，取同城首条可用于路线的高德结果。"""
    city_adcode = getattr(day, "city_adcode", None)
    data=await amap(client,"/v3/place/text",keywords=card["name"],city=city_adcode or city,citylimit="true",
                    offset=8,page=1,extensions="all")
    for row in data.get("pois") or []:
        if not isinstance(row,dict) or not hotel_poi_in_destination(city,row,city_adcode):
            continue
        ident,loc=clean(row.get("id")),position(row.get("location"))
        map_name,address=clean(row.get("name")),clean(row.get("address"))
        # 不核对类别、分店名或门牌；只跳过无法设置地图起终点的记录。
        if ident and loc and map_name:
            break
    else:
        return None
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


@dataclass
class HotelWaitBudget:
    """同一份行程累计等待限额，不扣除实际查询和核验时间。"""
    remaining: float = HOTEL_PLAN_WAIT_SECONDS


def hotel_cooldown(now):
    return max(0.0, HOTEL_QUERY_INTERVAL-(now-ATTEMPTS[-1])) if ATTEMPTS else 0.0


async def hotel_reference(days, index, preference, *, wait_for_slot=False, wait_budget=None):
    """按需返回参考卡片；限流、缓存，不修改酒店选择和路线。"""
    day=days[index]
    city=phrase(day.map_city or day.city,40)
    if not city:
        raise HotelReferenceError("行程没有可查的城市。")
    group=lambda d:(d.city,d.map_city,d.city_adcode)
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
    key=(query,day.city_adcode,center.longitude,center.latitude,day.transportation,day.prefer_less_walking,
         tuple((a.poi_id,a.location.longitude,a.location.latitude) for a in day.attractions if a.location_verified))
    if (entry:=CACHE.get(key)) and monotonic()-entry[0]<600:
        planning_meter.agent_event("cache","hotel_search","hit",day=day_number,tool_args=args)
        return {**entry[1],"cached":True}
    wait_for_slot = wait_for_slot or wait_budget is not None
    if (LOCK.locked() or _WAITING) and not wait_for_slot:
        planning_meter.agent_event("limit","hotel_search","budget",day=day_number,tool_args=args)
        raise HotelReferenceError("正在查询另一份住宿，请稍后再试。")
    queued_at=monotonic()
    budget_at_entry=wait_budget.remaining if wait_budget is not None else None
    deadline=queued_at+budget_at_entry if budget_at_entry is not None else None
    # 前面每个候选请求都可能消耗一个完整的 30 秒时隙。
    if deadline is not None and hotel_cooldown(queued_at)+len(_WAITING)*HOTEL_QUERY_INTERVAL>budget_at_entry:
        planning_meter.agent_event("limit","hotel_search","queue_skipped",day=day_number,tool_args=args)
        raise HotelReferenceError("排队预计超过等待上限。","queue_timeout")
    ticket=object()
    if wait_for_slot:
        _WAITING.add(ticket)
    acquired=False
    wait_accounted=False

    def account_wait():
        nonlocal wait_accounted
        if not wait_accounted and wait_budget is not None:
            wait_budget.remaining=max(0.0,budget_at_entry-(monotonic()-queued_at))
        wait_accounted=True

    try:
        if deadline is not None:
            if budget_at_entry<=0 and LOCK.locked():
                raise TimeoutError
            async with asyncio.timeout(budget_at_entry):
                await LOCK.acquire()
        else:
            await LOCK.acquire()
        acquired=True
        now=monotonic()
        if (entry:=CACHE.get(key)) and now-entry[0]<600:
            planning_meter.agent_event("cache","hotel_search","hit",day=day_number,tool_args=args)
            return {**entry[1],"cached":True}
        while ATTEMPTS and now-ATTEMPTS[0]>=86400:
            ATTEMPTS.popleft()
        cooldown=hotel_cooldown(now)
        if len(ATTEMPTS)>=HOTEL_DAILY_LIMIT or (cooldown and not wait_for_slot):
            planning_meter.agent_event("limit","hotel_search","budget",day=day_number,tool_args=args)
            raise HotelReferenceError("住宿参考查询较频繁，请稍后再试。")
        if cooldown:
            if deadline is not None and now+cooldown>deadline:
                raise TimeoutError
            if deadline is None:
                await asyncio.sleep(cooldown)
            else:
                async with asyncio.timeout(max(0.0,deadline-now)):
                    await asyncio.sleep(cooldown)
        now=monotonic()
        if wait_for_slot and now-queued_at>=0.01:
            planning_meter.agent_event("limit","hotel_search","queued",day=day_number,
                                       elapsed_ms=round((now-queued_at)*1000),tool_args=args)
        account_wait()
        ATTEMPTS.append(now)
        _WAITING.discard(ticket)
        cards=await metered_hotel_cards(city,query,args,day_number)
        cards.sort(key=lambda r:not preference_match(pref,r["tier"]))
        async def assess(client,card):
            try:
                return await asyncio.wait_for(locate_candidate(client,card,day,city),timeout=18)
            except (ValueError,httpx.HTTPError,asyncio.TimeoutError):
                return None
        async with httpx.AsyncClient(timeout=5) as client:
            # 即使美团多返回，也只核验请求上限内的候选。
            checked=[v for v in await asyncio.gather(*(assess(client,c) for c in cards[:HOTEL_CANDIDATE_LIMIT])) if v]
        checked.sort(key=lambda r:(r["minutes"] is None,not preference_match(pref,r["tier"]),
                                   r["minutes"] or 0,-float(r["rating"] or 0)))
        unique={}
        for r in checked:
            r["matches_preference"]=preference_match(pref,r["tier"])
            unique.setdefault(r["poi_id"],r)
        checked=list(unique.values())[:HOTEL_CANDIDATE_LIMIT]
        reply={"items":checked,"city":city,"area":area,"check_in":start.isoformat(),"check_out":end.isoformat(),
               "preference":pref,"cached":False}
        CACHE[key]=(monotonic(),reply)
        while len(CACHE)>32:
            CACHE.popitem(last=False)
        return reply
    except TimeoutError as exc:
        if wait_accounted:
            raise
        planning_meter.agent_event("limit","hotel_search","queue_timeout",day=day_number,
                                   elapsed_ms=round((monotonic()-queued_at)*1000),tool_args=args)
        raise HotelReferenceError("美团住宿排队超时。","queue_timeout") from exc
    finally:
        account_wait()
        _WAITING.discard(ticket)
        if acquired:
            LOCK.release()


async def apply_planning_hotels(days, preference, *, wait_for_slot=False, wait_budget=None):
    """用已核对的美团候选设置酒店；第一名作默认，其余保留为备选。"""
    if not days or any(d.hotel and d.hotel.source in {"booked","manual"} for d in days):
        return False
    # 优先以有定位的完整游览日试算酒店首尾，不用直线半径淘汰。
    def score(day):
        valid=sum(a.location_verified is True and not a.dining for a in day.attractions)
        return (valid>0,not day.is_transfer_day and not day.start_anchor,valid)
    index=max(range(len(days)),key=lambda i:score(days[i]))
    report=await hotel_reference(days,index,preference,wait_for_slot=wait_for_slot,wait_budget=wait_budget)
    hotels=[]
    for row in report["items"]:
        # 推荐卡片仍归属美团原门店，价格评分不能贴到高德返回的别名或其他地点。
        hotels.append(Hotel(name=row["name"],poi_id=row["poi_id"],address=row["meituan_address"] or row["address"],
                            location=Location.model_validate(row["location"]),source="meituan",
                            source_url=row["url"],rating=row["rating"],price_range=row["masked_price"],
                            type=row["tier"]))
    if not hotels:
        return False
    minutes=report["items"][0]["minutes"]
    chosen=report["items"][0]
    note=f"按第 {days[index].day_index+1} 天试算，住宿相关路段约 {minutes} 分钟" if minutes is not None else "使用高德候选定位，通勤以实际路线为准"
    if key_text(chosen["map_name"]) != key_text(chosen["name"]):
        note += f" · 高德定位：{chosen['map_name']}"
    for day in days:
        day.hotel=hotels[0].model_copy(deep=True)
        day.hotel_alternatives=[h.model_copy(deep=True) for h in hotels[1:]]
        day.hotel_status="confirmed_location"
        day.hotel_reason=note
    return True
