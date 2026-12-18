"""旅行规划 API 路由 - WebSocket 同步 + 轮询兼容模式"""

import asyncio
import hashlib
from time import monotonic
import json
import os
import re
import traceback
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Literal

import httpx

from pydantic import BaseModel, Field

from fastapi import APIRouter, HTTPException, Body, Query, Request, WebSocket, WebSocketDisconnect

from ...club import planning_meter, store as club
from ...config import get_settings
from ...agents.trip_planner_agent import get_trip_planner_agent
from ...models.schemas import DayAnchor, DayPlan, Hotel, TripPlan, TripPlanResponse, TripRequest
from ...agents.trip_planner_agent import replace_budget
from ...services.itinerary_edits import Edit, alternatives, create_preview
from ...services.agent_budget import RunBudget, budget as agent_budget
from ...services.place_tools import lookup_poi
from ...services.qweather import refresh_for_days
from ...services.destination_cities import CityDirectoryUnavailable, validate_city
from ...services import meituan_hotel
from ...services.stay_routing import (amap_key, clean, enrich_routes, poi_average_spend, poi_hotel_rating,
                              position, restore_boundary_placeholders, same_city, saved_leg_index)

router = APIRouter(prefix="/trip", tags=["旅行规划"])

# 内存任务存储（单实例部署足够）
_tasks: Dict[str, Dict[str, Any]] = {}
_route_refresh_busy = False
_club_planning_limit = asyncio.Semaphore(club.RUNNING_LIMIT)
_FINAL_TASK_STATUS = {"completed", "failed"}
_TASKS_DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "trip_tasks"


def _create_task_state(task_id: str) -> Dict[str, Any]:
    """初始化任务状态。"""
    return {
        "task_id": task_id,
        "plan_id": task_id,
        "status": "processing",
        "stage": "submitted",
        "progress": 0,
        "message": "任务已提交，等待执行...",
        "result": None,
        "error": None,
        "request_payload": None,
        "subscribers": [],  # list[asyncio.Queue]
    }


def _serialize_result(result: Any) -> Any:
    if result is None:
        return None
    if hasattr(result, "model_dump"):
        return result.model_dump(mode="json")
    return result


def _task_file_path(task_id: str) -> Path:
    """获取任务持久化文件路径。"""
    return _TASKS_DATA_DIR / f"{task_id}.json"


