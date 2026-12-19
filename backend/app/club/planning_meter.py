"""Per-trip external request counters. Never store credentials, URLs, or request/response bodies."""
import asyncio
import json
from calendar import monthrange
from datetime import date, datetime, time as midnight, timedelta
from zoneinfo import ZoneInfo
import logging
import re
import sqlite3
from contextlib import closing, contextmanager
from contextvars import ContextVar

import httpx

from . import store

_active_trip: ContextVar[str | None] = ContextVar("metered_trip", default=None)
_last_model_day: ContextVar[tuple[str,str] | None] = ContextVar("metered_model_request_day",default=None)
log = logging.getLogger(__name__)
TZ = ZoneInfo("Asia/Shanghai")
TOOL_FIELDS = {
    "resolve_location":("city","place"),
    "compare_routes":("city","origin","destination"),
    "find_hotels":("city","place"),
    "search_nearby":("city","place","kind"),
    "lookup_guides":("city","place","topic"),
    "hotel_search":("city","area","check_in","check_out","tier"),
}
TOOL_ENUMS={"kind":{"parking","food"},"topic":{"opening","reservation","opening_reservation","visit","food"}}
# 厂商随工具定义派生，老记录同样能显示，不重写历史计数。
EVENT_PROVIDERS = {
    "resolve_location":"amap","compare_routes":"amap","find_hotels":"amap",
    "search_nearby":"amap","routes":"amap","amap":"amap",
    "lookup_guides":"tavily","tavily":"tavily",
    "model":"model","format_recovery":"model",
    "hotel_search":"meituan","meituan_hotel":"meituan",
}
AMAP_SERVICES = {
    "/v3/weather/weatherInfo": "weather",
    "/v3/place/text": "poi_search",
    "/v3/place/detail": "poi_detail",
    "/v3/place/around": "nearby",
    "/v3/geocode/geo": "geocode",
    "/v3/config/district": "district",
    "/v3/direction/transit/integrated": "transit",
    "/v3/direction/driving": "driving",
    "/v3/direction/walking": "walking",
    "/v3/direction/bicycling": "cycling",
    "/v4/direction/bicycling": "cycling",
}


@contextmanager
def scope(trip_id: str):
    token = _active_trip.set(trip_id)
    try:
        yield
    finally:
        _active_trip.reset(token)


def active() -> bool:
    return _active_trip.get() is not None


def model_name(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:@+-]{0,95}", value) else "other"


def _daily(con, trip_id, date_key, provider, service, *, attempts=0, ok=0, failures=0, samples=0, prompt=0, completion=0):
    """在原计量事务内追加按天统计，不细存原始请求。"""
    con.execute("""INSERT INTO plan_meter_daily
        (day,provider,service,attempts,ok,failures,usage_samples,input_tokens,output_tokens)
        SELECT ?,?,?,?,?,?,?,?,? FROM plan_meter_runs WHERE trip_id=?
        ON CONFLICT(day,provider,service) DO UPDATE SET
        attempts=attempts+excluded.attempts,ok=ok+excluded.ok,failures=failures+excluded.failures,
        usage_samples=usage_samples+excluded.usage_samples,input_tokens=input_tokens+excluded.input_tokens,
        output_tokens=output_tokens+excluded.output_tokens""",
        (date_key or store.day(),provider,service,attempts,ok,failures,samples,prompt,completion,trip_id))

def _add(provider, service, *, attempts=0, ok=0, samples=0, prompt=0, completion=0, date_key=None):
    trip_id = _active_trip.get()
    if not trip_id:
        return
    try:
        # Short lock wait: metering must not hold up the planner when storage is busy.
        with closing(sqlite3.connect(store.DB.as_uri()+"?mode=rw", uri=True, timeout=.2)) as con, con:
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("""INSERT INTO plan_meter_totals
                (trip_id,provider,service,attempts,ok,usage_samples,input_tokens,output_tokens)
                SELECT trip_id,?,?,?,?,?,?,? FROM plan_meter_runs WHERE trip_id=?
                ON CONFLICT(trip_id,provider,service) DO UPDATE SET
                attempts=attempts+excluded.attempts, ok=ok+excluded.ok,
                usage_samples=usage_samples+excluded.usage_samples,
                input_tokens=input_tokens+excluded.input_tokens,output_tokens=output_tokens+excluded.output_tokens
                """,(provider,service,attempts,ok,samples,prompt,completion,trip_id))
            _daily(con,trip_id,date_key,provider,service,attempts=attempts,ok=ok,samples=samples,prompt=prompt,completion=completion)
    except sqlite3.Error:
        log.warning("Unable to persist a planning usage counter")


