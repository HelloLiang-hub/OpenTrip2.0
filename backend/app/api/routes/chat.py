"""AI 行程问答路由"""

from fastapi import APIRouter, HTTPException, Request
from ...club import store as club
from ...models.schemas import TripChatRequest, TripChatResponse
from ...services.chat_service import chat_with_trip_context

router = APIRouter(prefix="/chat", tags=["AI问答"])


@router.post(
    "/ask",
    response_model=TripChatResponse,
    summary="行程智能问答",
    description="根据当前旅行计划上下文,回答用户关于行程的问题"
)
async def ask_about_trip(request: TripChatRequest, http: Request):
    """
    AI 行程问答

    Args:
        request: 包含用户提问、旅行计划上下文和历史对话

    Returns:
        AI 回复
    """
    plan = request.trip_plan
    if club.ENABLED:
        user = http.state.club_user
        if not request.plan_id or not club.owns(request.plan_id,user["id"]):
            raise HTTPException(404,"找不到这份行程。")
        saved = club.read_task(request.plan_id)
        plan = ((saved or {}).get("result") or {}).get("data")
        if not plan:
            raise HTTPException(404,"找不到行程正文。")
        if len(request.message)>1200 or len(request.history or [])>24 or any(
           len(m.content)>4000 or m.role not in {"user","assistant"} for m in (request.history or [])):
            raise HTTPException(400,"对话内容过长或格式无效。")
        with club.connection(True) as con:
            if not club.take_usage(con,user["id"],"chat",30):
                raise HTTPException(429,"今天的 TT 对话额度已用完。")
    try:

        # 将 history 转换为 dict 列表
        history = [{"role": m.role, "content": m.content} for m in (request.history or [])]

        reply = await chat_with_trip_context(
            message=request.message,
            trip_plan_dict=plan,
            history=history,
        )



        return TripChatResponse(
            success=True,
            reply=reply,
        )

    except Exception as e:
        if not club.ENABLED:
            print(f"❌ 行程问答失败: {e}")
            import traceback
            traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail="TT 暂时不可用，请稍后再试。" if club.ENABLED else f"AI问答服务异常: {str(e)}"
        )
