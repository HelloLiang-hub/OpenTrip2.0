"""运行时配置 API 路由"""

from typing import Optional
from urllib.parse import urlsplit
from ...club import store as club

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ...config import get_runtime_settings, update_runtime_settings, get_settings as current_settings
from ...services.amap_service import reset_amap_service
from ...services.google_map_service import reset_google_map_service
from ...services.llm_service import reset_llm
from ...services.map_dispatcher import reset_google_geo_failure
from ...agents.trip_planner_agent import reset_trip_planner_agent

router = APIRouter(prefix="/settings", tags=["运行时配置"])


class RuntimeSettingsPayload(BaseModel):
    """前端设置页提交的运行时配置。"""

    vite_amap_web_key: Optional[str] = Field(default=None, description="高德 Web 服务 Key")
    vite_amap_web_js_key: Optional[str] = Field(default=None, description="高德 JS SDK Key")
    google_maps_api_key: Optional[str] = Field(default=None, description="Google Maps API Key")
    google_maps_proxy: Optional[str] = Field(default=None, description="Google Maps 代理地址")
    tavily_api_key: Optional[str] = Field(default=None, repr=False, description="Tavily API Key")
    xhs_cookie: Optional[str] = Field(default=None, description="小红书 Cookie")
    openai_api_key: Optional[str] = Field(default=None, description="LLM API Key")
    openai_base_url: Optional[str] = Field(default=None, description="LLM Base URL")
    openai_model: Optional[str] = Field(default=None, description="LLM 模型")


CLUB_FIELDS = {"vite_amap_web_key","vite_amap_web_js_key","tavily_api_key","openai_api_key","openai_base_url","openai_model"}
CLUB_PRIVATE = {"vite_amap_web_key","tavily_api_key","openai_api_key"}


def response_settings():
    values = get_runtime_settings()
    if not club.ENABLED:
        return values
    return {k: ("已配置" if values.get(k) else "") if k in CLUB_PRIVATE else values.get(k,"") for k in CLUB_FIELDS}


@router.get("/public")
async def public_map_settings():
    return {"success":True,"data":{"vite_amap_web_js_key":current_settings().vite_amap_web_js_key or ""}}


@router.get("")
async def get_settings():
    """获取当前运行时配置。"""
    return {
        "success": True,
        "message": "ok",
        "data": response_settings(),
    }


@router.put("")
async def save_settings(payload: RuntimeSettingsPayload, request: Request):
    """保存运行时配置并立即生效。"""
    updates = payload.model_dump(exclude_unset=True)
    if club.ENABLED:
        if set(updates) - CLUB_FIELDS:
            raise HTTPException(400,"此设置不支持在线修改。")
        if any(value is not None and len(value)>1024 for value in updates.values()):
            raise HTTPException(400,"配置值过长。")
        if raw := updates.get("openai_base_url"):
            u = urlsplit(raw)
            if u.scheme!="https" or not u.hostname or u.username or u.query or u.fragment:
                raise HTTPException(400,"模型地址必须是 HTTPS，且不能含凭据或查询参数。")
        with club.connection() as con:
            if con.execute("SELECT 1 FROM trips WHERE status='processing' LIMIT 1").fetchone():
                raise HTTPException(409,"还有规划任务在运行，请在完成后修改配置。")
    try:
        updated = update_runtime_settings(updates)

        # Tavily reads its effective key for each new plan; it has no cached client.
        if updates.keys() - {"tavily_api_key"}:
            reset_llm()
            reset_amap_service()
            reset_google_map_service()
            reset_google_geo_failure()
            reset_trip_planner_agent()

        if club.ENABLED:
            with club.connection(True) as con:
                club.audit(con,request.state.club_user["id"],"settings.update",",".join(sorted(updates)))
        return {
            "success": True,
            "message": "配置已保存并立即生效",
            "data": response_settings() if club.ENABLED else updated,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="保存配置失败，请检查服务的配置存储是否可写。") from e