def _normalize_loaded_task(task_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """将磁盘中的任务结构恢复为内存可用格式。"""
    task = _create_task_state(task_id)
    task.update(
        {
            "plan_id": payload.get("plan_id", task_id),
            "status": payload.get("status", "failed"),
            "stage": payload.get("stage", "failed"),
            "progress": payload.get("progress", 100),
            "message": payload.get("message", ""),
            "city_progress": payload.get("city_progress"),
            "result": payload.get("result"),
            "error": payload.get("error"),
            "request_payload": payload.get("request_payload"),
            "edit_history": payload.get("edit_history"),
            "edit_rejected": payload.get("edit_rejected") or {},
        }
    )
    task["subscribers"] = []

    # 服务重启后，处理中任务无法恢复执行，直接标记为失败，避免前端无限等待。
    if task["status"] not in _FINAL_TASK_STATUS:
        task["status"] = "failed"
        task["stage"] = "failed"
        task["progress"] = 100
        task["error"] = "服务已重启，未完成的旅行规划任务无法恢复，请重新生成。"
        task["message"] = task["error"]

    return task


def _persist_task_state(task_id: str, task: Dict[str, Any], *, strict=False) -> None:
    """将任务状态持久化到本地 JSON 文件。"""
    try:
        payload = {
            "task_id": task_id,
            "plan_id": task.get("plan_id", task_id),
            "status": task.get("status", "processing"),
            "stage": task.get("stage", ""),
            "progress": task.get("progress", 0),
            "message": task.get("message", ""),
            "city_progress": task.get("city_progress"),
            "result": _serialize_result(task.get("result")),
            "error": task.get("error"),
            "request_payload": task.get("request_payload"),
            "edit_history": task.get("edit_history"),
            "edit_rejected": task.get("edit_rejected") or {},
        }
        if club.ENABLED:
            club.save_task(task_id,payload)
            return
        _TASKS_DATA_DIR.mkdir(parents=True, exist_ok=True)
        target = _task_file_path(task_id)
        tmp = target.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        tmp.replace(target)
    except Exception as e:
        if strict:
            raise
        print(f"⚠️  持久化任务 {task_id} 失败: {e}")


def _load_task_from_disk(task_id: str) -> Dict[str, Any] | None:
    """从磁盘加载单个任务。"""
    if club.ENABLED:
        payload = club.read_task(task_id)
        if not payload:
            return None
        task = _normalize_loaded_task(task_id,payload)
        _tasks[task_id] = task
        return task
    path = _task_file_path(task_id)
    if not path.exists():
        return None

    try:
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        if not isinstance(payload, dict):
            return None
        task = _normalize_loaded_task(task_id, payload)
        _tasks[task_id] = task
        return task
    except Exception as e:
        print(f"⚠️  读取任务 {task_id} 失败: {e}")
        return None


def _load_persisted_tasks() -> None:
    """服务启动时预加载历史任务。"""
    if club.ENABLED or not _TASKS_DATA_DIR.exists():
        return

    loaded = 0
    for path in sorted(_TASKS_DATA_DIR.glob("*.json")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            if not isinstance(payload, dict):
                continue
            task_id = str(payload.get("task_id") or path.stem)
            _tasks[task_id] = _normalize_loaded_task(task_id, payload)
            loaded += 1
        except Exception as e:
            print(f"⚠️  加载历史任务 {path.name} 失败: {e}")

    if loaded:
        print(f"📦 已加载 {loaded} 个持久化旅行任务")


def _get_task(task_id: str) -> Dict[str, Any] | None:
    """优先从内存读取任务，不存在时回退到磁盘。"""
    return _tasks.get(task_id) or _load_task_from_disk(task_id)


def enforce_owner(request: Request, task_id: str):
    if club.ENABLED:
        user = getattr(request.state,"club_user",None)
        if not user or not club.owns(task_id,user["id"]):
            raise HTTPException(404,"找不到这份行程。")


def _build_history_item(task_id: str, payload: Dict[str, Any], updated_at: str) -> Dict[str, Any] | None:
    """从持久化任务中提取首页历史列表所需的摘要。"""
    if payload.get("status") != "completed":
        return None

    result = payload.get("result") or {}
    plan = result.get("data") or {}
    request_payload = payload.get("request_payload") or {}

    city = plan.get("city") or request_payload.get("city") or ""
    cities = plan.get("cities") or []
    start_date = plan.get("start_date") or request_payload.get("start_date") or ""
    end_date = plan.get("end_date") or request_payload.get("end_date") or ""
    days = plan.get("days") or []
    travel_days = request_payload.get("travel_days") or (len(days) if isinstance(days, list) else 0)
    overall_suggestions = plan.get("overall_suggestions") or result.get("message") or ""

    if not city and not cities:
        return None

    # 多城市时 city 显示为 "北京 → 西安" 形式
    display_city = ' → '.join(cities) if len(cities) > 1 else city

    return {
        "plan_id": payload.get("plan_id", task_id),
        "task_id": task_id,
        "city": display_city,
        "cities": cities,
        "start_date": start_date,
        "end_date": end_date,
        "travel_days": travel_days,
        "updated_at": updated_at,
        "overall_suggestions": overall_suggestions,
    }


def _load_history_items(limit: int = 10) -> list[Dict[str, Any]]:
    """按最近更新时间返回已完成的历史计划摘要。"""
    if not _TASKS_DATA_DIR.exists():
        return []

    items: list[Dict[str, Any]] = []
    for path in sorted(_TASKS_DATA_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            if not isinstance(payload, dict):
                continue
            updated_at = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
            item = _build_history_item(str(payload.get("task_id") or path.stem), payload, updated_at)
            if item:
                items.append(item)
            if len(items) >= limit:
                break
        except Exception as e:
            print(f"⚠️  读取历史任务 {path.name} 失败: {e}")

    return items


def _build_task_event(task_id: str, task: Dict[str, Any], include_result: bool = True) -> Dict[str, Any]:
    """从任务状态构建对前端可消费的事件对象。"""
    event = {
        "task_id": task_id,
        "plan_id": task.get("plan_id", task_id),
        "status": task.get("status", "processing"),
        "stage": task.get("stage", ""),
        "progress": task.get("progress", 0),
        "message": task.get("message", ""),
    }
    if task.get("city_progress"):
        event["city_progress"] = task["city_progress"]
    if task.get("error"):
        event["error"] = task["error"]
    if task.get("status") == "failed" and task.get("request_payload") is not None:
        event["request_payload"] = task["request_payload"]
    if include_result and task.get("result") is not None:
        event["result"] = _serialize_result(task["result"])
    return event


def _broadcast_task_event(task_id: str, event: Dict[str, Any]) -> None:
    """将任务事件广播给当前所有 WebSocket 订阅者。"""
    task = _tasks.get(task_id)
    if not task:
        return

    dead_queues = []
    for queue in task.get("subscribers", []):
        try:
            queue.put_nowait(event)
        except Exception:
            dead_queues.append(queue)

    if dead_queues:
        task["subscribers"] = [q for q in task.get("subscribers", []) if q not in dead_queues]


async def _update_task_state(
    task_id: str,
    *,
    status: str | None = None,
    stage: str | None = None,
    progress: int | None = None,
    message: str | None = None,
    city_progress: dict | None = None,
    result: Any = None,
    error: str | None = None,
) -> None:
    """更新任务状态并广播事件。"""
    task = _tasks.get(task_id)
    if not task:
        return

    if status is not None:
        task["status"] = status
    if stage is not None:
        task["stage"] = stage
        task["city_progress"] = city_progress
    if progress is not None:
        task["progress"] = progress
    if message is not None:
        task["message"] = message
    if result is not None:
        task["result"] = result
    if error is not None:
        task["error"] = error

    _persist_task_state(task_id, task)
    event = _build_task_event(task_id, task, include_result=True)
    _broadcast_task_event(task_id, event)


@router.post(
    "/plan",
    summary="提交旅行规划任务",
    description="异步提交旅行规划请求，立即返回 task_id；可通过 WebSocket 或 /trip/status/{task_id} 获取执行状态",
)
async def plan_trip(request: TripRequest, http: Request):
    """提交旅行规划任务（立即返回 task_id）。"""
    # 新建行程先检查上限，避免无效请求查询区划、排队或扣额度。
    # 保留旧请求模型的兼容范围，不影响查看或局部编辑历史行程。
    if len(request.cities) > 3:
        raise HTTPException(400, "单次行程最多支持 3 个目的地。")
    if request.travel_days > 7:
        raise HTTPException(400, "单次行程全程合计最多 7 天。")
    # 校验城市后再进入队列或扣额度。
    if any(not stay.city_adcode for stay in request.cities):
        raise HTTPException(422, "请从目的地下拉列表选择国内城市。")
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            for stay in request.cities:
                selected = await validate_city(client, stay.city_adcode, stay.city)
                if selected is None:
                    raise HTTPException(422, "目的地不是有效城市，请重新选择。")
                stay.city = stay.map_city = selected.name
            request.city = request.cities[0].city
    except CityDirectoryUnavailable:
        raise HTTPException(503, "暂时无法校验目的地，请稍后重试。此次未扣额度。") from None
    task_id = uuid.uuid4().hex if club.ENABLED else str(uuid.uuid4())[:8]
    state = _create_task_state(task_id)
    if club.ENABLED:
        user = http.state.club_user
        key = http.headers.get("idempotency-key") or uuid.uuid4().hex
        if not re.fullmatch(r"[A-Za-z0-9_-]{12,100}",key):
            raise HTTPException(400,"提交标识无效。")
        if not get_settings().tavily_api_key.strip():
            msg = ("请在管理后台 → 系统配置填写 Tavily API Key，再提交规划。" if user["role"] == "admin"
                   else "攻略搜索还没配置，请联系管理员。此次未扣生成额度。")
            raise HTTPException(status_code=503, detail=msg)
        request.user_id = None
        state["request_payload"] = request.model_dump(mode="json")
        state["stage"] = "queued"
        state["message"] = "已排队，正在等待开始规划…"
        outcome, existing, status = club.reserve_task(user,task_id,key,state)
        if outcome=="duplicate":
            return {"task_id":existing,"plan_id":existing,"status":status,"ws_url":f"/api/trip/ws/{existing}"}
        if outcome!="created":
            messages = {"active":"你已有一个规划任务在运行。","busy":"规划队列已满，请稍后再试。",
                        "quota":"今天的生成额度已用完。","inactive":"账号已停用。"}
            raise HTTPException(429 if outcome!="inactive" else 403,messages[outcome])
        _tasks[task_id] = state
        asyncio.create_task(_run_club_task(task_id,request))
        return {"task_id":task_id,"plan_id":task_id,"status":"processing","ws_url":f"/api/trip/ws/{task_id}"}
    _tasks[task_id] = state
    state["request_payload"] = request.model_dump(mode="json")
    _persist_task_state(task_id,state)

    await _update_task_state(
        task_id,
        status="processing",
        stage="submitted",
        progress=5,
        message="任务已提交，正在初始化流程...",
    )

    # 启动后台任务
    asyncio.create_task(_run_trip_planning(task_id, request))

    return {
        "task_id": task_id,
        "plan_id": task_id,
        "status": "processing",
        "ws_url": f"/api/trip/ws/{task_id}",
        "message": f"任务已提交，可通过 WebSocket /api/trip/ws/{task_id} 实时订阅状态",
    }


async def _run_club_task(task_id: str, request: TripRequest):
    async with _club_planning_limit:
        if not club.job_owner_active(task_id):
            await _update_task_state(task_id,status="failed",stage="failed",progress=100,
                                     message="账号已停用。",error="账号已停用。")
            return
        await _update_task_state(task_id,status="processing",stage="initializing",progress=5,message="开始规划…")
        try:
            with planning_meter.scope(task_id):
                await _run_trip_planning(task_id,request)
        finally:
            _tasks.pop(task_id,None)


async def _save_preferences_after_trip(user_id: str, request: TripRequest, trip_plan) -> None:
    """行程生成成功后，异步提取用户偏好并写入记忆库（失败不影响主流程）"""
    try:
        from ...memory import MemoryManager, PreferenceExtractor

        user_query = (
            f"城市: {request.city}; "
            f"偏好: {', '.join(request.preferences) if request.preferences else '无'}; "
            f"额外要求: {request.free_text_input or '无'}"
        )
        if hasattr(trip_plan, "model_dump"):
            trip_content = json.dumps(trip_plan.model_dump(mode="json"), ensure_ascii=False)
        else:
            trip_content = str(trip_plan)

        extractor = PreferenceExtractor()
        prefs = await extractor.extract_preferences(user_query, trip_content)
        mm = MemoryManager.get_instance()
        for content, score in prefs:
            await mm.add_memory(user_id, content, source="implicit", init_weight=score)
        print(f"🧠 用户 {user_id[:8]} 偏好记忆已更新，新增/合并 {len(prefs)} 条")
    except Exception as e:
        print(f"⚠️  偏好记忆提取失败: {e}")


async def _run_trip_planning(task_id: str, request: TripRequest):
    """后台执行旅行规划并推送进度。"""
    try:
        await _update_task_state(
            task_id,
            status="processing",
            stage="initializing",
            progress=5,
            message="准备规划服务…",
        )
        agent = await asyncio.to_thread(get_trip_planner_agent, isolated=True) if club.ENABLED else get_trip_planner_agent()

        async def progress_callback(stage: str, message: str, progress: int, *, city_progress: dict | None = None) -> None:
            await _update_task_state(
                task_id,
                status="processing",
                stage=stage,
                progress=progress,
                message=message,
                city_progress=city_progress,
            )

        use_meituan=bool(club.ENABLED and meituan_hotel.enabled(club.ORIGIN) and club.job_owner_is_admin(task_id))
        trip_plan = await agent.plan_trip(request, progress_callback=progress_callback, use_meituan=use_meituan)

        # 异步提取用户偏好到记忆库（不阻塞主流程）
        _user_id = (getattr(request, "user_id", "") or "").strip()
        if _user_id and os.getenv("ENABLE_USER_MEMORY", "false").lower() == "true":
            asyncio.create_task(_save_preferences_after_trip(_user_id, request, trip_plan))

        trip_result = TripPlanResponse(
            success=True,
            message="旅行计划生成成功",
            plan_id=task_id,
            data=trip_plan,
        )

        print(f"✅ 任务 {task_id} 完成")
        await _update_task_state(
            task_id,
            status="completed",
            stage="completed",
            progress=100,
            message="旅行计划生成成功",
            result=trip_result,
        )

    except Exception as e:
        if club.ENABLED:
            print(f"规划任务 {task_id} 失败: {type(e).__name__}")
        else:
            print(f"❌ 任务 {task_id} 失败: {e}")
            traceback.print_exc()

        # 针对小红书 Cookie 过期异常做出特殊处理返回给前端
        try:
            from ...services.xhs_service import XHSCookieExpiredError

            if isinstance(e, XHSCookieExpiredError):
                error_msg = f"【认证失败】{str(e)}"
            else:
                error_msg = str(e)
        except ImportError:
            error_msg = str(e)
        if club.ENABLED:
            error_msg = "规划没能完成，请稍后重试；若持续失败请联系管理员。"

        await _update_task_state(
            task_id,
            status="failed",
            stage="failed",
            progress=100,
            message=error_msg,
            error=error_msg,
        )


@router.websocket("/ws/{task_id}")
async def trip_task_ws(websocket: WebSocket, task_id: str):
    """WebSocket 订阅任务状态。"""
    if club.ENABLED:
        actor = club.session(websocket.cookies.get(club.COOKIE))
        if not actor or websocket.headers.get("origin") != club.ORIGIN or not club.owns(task_id,actor["id"]):
            await websocket.close(code=1008)
            return
    await websocket.accept()
    task = _get_task(task_id)
    if not task:
        await websocket.send_json(
            {
                "task_id": task_id,
                "plan_id": task_id,
                "status": "failed",
                "stage": "failed",
                "progress": 100,
                "message": "任务不存在",
                "error": "任务不存在",
            }
        )
        await websocket.close(code=1008)
        return

    queue: asyncio.Queue = asyncio.Queue()
    task["subscribers"].append(queue)

    # 先发送快照，保证前端后连也能同步当前状态
    snapshot = _build_task_event(task_id, task, include_result=True)
    await websocket.send_json(snapshot)
    if snapshot["status"] in _FINAL_TASK_STATUS:
        try:
            await websocket.close()
        except Exception:
            pass
        task["subscribers"] = [q for q in task.get("subscribers", []) if q is not queue]
        return

    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(),timeout=12) if club.ENABLED else await queue.get()
            except asyncio.TimeoutError:
                if not club.session(websocket.cookies.get(club.COOKIE)):
                    break
                continue
            if club.ENABLED and not club.session(websocket.cookies.get(club.COOKIE)):
                break
            await websocket.send_json(event)
            if event.get("status") in _FINAL_TASK_STATUS:
                break
    except WebSocketDisconnect:
        pass
    finally:
        task = _tasks.get(task_id)
        if task:
            task["subscribers"] = [q for q in task.get("subscribers", []) if q is not queue]
        try:
            await websocket.close()
        except Exception:
            pass


@router.get(
    "/history",
    summary="最近历史计划",
    description="返回最近成功生成的旅行计划摘要，供首页快速找回历史计划",
)
async def get_trip_history(request: Request, limit: int = 10):
    """查询最近的历史计划摘要。"""
    safe_limit = max(1, min(int(limit or 10), 50))
    if club.ENABLED:
        rows = club.club_history(request.state.club_user["id"],safe_limit)
        return {"items":[item for i,p,ts in rows if (item := _build_history_item(i,p,datetime.fromtimestamp(ts).isoformat(timespec="seconds")))]}
    return {
        "items": _load_history_items(safe_limit),
    }


@router.get(
    "/status/{task_id}",
    summary="查询任务状态",
    description="轮询旅行规划任务的执行状态和结果（兼容旧客户端）",
)
async def get_task_status(task_id: str, request: Request):
    """查询任务执行状态。"""
    enforce_owner(request,task_id)
    task = _get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    if task["status"] == "completed":
        return {
            "task_id": task_id,
            "plan_id": task.get("plan_id", task_id),
            "status": "completed",
            "result": _serialize_result(task.get("result")),
        }
    if task["status"] == "failed":
        return {
            "task_id": task_id,
            "plan_id": task.get("plan_id", task_id),
            "status": "failed",
            "error": task.get("error", ""),
            "request_payload": task.get("request_payload"),
        }
    return {
        "task_id": task_id,
        "plan_id": task.get("plan_id", task_id),
        "status": "processing",
        "stage": task.get("stage", ""),
        "progress": task.get("progress", 0),
        "progress_text": task.get("message", "处理中..."),
        "city_progress": task.get("city_progress"),
    }


@router.post("/status/{task_id}/map/{day_index}", summary="重新核验已保存行程的单日路线")
async def recheck_day_map(task_id: str, day_index: int, request: Request, stop_index: int | None = None,
                          poi_id: str | None = Query(default=None, pattern=r"^[A-Za-z0-9_-]{1,40}$"),
                          expected: dict[str, str] | None = Body(default=None)):
    global _route_refresh_busy
    enforce_owner(request,task_id)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task_id):
        raise HTTPException(404, "找不到这份行程。")
    task = _get_task(task_id)
    if not task or task["status"] != "completed":
        raise HTTPException(404, "找不到已完成的行程。")
    original = _serialize_result(task.get("result")) or {}
    plan = original.get("data") or {}
    days = plan.get("days") or []
    if not 0 <= day_index < len(days):
        raise HTTPException(404, "找不到这一天。")
    if not amap_key():
        raise HTTPException(422, "请先在运行配置中填写高德 Web 服务 Key。底图 JS Key 不用于路线核验。")
    if _route_refresh_busy:
        raise HTTPException(409, "已有一路行程正在核验，请稍后再试。")
    day = DayPlan.model_validate(days[day_index])
    if not day.city:
        day.city = plan.get("city") or ""
    if stop_index is not None and not 0 <= stop_index < len(day.attractions):
        raise HTTPException(404, "找不到该景点。")
    if poi_id:
        if stop_index is None or not expected:
            raise HTTPException(422, "请先选择要更换定位的景点。")
        stop = day.attractions[stop_index]
        if expected.get("name") != stop.name or expected.get("address") != stop.address:
            raise HTTPException(409, "此站点已编辑，请从历史行程打开保存的原版后更换定位。")
    if stop_index is None and len(day.attractions) > 16:
        raise HTTPException(422, "当天景点超过 16 个，无法一次核验。")
    _route_refresh_busy = True
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            selected_poi = None
            if poi_id:
                selected_poi, issue = await asyncio.wait_for(lookup_poi(client, poi_id, day.city), timeout=12)
                if not selected_poi:
                    if issue == "rate_limited":
                        raise HTTPException(429, "高德搜索限流或额度不足，原定位未改动。")
                    if issue != "not_found":
                        raise HTTPException(502, "高德地点详情暂不可用，原定位未改动。")
                    raise HTTPException(422, "该地点不在行程城市，或没有可用坐标，原定位未改动。")
            await asyncio.wait_for(enrich_routes(client, [day], day.transportation, only_stop=stop_index,
                                                 manual_poi=selected_poi), timeout=55)
    except asyncio.TimeoutError as exc:
        raise HTTPException(504, "高德查询超时，原行程未改动，请稍后重试。") from exc
    finally:
        _route_refresh_busy = False
    # Update only map-related data for this day. Never rerun the model or change its itinerary.
    days = list(days)
    body = dict(days[day_index], attractions=[a.model_dump(mode="json") for a in day.attractions],
                route_legs=[r.model_dump(mode="json") for r in day.route_legs])
    if day.hotel and isinstance(body.get("hotel"), dict):
        body["hotel"] = {**body["hotel"], "location": day.hotel.location.model_dump(mode="json") if day.hotel.location else None}
        body["hotel_status"] = day.hotel_status
    days[day_index] = body
    await _update_task_state(task_id, result={**original, "data": {**plan, "days": days}})
    return {"day": body}


class _TextEdit(BaseModel, extra="forbid"):
    before: str
    text: str


class _SpotTextEdit(_TextEdit):
    index: int = Field(ge=0)
    name: str
    address: str


class _TripTextPatch(BaseModel, extra="forbid"):
    notes: _TextEdit | None = None
    spots: list[_SpotTextEdit] = Field(default_factory=list, max_length=100)


@router.patch("/status/{task_id}/text/{day_index}", summary="仅保存旅行备注和景点说明")
async def update_trip_text(task_id: str, day_index: int, patch: _TripTextPatch, request: Request):
    enforce_owner(request,task_id)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task_id):
        raise HTTPException(404, "找不到这份行程。")
    task = _get_task(task_id)
    if not task or task.get("status") != "completed":
        raise HTTPException(404, "找不到已完成的行程。")
    if _route_refresh_busy:
        raise HTTPException(409, "地图正在核验，请稍后再保存文字。")
    original = _serialize_result(task.get("result")) or {}
    plan = original.get("data") or {}
    days = list(plan.get("days") or [])
    if not 0 <= day_index < len(days):
        raise HTTPException(404, "找不到这一天。")
    day = days[day_index]
    spots = list(day.get("attractions") or [])
    conflict = "行程文字或景点资料已变更。请从历史行程重新打开后编辑。"

    def checked(change, previous, limit):
        previous = previous or ""
        if change.before != previous:
            raise HTTPException(409, conflict)
        if len(change.text) > max(limit, len(previous)):
            raise HTTPException(422, "文字过长，请缩短后重新保存。")
        return change.text

    updates = {}
    if patch.notes is not None:
        updates["overall_suggestions"] = checked(patch.notes, plan.get("overall_suggestions"), 6000)
    seen = set()
    for change in patch.spots:
        if change.index in seen or not 0 <= change.index < len(spots):
            raise HTTPException(422, "景点序号无效。")
        seen.add(change.index)
        spot = spots[change.index]
        if spot.get("name") != change.name or (spot.get("address") or "") != change.address:
            raise HTTPException(409, conflict)
        spots[change.index] = {**spot, "description": checked(change, spot.get("description"), 3000)}
    if seen:
        days[day_index] = {**day, "attractions": spots}
        updates["days"] = days
    if not updates:
        return {"success": True}
    result = {**original, "data": {**plan, **updates}}
    try:
        _persist_task_state(task_id, {**task, "result": result}, strict=True)
    except OSError as exc:
        raise HTTPException(500, "保存失败，原行程未改动。") from exc
    task["result"] = result
    return {"success": True}


