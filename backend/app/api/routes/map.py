"""地图服务API路由"""

import asyncio
import httpx

from fastapi import APIRouter, HTTPException, Query
from typing import Literal, Optional
from ...models.schemas import (
    POISearchRequest,
    Location,
    POISearchResponse,
    RouteRequest,
    RouteInfo,
    RouteResponse,
    WeatherResponse
)
from ...services.amap_service import get_amap_service
from ...services import place_tools
from ...services.destination_cities import CityDirectoryUnavailable, search_cities

router = APIRouter(prefix="/map", tags=["地图服务"])




@router.get("/cities", summary="搜索国内行程城市")
async def destination_city_search(q: str = Query(..., min_length=1, max_length=30)):
    """只提供可选城市，不返回任意 POI 或行政省份。"""
    query = q.strip()
    if not query:
        return []
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            choices = await search_cities(client, query)
        return [choice.public() for choice in choices]
    except CityDirectoryUnavailable:
        raise HTTPException(503, "暂时无法查询城市，请稍后重试。") from None


@router.get(
    "/poi",
    response_model=POISearchResponse,
    summary="搜索POI",
    description="根据关键词搜索POI(兴趣点)"
)
async def search_poi(
    keywords: str = Query(..., description="搜索关键词", example="故宫"),
    city: str = Query(..., description="城市", example="北京"),
    citylimit: bool = Query(True, description="是否限制在城市范围内")
):
    """
    搜索POI
    
    Args:
        keywords: 搜索关键词
        city: 城市
        citylimit: 是否限制在城市范围内
        
    Returns:
        POI搜索结果
    """
    try:
        # 获取服务实例
        service = await asyncio.to_thread(get_amap_service)
        
        # 搜索POI
        pois = await asyncio.to_thread(service.search_poi, keywords, city, citylimit)
        
        return POISearchResponse(
            success=bool(pois),
            message="POI搜索成功" if pois else "未获取到 POI 数据",
            data=pois
        )
        
    except Exception as e:
        print(f"❌ POI搜索失败: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"POI搜索失败: {str(e)}"
        )


@router.get(
    "/weather",
    response_model=WeatherResponse,
    summary="查询天气",
    description="查询指定城市的天气信息"
)
async def get_weather(
    city: str = Query(..., description="城市名称", example="北京")
):
    """
    查询天气
    
    Args:
        city: 城市名称
        
    Returns:
        天气信息
    """
    try:
        # 获取服务实例
        service = await asyncio.to_thread(get_amap_service)
        
        # 查询天气
        weather_info = await asyncio.to_thread(service.get_weather, city)
        
        return WeatherResponse(
            success=bool(weather_info),
            message="天气查询成功" if weather_info else "未获取到天气数据",
            data=weather_info
        )
        
    except Exception as e:
        print(f"❌ 天气查询失败: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"天气查询失败: {str(e)}"
        )


@router.post(
    "/route",
    response_model=RouteResponse,
    summary="规划路线",
    description="规划两点之间的路线"
)
async def plan_route(request: RouteRequest):
    """
    规划路线
    
    Args:
        request: 路线规划请求
        
    Returns:
        路线信息
    """
    try:
        # 获取服务实例
        service = await asyncio.to_thread(get_amap_service)
        
        # 规划路线
        route_info = await asyncio.to_thread(
            service.plan_route,
            origin_address=request.origin_address,
            destination_address=request.destination_address,
            origin_city=request.origin_city,
            destination_city=request.destination_city,
            route_type=request.route_type
        )

        if not route_info:
            return RouteResponse(
                success=False,
                message="未能获取路线数据",
                data=None,
            )
        
        return RouteResponse(
            success=True,
            message="路线规划成功",
            data=RouteInfo(
                distance=float(route_info.get("distance", 0)),
                duration=int(route_info.get("duration", 0)),
                route_type=request.route_type,
                description=str(route_info.get("distance_text") or route_info.get("description") or ""),
            )
        )
        
    except Exception as e:
        print(f"❌ 路线规划失败: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"路线规划失败: {str(e)}"
        )


@router.get(
    "/health",
    summary="健康检查",
    description="检查地图服务是否正常"
)
async def health_check():
    """健康检查"""
    try:
        # 检查服务是否可用
        service = await asyncio.to_thread(get_amap_service)
        
        return {
            "status": "healthy",
            "service": "map-service",
            "provider": "amap-rest"
        }
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"服务不可用: {str(e)}"
        )


def place_error(issue):
    if issue in {"missing_key", "key_rejected"}:
        raise HTTPException(422, "请检查运行配置中的高德 Web 服务 Key。")
    if issue == "rate_limited":
        raise HTTPException(429, "高德搜索限流或额度不足，请稍后再试。")
    if issue:
        raise HTTPException(502, "高德暂未返回结果，请稍后再试。")


@router.get("/places/suggest", summary="按城市联想酒店或景点")
async def suggest_map_places(city: str = Query(min_length=1, max_length=60),
                             q: str = Query(min_length=2, max_length=80), hotel: bool = False,
                             arrival: bool = False, city_adcode: str | None = Query(default=None,pattern=r"^[0-9]{6}$")):
    async with httpx.AsyncClient(timeout=5.0) as client:
        items, issue = await (place_tools.suggestions(client, city.strip(), q.strip(), hotel,
                                                      arrival=True, city_adcode=city_adcode) if arrival
                              else place_tools.suggestions(client, city.strip(), q.strip(), hotel))
    place_error(issue)
    return {"items": items}


@router.get("/places/nearby", summary="查询站点步行范围内的交通、停车和餐饮")
async def nearby_map_places(kind: Literal["transit", "parking", "food"],
                             city: str = Query(min_length=1, max_length=60),
                             longitude: float = Query(ge=-180, le=180),
                             latitude: float = Query(ge=-90, le=90)):
    if not (longitude or latitude):
        raise HTTPException(422, "该站点暂未定位。")
    async with httpx.AsyncClient(timeout=5.0) as client:
        items, issue = await place_tools.nearby(client, city.strip(),
                                               Location(longitude=longitude, latitude=latitude), kind)
    place_error(issue)
    return {"items": items}
