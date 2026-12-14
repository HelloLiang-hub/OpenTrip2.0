"""Small reversible edits against a single saved roadbook revision."""
from pydantic import BaseModel, Field
from typing import Literal

from ..agents.trip_planner_agent import day_issues, hhmm, ISSUES, key_name
from ..models.schemas import Attraction, DayPlan, Location, TripRequest
from .place_tools import lookup_poi, nearby_attractions, suggestions
from .stay_routing import clean, enrich_routes, km, position, set_amap_photos


class Edit(BaseModel, extra="forbid"):
    revision: int = Field(ge=0)
    index: int = Field(ge=0,le=4)
    action: Literal["replace","up","down","lock"]
    poi_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,40}$")


def key_for(a):
    return a.poi_id or key_name(a.name)


async def alternatives(client, day, index, rejected):
    """搜索未出现过且不在排除清单的同城候选。"""
    current=day.attractions[index]
    if current.locked:
        return []
    city=day.map_city or day.city
    term=clean(current.category)
    if not term or term=="景点":
        term="旅游景点"
    current_names={key_name(a.name) for a in day.attractions}
    excluded={key_for(a) for a in day.attractions}|set(rejected)
    def eligible(rows):
        kept=[]
        for row in rows:
            if (row.get("id") and row["id"] not in excluded and
                    key_name(row["name"]) not in current_names and key_name(row["name"]) not in excluded):
                kept.append(row)
                excluded.add(row["id"])
        return kept
    # 优先围绕前后核验站点找片区，不把远郊旧站当成必须保留的搜索中心。
    neighbors=[a for a in day.attractions[max(0,index-1):index+2] if a is not current and a.location_verified]
    base=neighbors[0] if neighbors else current
    picked=[]
    if base.location_verified:
        center=base.location
        if len(neighbors)==2 and km(neighbors[0].location,neighbors[1].location)<=5:
            other=neighbors[1].location
            center=Location(longitude=(center.longitude+other.longitude)/2,latitude=(center.latitude+other.latitude)/2)
        rows,_=await nearby_attractions(client,city,center,base.amap_adcode)
        picked=eligible(rows)[:3]
    # 片区没有可选点时仍允许同城兜底；不为了凑三项混进远处结果。
    if picked:
        return picked
    rows,_=await suggestions(client,city,term,False)
    return eligible(rows)[:3]


async def create_preview(client, original: DayPlan, input: Edit, req: TripRequest, rejected):
    """只在单日副本上修改和核验，未保存前不触碰原行程。"""
    day=original.model_copy(deep=True)
    index=input.index
    if index>=len(day.attractions):
        raise ValueError("找不到这个景点")
    current=day.attractions[index]
    if current.dining:
        raise ValueError("用餐节点不能通过景点编辑调整")
    deny=set(rejected)
    protected=any(key_name(rule.name)==key_name(current.name) and (not rule.day or rule.day==day.day_index+1)
                  for rule in req.required_stops)
    if input.action=="lock":
        if current.locked and protected:
            raise ValueError("表单指定的必去景点不能解除保护")
        current.locked=not current.locked
        return day, sorted(deny)
    if current.locked:
        raise ValueError("请先解除锁定")
    if input.action=="replace":
        if not input.poi_id or input.poi_id in deny or input.poi_id in {x.poi_id for x in day.attractions}:
            raise ValueError("请选择其他景点，不能使用已排除或重复的地点")
        row,issue=await lookup_poi(client,input.poi_id,day.map_city or day.city)
        if not row or not position(row.get("location")):
            raise ValueError("无法核验这个景点的位置")
        name=clean(row.get("name"))
        if not name or key_name(name) in {key_name(a.name) for a in day.attractions} or key_name(name) in deny:
            raise ValueError("请选择其他景点，不能使用已排除或重复的地点")
        # 同时记 POI ID 和归一化名称，避免只换个别名又推荐回来。
        deny.update([key_for(current),key_name(current.name)])
        replacement=Attraction(name=name,address=clean(row.get("address")),location=position(row["location"]),
            poi_id=input.poi_id,amap_poi_name=name,location_match="manual",location_verified=True,
            description="手动选定的景点，出发前请核对开放与预约信息。",category=clean(row.get("type"))[:40] or "景点",
            start_time=current.start_time,visit_duration=current.visit_duration)
        set_amap_photos(replacement,row,day.map_city or day.city)
        day.attractions[index]=replacement
    else:
        target=index+(-1 if input.action=="up" else 1)
        if not 0<=target<len(day.attractions) or day.attractions[target].locked or day.attractions[target].dining:
            raise ValueError("不能越过锁定站或行程边界")
        other=day.attractions[target]
        current.start_time,other.start_time=other.start_time,current.start_time
        day.attractions[index],day.attractions[target]=other,current
    await enrich_routes(client,[day],day.transportation,preserve_verified=True)
    day.description=" · ".join(a.name for a in day.attractions)
    day.parking_hint=None
    day.food_hints=[]
    day.planning_issues=[ISSUES[r] for r in day_issues(day,req)]
    return day, sorted(deny)[:60]
