"""抵达安排的时段和路线约束，与旧行程分开处理。"""
from math import ceil

PERIOD_START = {"morning": 8 * 60, "afternoon": 12 * 60, "evening": 18 * 60}
PERIOD_LABEL = {"morning": "上午", "afternoon": "下午", "evening": "晚上"}


def clock(value):
    if not value:
        return None
    h, m = map(int, value.split(":"))
    return h * 60 + m


def arrival_floor(day):
    """已知时刻加实际起点的预留；仅知时段不显示确切抵达分钟。"""
    if not day.arrival_onward:
        return None
    base = clock(day.arrival_time) if day.arrival_time else PERIOD_START.get(day.arrival_period)
    return None if base is None else base + day.arrival_buffer_minutes


def arrival_via_hotel(day):
    """先去酒店且酒店与抵达点不同，才增加中途酒店节点。"""
    if (day.arrival_onward == "hotel_first" and day.start_anchor and day.hotel and day.hotel.location
            and day.start_anchor.poi_id != day.hotel.poi_id):
        a, b = day.start_anchor.location, day.hotel.location
        if (a.longitude, a.latitude) != (b.longitude, b.latitude):
            return day.hotel
    return None


def leading_route_count(day):
    if not day.attractions or not day.start_anchor:
        return 0
    return 2 if arrival_via_hotel(day) else 1


def arrival_ready(day):
    """读取实际首站之前的所有路段；缺路线时不把未知当成零分钟。"""
    ready = arrival_floor(day)
    if ready is None:
        return None, False
    count = leading_route_count(day)
    legs = day.route_legs[:count]
    missing = day.arrival_route_pending or len(legs) < count
    if day.arrival_onward == "hotel_first" and not (day.hotel and day.hotel.location):
        missing = True
    for leg in legs:
        if leg.issue == "same_point":
            continue
        if leg.status != "verified" or leg.duration_s is None:
            missing = True
        else:
            ready += ceil(leg.duration_s / 60)
    if arrival_via_hotel(day) and day.attractions:
        ready += 20  # 办理手续的规划预留，不代表酒店一定能提前入住。
    return ready, missing


def constrain_arrival_day(day):
    """后移普通站点或省略来不及的站点；已有固定预约一律保留。"""
    if not day.arrival_onward:
        return False, False
    ready, missing = arrival_ready(day)
    if missing and "抵达路段尚未完整核验，首站时间仅供参考" not in day.planning_issues:
        day.planning_issues.append("抵达路段尚未完整核验，首站时间仅供参考")
    if ready is None:
        return False, False
    previous = list(day.attractions)
    remaining = []
    removed = False
    cursor = ready
    changed = False
    late = (arrival_floor(day) or 0) >= 18 * 60
    for i, spot in enumerate(previous):
        if i and remaining and remaining[-1] is previous[i-1]:
            leg_index = leading_route_count(day) + i - 1
            if leg_index < len(day.route_legs):
                leg = day.route_legs[leg_index]
                if leg.status == "verified" and leg.duration_s is not None:
                    cursor += ceil(leg.duration_s / 60)
        original = clock(spot.start_time)
        intended = max(cursor, original or 0)
        next_fixed = next((clock(a.start_time) for a in previous[i+1:] if a.fixed_start_time), None)
        limit = min(21 * 60, next_fixed) if next_fixed is not None else 21 * 60
        # 不擅自把需预约的场馆改到没核实过的时段。
        risky_move = spot.reservation_required and original is not None and intended > original
        if not spot.locked and not spot.fixed_start_time and (late or intended + spot.visit_duration > limit or risky_move):
            removed = True
            continue
        if not spot.fixed_start_time and not risky_move and intended < 1440:
            value = f"{intended//60:02}:{intended%60:02}"
            if spot.start_time != value:
                spot.start_time = value
                changed = True
        remaining.append(spot)
        cursor = max(cursor, clock(spot.start_time) or 0) + spot.visit_duration
    if removed:
        day.attractions = remaining
        day.description = "抵达后按可用时间游览。" if remaining else "当天以抵达、用餐和入住为主。"
        note = "部分可选景点因抵达较晚或时间不足未安排"
        if note not in day.planning_issues:
            day.planning_issues.append(note)
    # 午餐已来不及则丢弃模型草稿中的午餐，避免与餐厅推荐互相矛盾。
    if ready >= 12 * 60:
        day.meals = [m for m in day.meals if m.type != "breakfast" and
                     (ready <= 13 * 60 + 45 or m.type != "lunch")]
    return removed, changed