class AnchorUpdate(BaseModel):
    mode: Literal["hotel", "custom", "default"]
    hotel_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,40}$")
    start_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,40}$")
    end_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,40}$")
    same_city: bool = False
    expected: dict[int, list[list[str]]] = Field(default_factory=dict, max_length=30)


@router.put("/status/{task_id}/anchors/{day_index}", summary="补填酒店或修改行程起终点")
async def update_trip_anchors(task_id: str, day_index: int, change: AnchorUpdate, request: Request):
    global _route_refresh_busy
    enforce_owner(request,task_id)
    task = _get_task(task_id) if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task_id) else None
    if not task or task["status"] != "completed":
        raise HTTPException(404, "找不到已完成的行程。")
    original = _serialize_result(task.get("result")) or {}
    plan = original.get("data") or {}
    days = list(plan.get("days") or [])
    if not 0 <= day_index < len(days):
        raise HTTPException(404, "找不到这一天。")
    city = days[day_index].get("map_city") or days[day_index].get("city") or plan.get("city") or ""
    previous = {}
    for i, raw in enumerate(days):
        day_city = raw.get("map_city") or raw.get("city") or plan.get("city") or ""
        if i != day_index and not (change.same_city and same_city(city, day_city)):
            continue
        day = DayPlan.model_validate(raw)
        day.map_city = day_city
        fingerprints = [[spot.name, spot.address, spot.start_time or "", str(spot.visit_duration)] for spot in day.attractions]
        if change.expected.get(i) != fingerprints:
            raise HTTPException(409, "该天景点有未同步的编辑，请从历史行程打开保存的版本后再设置起终点。")
        previous[i] = day
    if not amap_key():
        raise HTTPException(422, "请先配置高德 Web 服务 Key。")
    if _route_refresh_busy:
        raise HTTPException(409, "已有路线正在更新，请稍后再试。")
    if change.mode == "hotel" and not change.hotel_id:
        raise HTTPException(422, "请从候选列表选定具体酒店。")
    saved_boundaries = {id(day): saved_leg_index(day) for day in previous.values()}
    _route_refresh_busy = True
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            saved_points = {}
            async def get_place(poi_id, hotel_only=False):
                if not poi_id:
                    return None
                if poi_id not in saved_points:
                    row, issue = await asyncio.wait_for(lookup_poi(client, poi_id, city, hotel=hotel_only), timeout=10)
                    if not row:
                        detail = "地点无法在行程城市核验，原行程未改动。" if issue == "not_found" else "高德暂不可用，原行程未改动。"
                        raise HTTPException(429 if issue == "rate_limited" else 422 if issue == "not_found" else 502, detail)
                    saved_points[poi_id] = row
                return saved_points[poi_id]

            if change.mode == "hotel":
                row = await get_place(change.hotel_id, True)
                hotel = Hotel(name=clean(row["name"]), address=clean(row.get("address")),
                              location=position(row["location"]), poi_id=change.hotel_id, source="manual",
                              type=clean(row.get("type")), avg_spend_cny=poi_average_spend(row), rating=poi_hotel_rating(row))
            else:
                hotel = None

            async def anchor(pid):
                row = await get_place(pid)
                return DayAnchor(poi_id=pid, name=clean(row["name"]), address=clean(row.get("address")),
                                 location=position(row["location"])) if row else None

            start = await anchor(change.start_id) if change.mode == "custom" else None
            end = await anchor(change.end_id) if change.mode == "custom" else None
            for day in previous.values():
                keep_arrival=bool(hotel and (day.arrival_onward or day.arrival_anchor_locked and day.start_anchor))
                day.custom_anchors = change.mode == "custom" or keep_arrival
                if not keep_arrival:
                    day.arrival_anchor_locked=False
                    if day.arrival_onward:
                        day.arrival_onward = day.arrival_period = day.arrival_time = None
                        day.arrival_buffer_minutes = 0
                        day.arrival_route_pending = False
                    day.start_anchor, day.end_anchor = start, end
                if hotel:
                    estimate = day.hotel.estimated_cost if day.hotel and day.hotel.poi_id == hotel.poi_id else 0
                    old=day.hotel
                    alternative=next((h for h in day.hotel_alternatives if h.poi_id==hotel.poi_id),None)
                    if alternative and alternative.source=="meituan":
                        # 切换已核对的美团候选仍保留其来源；原默认酒店进入备选。
                        hotel_row=alternative.model_copy(update={"name":hotel.name,"address":hotel.address,"location":hotel.location})
                        day.hotel=hotel_row
                        day.hotel_alternatives=([old] if old and old.poi_id and old.poi_id!=hotel.poi_id else []) + [
                            h for h in day.hotel_alternatives if h.poi_id not in {hotel.poi_id,old.poi_id if old else None}]
                        day.hotel_alternatives=day.hotel_alternatives[:2]
                    else:
                        day.hotel = hotel.model_copy(update={"estimated_cost": estimate})
                    if keep_arrival:
                        stay_anchor = DayAnchor(poi_id=hotel.poi_id,name=hotel.name,address=hotel.address,location=hotel.location)
                        day.end_anchor = stay_anchor
                        # 只填时间时起点随住宿更新；用户选定的真实抵达点不动。
                        if (day.arrival_onward == "hotel_first" and not day.arrival_anchor_locked
                                and not day.arrival_route_pending):
                            day.start_anchor = stay_anchor.model_copy()
                    day.hotel_status = "confirmed_location"
                    day.hotel_reason = None
            # A route-provider error must not discard a location verified above.
            try:
                await asyncio.wait_for(enrich_routes(client, list(previous.values()), "", boundary_only=True,
                                                      saved_boundaries=saved_boundaries), timeout=55)
            except asyncio.TimeoutError:
                for day in previous.values():
                    restore_boundary_placeholders(day, {**saved_boundaries[id(day)], **saved_leg_index(day)})
    except asyncio.TimeoutError as exc:
        raise HTTPException(504, "高德查询超时，原行程未改动。") from exc
    finally:
        _route_refresh_busy = False

    persisted_fields = {"custom_anchors", "arrival_anchor_locked", "start_anchor", "end_anchor", "hotel", "hotel_status", "hotel_alternatives",
                        "hotel_reason", "route_legs", "arrival_onward", "arrival_time", "arrival_period", "arrival_buffer_minutes",
                        "arrival_route_pending"}
    response_days = []
    for i, day in previous.items():
        days[i] = {**days[i], **day.model_dump(mode="json", include=persisted_fields)}
        response_days.append({"index": i, "day": days[i]})
    data = {**plan, "days": days}
    if isinstance(plan.get("budget"), dict):
        prior = plan["budget"]
        costs = sum((row.get("hotel") or {}).get("estimated_cost", 0) or 0 for row in days)
        data["budget"] = {**prior, "total_hotels": costs,
                          "total": sum(prior.get(field, 0) or 0 for field in
                                       ("total_attractions", "total_meals", "total_transportation",
                                        "total_inter_city_transport")) + costs}
    result = {**original, "data": data}
    try:
        _persist_task_state(task_id, {**task, "result": result}, strict=True)
    except OSError as exc:
        raise HTTPException(500, "保存失败，原行程未改动。") from exc
    task["result"] = result
    return {"days": response_days, "budget": data.get("budget")}