def _failure(provider, service, reason, *, date_key=None):
    trip_id = _active_trip.get()
    if not trip_id:
        return
    try:
        with closing(sqlite3.connect(store.DB.as_uri()+"?mode=rw", uri=True, timeout=.2)) as con, con:
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("""INSERT INTO plan_meter_failures(trip_id,provider,service,reason,count)
                SELECT trip_id,?,?,?,1 FROM plan_meter_runs WHERE trip_id=?
                ON CONFLICT(trip_id,provider,service,reason) DO UPDATE SET count=count+1
                """, (provider,service,reason,trip_id))
            _daily(con,trip_id,date_key,provider,service,failures=1)
    except sqlite3.Error:
        log.warning("Unable to persist a planning usage failure")


def http_reason(status):
    return f"http_{status}" if type(status) is int and 100 <= status <= 599 else "unexpected_response"


def amap_reason(data):
    code = str(data.get("infocode", "")) if isinstance(data, dict) else ""
    return f"amap_{code}" if re.fullmatch("[0-9]{5}",code) and code != "10000" else "unexpected_response"


def exception_reason(exc):
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException)):
        return "timeout"
    if isinstance(exc, asyncio.CancelledError):
        return "cancelled"
    if isinstance(exc, httpx.HTTPStatusError):
        return http_reason(exc.response.status_code)
    if isinstance(exc, httpx.TransportError):
        return "network_error"
    if isinstance(exc, (ValueError, UnicodeError, AttributeError)):
        return "invalid_response"
    return "unexpected_response"


class Attempt:
    def __init__(self):
        self.success = False
        self.reason = None

    def ok(self):
        self.success = True

    def fail(self, reason):
        self.reason = reason


@contextmanager
def attempt(provider, service):
    """Count each dispatched attempt and its sanitized outcome, including retries."""
    counted = active()
    date_key=store.day() if counted else None
    if counted:
        _add(provider, service, attempts=1, date_key=date_key)
    result = Attempt()
    try:
        yield result
    except BaseException as exc:
        if counted:
            _failure(provider, service, result.reason or exception_reason(exc), date_key=date_key)
        raise
    else:
        if counted:
            if result.success:
                _add(provider, service, ok=1, date_key=date_key)
            else:
                _failure(provider, service, result.reason or "unexpected_response", date_key=date_key)


def _model_transport_failure(request, exc, *, stream=False):
    name = model_name(request.extensions.get("ot_planning_model"))
    reason = exception_reason(exc)
    _failure("model", name, f"stream_{reason}" if stream else reason, date_key=request.extensions.get("ot_usage_day"))


class _MeteredStream(httpx.SyncByteStream):
    def __init__(self, stream, request):
        self.inner = stream
        self.request = request

    def __iter__(self):
        try:
            yield from self.inner
        except httpx.TransportError as exc:
            _model_transport_failure(self.request, exc, stream=True)
            raise

    def close(self):
        self.inner.close()


class ModelTransport(httpx.HTTPTransport):
    def handle_request(self, request):
        if not active():
            return super().handle_request(request)
        try:
            response = super().handle_request(request)
        except httpx.TransportError as exc:
            _model_transport_failure(request, exc)
            raise
        if response.is_success:
            response.stream = _MeteredStream(response.stream, request)
        return response


def model_request(request):
    # Attach only a sanitized model identifier; this hook runs for every SDK retry.
    if not active():
        return
    service = model_name(request.extensions.get("ot_planning_model"))
    date_key=store.day()
    request.extensions["ot_usage_day"]=date_key
    _last_model_day.set((_active_trip.get(),date_key))
    _add("model",service,attempts=1,date_key=date_key)


def model_response(response):
    if not active():
        return
    service = model_name(response.request.extensions.get("ot_planning_model"))
    date_key=response.request.extensions.get("ot_usage_day")
    if response.is_success:
        _add("model", service, ok=1,date_key=date_key)
    else:
        _failure("model", service, http_reason(response.status_code),date_key=date_key)


