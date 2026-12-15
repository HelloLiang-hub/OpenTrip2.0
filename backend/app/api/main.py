"""FastAPI主应用"""

import sys
import os
from urllib.parse import urlsplit

# 强制 stdout/stderr 使用 UTF-8，防止非 UTF-8 控制台（如 cp932）输出中文时崩溃
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from ..club import store as club
from ..club.routes import router as club_router, validate_deployment
from ..config import get_settings, validate_config, print_config
from .routes import trip, poi, map as map_routes, chat, settings as settings_routes, memory_routes, departure, expenses

# 获取配置
settings = get_settings()

# 创建FastAPI应用
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="OpenTrip 旅行路书 API：旅行规划、地图与行程管理。",
    docs_url=None if club.ENABLED else "/docs",
    redoc_url=None if club.ENABLED else "/redoc",
    openapi_url=None if club.ENABLED else "/openapi.json"
)

@app.middleware("http")
async def intercept_proxy_path(request: Request, call_next):
    """
    解决云部署环境或前端代理会在路径前拼接一段动态 ID 的问题。
    例如自动将 /5985f5334705698/api/trip/plan 重写为后端的真实路径 /api/trip/plan
    """
    path = request.scope.get("path", "")
    if not club.ENABLED and "/api/" in path and not path.startswith("/api/"):
        api_index = path.find("/api/")
        request.scope["path"] = path[api_index:]
        
    return await call_next(request)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[club.ORIGIN] if club.ENABLED else settings.get_cors_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def club_access(request: Request, call_next):
    path = request.url.path.rstrip("/")
    if not club.ENABLED or not path.startswith("/api/"):
        return await call_next(request)
    from starlette.concurrency import run_in_threadpool
    if request.headers.get("host","").lower()!=urlsplit(club.ORIGIN).netloc.lower():
        return JSONResponse({"detail":"请使用配置的站点地址。"},status_code=400)
    if request.method not in {"GET","HEAD","OPTIONS"} and request.headers.get("origin") != club.ORIGIN:
        return JSONResponse({"detail":"请从站点页面发起请求。"},status_code=403)
    size = request.headers.get("content-length","0")
    if not size.isdecimal() or len(size)>9 or int(size)>512_000:
        return JSONResponse({"detail":"请求体过大。"},status_code=413)
    user = await run_in_threadpool(club.session,request.cookies.get(club.COOKIE))
    request.state.club_user = user
    public = {"/api/auth/session","/api/auth/login","/api/auth/register","/api/auth/logout"}
    if path not in public and not user:
        return JSONResponse({"detail":"请先登录。"},status_code=401,headers={"Cache-Control":"no-store"})
    if path.startswith("/api/admin/") or path == "/api/settings":
        if not user or user["role"]!="admin":
            return JSONResponse({"detail":"需要管理员权限。"},status_code=403,headers={"Cache-Control":"no-store"})
    if path.startswith("/api/memory/"):
        return JSONResponse({"detail":"亲友版未启用偏好记忆。"},status_code=404)
    if path.startswith("/api/poi/"):
        return JSONResponse({"detail":"亲友版不开放旧版检索接口。"},status_code=404)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


# 注册路由
app.include_router(club_router,prefix="/api")
app.include_router(trip.router, prefix="/api")
app.include_router(departure.router, prefix="/api")
app.include_router(expenses.router, prefix="/api")
app.include_router(poi.router, prefix="/api")
app.include_router(map_routes.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(settings_routes.router, prefix="/api")
app.include_router(memory_routes.router, prefix="/api")


@app.on_event("startup")
async def startup_event():
    """应用启动事件"""
    print("\n" + "="*60)
    print(f"🚀 {settings.app_name} v{settings.app_version}")
    print("="*60)
    
    if club.ENABLED:
        from ..club.secrets_file import cipher
        validate_deployment()
        cipher()
        club.initialize()
        club.fail_interrupted()
    else:
        print_config()
    
    # 验证配置
    try:
        validate_config()
        print("\n✅ 配置验证通过")
    except ValueError as e:
        print(f"\n❌ 配置验证失败:\n{e}")
        print("\n请检查环境变量配置；本地开发可通过 .env 提供，Docker 部署请通过容器环境变量提供")
        raise
    
    print("\n" + "="*60)
    if not club.ENABLED:
        print("📚 API文档: http://localhost:8000/docs")
        print("📖 ReDoc文档: http://localhost:8000/redoc")
    print("="*60 + "\n")


@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭事件"""
    print("\n" + "="*60)
    print("👋 应用正在关闭...")
    print("="*60 + "\n")


@app.get("/")
async def root():
    """根路径 - 生产环境返回前端页面，开发环境返回API信息"""
    # 检查前端构建产物是否存在（Docker 部署时会有）
    dist_index = Path(__file__).resolve().parent.parent.parent.parent / "frontend" / "dist" / "index.html"
    if dist_index.exists():
        return FileResponse(str(dist_index))
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "running",
        "docs": "/docs",
        "redoc": "/redoc"
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version
    }

# 挂载前端静态文件（生产环境 Docker 部署时）
_frontend_dist = Path(__file__).resolve().parent.parent.parent.parent / "frontend" / "dist"
if _frontend_dist.exists():
    # 挂载 assets 目录
    _assets_dir = _frontend_dist / "assets"
    if _assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")
    # SPA catch-all: 未匹配的前端路由一律返回 index.html
    _dist_root = _frontend_dist.resolve()

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        """SPA 前端路由 fallback"""
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")

        candidate = (_dist_root / full_path).resolve()
        if candidate.is_file() and candidate.is_relative_to(_dist_root):
            return FileResponse(str(candidate))
        return FileResponse(str(_dist_root / "index.html"))


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.api.main:app",
        host=settings.host,
        port=settings.port,
        reload=True
    )