_edit_previews = {}
_edit_locks = [asyncio.Lock() for _ in range(32)]
_edit_rates = {}
def edit_fingerprint(result):
    return hashlib.sha256(json.dumps(result,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def editable(request, task_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task_id):
        raise HTTPException(404,"行程不存在")
    enforce_owner(request,task_id)
    task=_get_task(task_id)
    if not task or task.get("status")!="completed":
        raise HTTPException(404,"行程不存在")
    result=_serialize_result(task.get("result")) or {}
    if not task.get("request_payload") or not result.get("data"):
        raise HTTPException(422,"这份行程暂不支持结构编辑")
    return task,result

def check_edit_rate(request,task_id):
    who=request.state.club_user["id"] if club.ENABLED else (request.client.host if request.client else task_id)
    now=monotonic()
    for k in tuple(_edit_rates):
        if _edit_rates[k][-1] < now-60:
            del _edit_rates[k]
    seen=[t for t in _edit_rates.get(who,[]) if t>=now-60]
    if len(seen)>=12:
        raise HTTPException(429,"修改请求太频繁，请稍后再试")
    _edit_rates[who]=[*seen,now]

_weather_refresh_limit = asyncio.Semaphore(4)

@router.get("/capabilities/local-hotel-reference")
async def local_hotel_reference_capability(request: Request):
    """只让登录的本地管理员看到试用入口。"""
    actor=getattr(request.state,"club_user",None)
    return {"enabled":bool(club.ENABLED and actor and actor["role"]=="admin" and meituan_hotel.enabled(club.ORIGIN))}


@router.post("/status/{task_id}/hotel-reference/{day_index}")
async def saved_hotel_reference(task_id: str, day_index: int, request: Request):
    """按行程片区和日期查住宿，不写回原路书。"""
    if not (await local_hotel_reference_capability(request))["enabled"]:
        raise HTTPException(404,"未启用本地住宿参考。")
    if request.headers.get("origin")!=club.ORIGIN:
        raise HTTPException(403,"请从本地路书页面发起查询。")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",task_id):
        raise HTTPException(404,"找不到这份行程。")
    enforce_owner(request,task_id)
    task=_get_task(task_id)
    if not task or task.get("status")!="completed":
        raise HTTPException(404,"找不到这份行程。")
    data=(_serialize_result(task.get("result")) or {}).get("data") or {}
    days=[DayPlan.model_validate(d) for d in (data.get("days") or [])[:14]]
    if not 0<=day_index<len(days):
        raise HTTPException(404,"找不到这一天。")
    try:
        # 手动补查同样计入该行程，新请求才计数。
        with planning_meter.scope(task_id):
            return await meituan_hotel.hotel_reference(days,day_index,(task.get("request_payload") or {}).get("accommodation") or days[day_index].accommodation)
    except meituan_hotel.HotelReferenceError as exc:
        raise HTTPException(503,str(exc)) from exc
    except (ValueError,OSError):
        raise HTTPException(503,"暂时无法查询美团住宿，原行程没有变动。")


@router.get("/status/{task_id}/weather", summary="按行程日期刷新天气")
async def refresh_saved_weather(task_id: str, request: Request):
    """仅返回新的预报，不重跑规划、不消耗生成额度，也不覆盖历史路书。"""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task_id):
        raise HTTPException(404,"行程不存在")
    enforce_owner(request, task_id)
    task = _get_task(task_id)
    if not task or task.get("status") != "completed":
        raise HTTPException(404,"行程不存在")
    result = _serialize_result(task.get("result")) or {}
    check_edit_rate(request, task_id)
    days = [DayPlan.model_validate(d) for d in (result.get("data") or {}).get("days",[])[:14]]
    try:
        with planning_meter.scope(task_id):
            async with _weather_refresh_limit:
                async with httpx.AsyncClient(timeout=6) as client:
                    forecasts = await asyncio.wait_for(refresh_for_days(client, days), timeout=45)
    except TimeoutError:
        raise HTTPException(503, "天气服务响应较慢，请稍后刷新。")
    return {"weather_info": forecasts}


@router.get("/status/{task_id}/edit/{day_index}/candidates")
async def edit_candidates(task_id: str, day_index: int, index: int, request: Request):
    task,result=editable(request,task_id)
    check_edit_rate(request,task_id)
    days=result["data"].get("days",[])
    if not 0<=day_index<len(days) or not 0<=index<len(days[day_index].get("attractions",[])):
        raise HTTPException(404,"找不到景点")
    day=DayPlan.model_validate(days[day_index])
    with planning_meter.scope(task_id):
        async with httpx.AsyncClient(timeout=6) as client:
            return {"items":await alternatives(client,day,index,(task.get("edit_rejected") or {}).get(str(day_index),[]))}

@router.post("/status/{task_id}/edit/{day_index}/preview")
async def preview_edit(task_id: str, day_index: int, edit: Edit, request: Request):
    """生成短时有效的修改预览，绑定原行程指纹。"""
    task,result=editable(request,task_id)
    check_edit_rate(request,task_id)
    base=TripPlan.model_validate(result["data"])
    if base.revision!=edit.revision:
        raise HTTPException(409,"行程已有新版，请刷新后再修改")
    if not 0<=day_index<len(base.days):
        raise HTTPException(404,"找不到这一天")
    req=TripRequest.model_validate(task["request_payload"])
    rejected=(task.get("edit_rejected") or {}).get(str(day_index),[])
    original=base.days[day_index]
    timer=monotonic()
    token=agent_budget.set(RunBudget(caps={"amap":25,"model":0,"tavily":0}))
    try:
        with planning_meter.scope(task_id):
            try:
                async with httpx.AsyncClient(timeout=6) as client:
                    revised,deny=await asyncio.wait_for(create_preview(client,original,edit,req,rejected),35)
            except (ValueError,TimeoutError) as exc:
                planning_meter.agent_event("edit","edit_preview","failed",day=day_index+1)
                raise HTTPException(422,str(exc) or "查询超时，原行程未修改") from exc
            planning_meter.agent_event("edit","edit_preview","ok",day=day_index+1,elapsed_ms=(monotonic()-timer)*1000)
    finally:
        agent_budget.reset(token)
    base.days[day_index]=revised
    replace_budget(base)
    base.revision+=1
    base.can_undo_edit=True
    result2={**result,"data":base.model_dump(mode="json")}
    result2.pop("graph_data", None)
    now=monotonic()
    for key in tuple(_edit_previews):
        if _edit_previews[key][0]<=now:
            del _edit_previews[key]
    if len(_edit_previews)>=100:
        _edit_previews.pop(next(iter(_edit_previews)))
    ident=uuid.uuid4().hex
    _edit_previews[ident]=(now+420,task_id,edit_fingerprint(result),result2,day_index,deny)
    new_travel=sum(x.duration_s or 0 for x in revised.route_legs if x.status=="verified")
    old_travel=sum(x.duration_s or 0 for x in original.route_legs if x.status=="verified")
    comparable=bool(original.route_legs and revised.route_legs and all(
        x.status=="verified" or x.issue=="same_point" for x in [*original.route_legs,*revised.route_legs]))
    return {"token":ident,"day":revised,"minutes_change":round((new_travel-old_travel)/60) if comparable else None,
            "before":[p.name for p in original.attractions], "after":[p.name for p in revised.attractions]}

class EditCommit(BaseModel,extra="forbid"):
    token: str = Field(pattern=r"^[0-9a-f]{32}$")

@router.post("/status/{task_id}/edit/commit")
async def commit_edit(task_id: str, change: EditCommit, request: Request):
    """原行程仍匹配时提交，并保留一个可撤回版本。"""
    async with _edit_locks[hash(task_id)%len(_edit_locks)]:
        task,old=editable(request,task_id)
        pending=_edit_previews.get(change.token)
        if not pending or pending[0]<monotonic() or pending[1]!=task_id:
            raise HTTPException(409,"预览已过期，请重新试算")
        # 旧页面的预览不能覆盖另一个页面已经提交的修改。
        if _route_refresh_busy or pending[2]!=edit_fingerprint(old):
            raise HTTPException(409,"行程已有变化，请重新试算")
        _,_,_,result,index,deny=pending
        prior=task.get("edit_rejected") or {}
        updated={**task,"result":result,"edit_rejected":{**prior,str(index):deny},
                 "edit_history":{"previous":old,"rejected":prior,"expected":edit_fingerprint(result)}}
        _persist_task_state(task_id,updated,strict=True)
        task.update(updated)
        _edit_previews.pop(change.token,None)
        with planning_meter.scope(task_id):
            planning_meter.agent_event("edit","edit_commit","accepted",day=index+1)
        return result

@router.post("/status/{task_id}/edit/undo")
async def undo_edit(task_id: str, request: Request, revision: int = Query(ge=0)):
    """撤回最近一次结构修改，版本号仍保持递增。"""
    async with _edit_locks[hash(task_id)%len(_edit_locks)]:
        task,current=editable(request,task_id)
        history=task.get("edit_history")
        if (not history or revision!=current["data"].get("revision",0)
            or _route_refresh_busy or history["expected"]!=edit_fingerprint(current)):
            raise HTTPException(409,"当前版本不能撤回，请刷新行程")
        old=history["previous"]
        result={**old,"data":{**old["data"],"revision":revision+1,"can_undo_edit":False}}
        updated={**task,"result":result,"edit_rejected":history["rejected"],"edit_history":None}
        _persist_task_state(task_id,updated,strict=True)
        task.update(updated)
        return result

@router.get(
    "/health",
    summary="健康检查",
    description="检查旅行规划服务是否正常",
)
async def health_check():
    """健康检查。"""
    try:
        agent = get_trip_planner_agent(isolated=club.ENABLED)
        return {
            "status": "healthy",
            "service": "trip-planner",
            "agent_name": "OpenTrip LangGraph",
            "tools_count": 5,
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"服务不可用: {str(e)}")


_load_persisted_tasks()