def model_usage(model, usage):
    if not active() or usage is None:
        return
    prompt = getattr(usage, "prompt_tokens", None)
    completion = getattr(usage, "completion_tokens", None)
    if all(type(n) is int and 0 <= n <= 10**12 for n in (prompt, completion)):
        last=_last_model_day.get()
        date_key=last[1] if last and last[0]==_active_trip.get() else None
        _add("model",model_name(model),samples=1,prompt=prompt,completion=completion,date_key=date_key)


def sanitize_tool_args(action, raw):
    """仅保留可供管理员排查的参数白名单；异常文本宁可省略。"""
    if action == "amap" and isinstance(raw,dict):
        allowed = set(AMAP_SERVICES.values()) | {"other"}
        return {"service":raw["service"]} if raw.get("service") in allowed else {}
    if action not in TOOL_FIELDS or not isinstance(raw,str) or len(raw)>4096:
        return {}
    try:
        data=json.loads(raw)
    except (ValueError,TypeError):
        return {}
    if not isinstance(data,dict):
        return {}
    safe={}
    for key in TOOL_FIELDS[action]:
        value=data.get(key)
        if not isinstance(value,str):
            continue
        value=value.strip()
        if key in TOOL_ENUMS:
            if value in TOOL_ENUMS[key]:
                safe[key]=value
            continue
        if not re.fullmatch(r"[\w \u3400-\u9fff·、（）()#&，,.\-]{1,96}",value):
            continue
        if (re.search(r"[A-Za-z0-9_]{20,}|\d{7,}",value) or
            re.search(r"(?i)(api.?key|authorization|bearer|password|cookie|secret|token|密钥|口令|密码|(?:^| )(?:sk-|tvly-|gh[pousr]_|eyJ))",value)):
            continue
        safe[key]=value
    return safe


def agent_event(phase, action, outcome, *, elapsed_ms=0, day=None, round=None, tool_args=None):
    import time
    trip_id = _active_trip.get()
    valid = {"prepare","draft","verify","repair","finish","tool","service","cache","limit","edit"}
    actions = {"research","model","routes","patch","result","resolve_location","compare_routes","find_hotels",
               "search_nearby","lookup_guides","amap","tavily","hotel_search","meituan_hotel","edit_preview","edit_commit","draft_format","format_recovery","workflow_node"}
    outcomes = {"ok","failed","budget","hit","unavailable","invalid","accepted","rejected","schedule_conflict",
                "queued","retry","coalesced","queue_timeout","walking_limit","unresolved_place","missing_route","partial","no_change","complete",
                "selected","fallback_no_match","fallback_timeout","fallback_unavailable","queue_skipped","fallback_queue_timeout","started","cancelled","draft_invalid_json","draft_day_count","draft_day_shape","draft_missing_stops","draft_tools_at_end"}
    if not trip_id or phase not in valid or action not in actions or outcome not in outcomes:
        return
    try:
        with closing(sqlite3.connect(store.DB.as_uri()+"?mode=rw",uri=True,timeout=.2)) as c, c:
            c.execute("PRAGMA foreign_keys=ON")
            args=sanitize_tool_args(action,tool_args) if phase in {"tool","service","cache","limit"} else {}
            # 预留节点状态空间，路线调用较多时也能保留节点结束记录。
            is_node=int(action=="workflow_node")
            c.execute("""INSERT INTO plan_agent_events(trip_id,phase,action,outcome,elapsed_ms,day,round,at,tool_args)
                         SELECT trip_id,?,?,?,?,?,?,?,? FROM plan_meter_runs WHERE trip_id=?
                         AND (SELECT count(*) FROM plan_agent_events WHERE trip_id=?
                              AND (action='workflow_node')=?) < ?""",
                      (phase,action,outcome,max(0,min(240000,int(elapsed_ms))),day,round,int(time.time()),
                       json.dumps(args,ensure_ascii=False) if args else None,trip_id,trip_id,is_node,32 if is_node else 180))
    except sqlite3.Error:
        log.warning("Unable to persist planning agent event")


