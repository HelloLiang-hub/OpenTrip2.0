"""从智能体建议与路书事实整理出发清单，保持项目 ID 稳定。"""
from hashlib import sha256
import re

from ..models.schemas import DepartureSuggestion


def tidy(value, maximum):
    """拒绝非文本字段，将模型生成的内容限制为简短单行。"""
    return " ".join(value.split())[:maximum] if isinstance(value, str) else ""


def normalize_departure_suggestions(raw):
    """清单是附加信息，模型漏写或写错不能使规划失败。"""
    clean, seen = [], set()
    for row in raw[:20] if isinstance(raw, list) else []:
        if not isinstance(row, dict):
            continue
        title = tidy(row.get("title"), 34)
        key = identity(title)
        if not key or key in seen:
            continue
        seen.add(key)
        group = row.get("group")
        clean.append(DepartureSuggestion(title=title, detail=tidy(row.get("detail"), 70),
            group=group if group in ("essentials","documents","on_the_road") else "on_the_road"))
        if len(clean) == 8:
            break
    return clean


def identity(title):
    return re.sub(r"[^\w]", "", title, flags=re.UNICODE).casefold().replace("_", "")


def build_departure_checklist(plan):
    """补齐通用必带项，再加入与路书和已知天气相关的出发准备。"""
    essentials = [
        ("essentials","身份证件","带好办理乘车或入住所需的有效证件。"),
        ("essentials","手机、充电线和充电宝","出门前充满电，并核对交通工具对充电宝的要求。"),
        ("essentials","随身个人用品","出发前确认日常使用的个人必需品已经带齐。"),
        ("documents","交通与住宿凭证","检查已购车票、已订住宿及相关电子凭证。"),
    ]
    days = [d for d in (plan.get("days") or []) if isinstance(d, dict)]
    if any(d.get("is_transfer_day") for d in days):
        essentials.append(("documents","核对跨城到站信息","对照车票核对出发站、到达站与换城当天的时间安排。"))
    if any(re.search("自驾|驾车", d.get("transportation") or "") for d in days):
        essentials.append(("documents","驾驶及车辆证件","自驾时确认驾驶证和车辆相关证件，租车时核对取还车资料。"))
    if any(a.get("reservation_required") is True for d in days for a in (d.get("attractions") or []) if isinstance(a,dict)):
        essentials.append(("documents","景点预约凭证","确认需要预约的景点、入场时段和携带证件。"))
    forecasts = [w for w in (plan.get("weather_info") or []) if isinstance(w,dict)]
    if any("雨" in str(w.get("day_weather") or "") or
           (isinstance(w.get("precipitation_probability"),int) and w["precipitation_probability"] >= 50) for w in forecasts):
        essentials.append(("on_the_road","便携雨具","行程覆盖的预报中有降雨提示，出发前再看一次天气。"))
    suggestions = normalize_departure_suggestions(plan.get("departure_suggestions"))
    if not suggestions:
        essentials.extend([
            ("on_the_road","舒适鞋袜和备用衣物","按步行量、停留天数和预报准备。"),
            ("on_the_road","离线行程与地图","把重要地址和联系人保存在没网也能打开的位置。"),
        ])
    rows = [*essentials, *((s.group,s.title,s.detail) for s in suggestions)]
    seen, items = set(), []
    for group,title,detail in rows:
        key = identity(title)
        if key in seen:
            continue
        seen.add(key)
        items.append({"id":sha256(key.encode()).hexdigest()[:20],"group":group,"title":title,"detail":detail})
        if len(items) == 14:
            break
    return items, "agent" if suggestions else "basic"