def read(trip_id):
    with store.connection() as con:
        row = con.execute("""SELECT t.status,r.trip_id AS tracked FROM trips t
            LEFT JOIN plan_meter_runs r ON r.trip_id=t.id WHERE t.id=?""", (trip_id,)).fetchone()
        if not row:
            return None
        rows = con.execute("""SELECT provider,service,attempts,ok,usage_samples,input_tokens,output_tokens
            FROM plan_meter_totals WHERE trip_id=? ORDER BY provider,service""", (trip_id,)).fetchall()
        failures = con.execute("""SELECT provider,service,reason,count FROM plan_meter_failures
            WHERE trip_id=? ORDER BY count DESC,reason""",(trip_id,)).fetchall()
        events = con.execute("SELECT phase,action,outcome,elapsed_ms,day,round,at,tool_args FROM plan_agent_events WHERE trip_id=? ORDER BY id",(trip_id,)).fetchall()
    indexed = {}
    for item in failures:
        indexed.setdefault((item["provider"],item["service"]),[]).append(
            {"code":item["reason"],"count":item["count"]})
    return {"tracked": row["tracked"] is not None, "status": row["status"], "agent_events": [{**dict(event),"provider":EVENT_PROVIDERS.get(event["action"],"opentrip"),"tool_args":json.loads(event["tool_args"]) if event["tool_args"] else None} for event in events],
            "services": [{**dict(item),"failures":indexed.get((item["provider"],item["service"]),[])}
                         for item in rows]}

def usage_statistics(period, selection, provider="", service=""):
    """按北京时间统计实际发出的计量请求，月视图同时保留日期分布。"""
    if period=="day":
        key=selection or store.day()
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",key):
            raise ValueError("日期格式应为 YYYY-MM-DD")
        start=date.fromisoformat(key)
        end=start+timedelta(days=1)
    elif period=="month":
        key=selection or store.day()[:7]
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}",key):
            raise ValueError("月份格式应为 YYYY-MM")
        start=date.fromisoformat(key+"-01")
        end=start+timedelta(days=monthrange(start.year,start.month)[1])
    else:
        raise ValueError("不支持的统计周期")
    if provider not in {"","model","amap","tavily","meituan","qweather"}:
        raise ValueError("不支持的服务商")
    if service and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:@+-]{0,95}",service):
        raise ValueError("无效的服务名称")
    fields=("attempts","ok","failures","usage_samples","input_tokens","output_tokens")
    sums=", ".join(f"SUM({field}) AS {field}" for field in fields)
    lower,upper=start.isoformat(),end.isoformat()
    where="day>=? AND day<? AND (?='' OR provider=?) AND (?='' OR service=?)"
    args=(lower,upper,provider,provider,service,service)
    def epoch(d):
        return int(datetime.combine(d,midnight.min,tzinfo=TZ).timestamp())
    with store.connection() as con:
        since=con.execute("SELECT value FROM plan_stats_metadata WHERE key='daily_since'").fetchone()
        rows=con.execute(f"SELECT provider,service,{sums} FROM plan_meter_daily WHERE {where} GROUP BY provider,service ORDER BY provider,attempts DESC,service",args).fetchall()
        day_rows=con.execute(f"SELECT day,{sums} FROM plan_meter_daily WHERE {where} GROUP BY day ORDER BY day",args).fetchall()
        options=con.execute("SELECT DISTINCT provider,service FROM plan_meter_daily WHERE day>=? AND day<? AND (?='' OR provider=?) ORDER BY provider,service",
                            (lower,upper,provider,provider)).fetchall()
        tools=[]
        if not provider and not service:
            tools=con.execute("""SELECT action, SUM(CASE WHEN phase='tool' THEN 1 ELSE 0 END) AS executed,
                        SUM(CASE WHEN phase='limit' THEN 1 ELSE 0 END) AS skipped
                  FROM plan_agent_events WHERE at>=? AND at<? AND
                  (phase='tool' OR (phase='limit' AND action IN ('resolve_location','compare_routes','find_hotels','search_nearby','lookup_guides')))
                  GROUP BY action ORDER BY executed DESC,action""",(epoch(start),epoch(end))).fetchall()
    total={k:sum(r[k] or 0 for r in rows) for k in fields}
    counted={r["day"]:dict(r) for r in day_rows}
    days=[lower] if period=="day" else [(start+timedelta(days=i)).isoformat() for i in range((end-start).days)]
    return {"period":period,"selection":key,"timezone":str(TZ),"tracked_since":since["value"] if since else None,
        "totals":total,"services":[dict(r) for r in rows],"options":[dict(r) for r in options],
        "daily":[counted.get(d,{"day":d,**dict.fromkeys(fields,0)}) for d in days],
        "tool_totals":[{**dict(t),"provider":EVENT_PROVIDERS.get(t["action"],"opentrip")} for t in tools]}
