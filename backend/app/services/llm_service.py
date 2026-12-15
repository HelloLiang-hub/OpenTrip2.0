"""LLM服务模块"""

import os
from contextvars import ContextVar

import httpx
from openai import OpenAI
from ..config import get_settings
from ..club import planning_meter

# 全局LLM实例
_llm_instance = None
_requested_model: ContextVar[str | None] = ContextVar("requested_planning_model", default=None)


def _record_request(request):
    request.extensions["ot_planning_model"] = _requested_model.get()
    planning_meter.model_request(request)


def _apply_deepseek_non_thinking(params):
    """OpenTrip 的 DeepSeek 请求统一关闭思考，不影响其他模型。"""
    if params["model"].strip().lower().startswith("deepseek"):
        # OpenAI SDK 将 extra_body 合并到实际请求的 JSON。
        params["extra_body"] = {"thinking": {"type": "disabled"}}


class DirectOpenAILLM:
    """轻量 LLM 适配器，保留 OpenAI 兼容接口及调用计量。"""

    def __init__(self, model: str, api_key: str, base_url: str, timeout: int):
        self.provider = "openai-compatible"
        self.model = model
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        trust_env = os.getenv("OPENTRIP_LLM_TRUST_ENV", "0") == "1"
        self._client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout,
            http_client=httpx.Client(
                timeout=self.timeout,
                trust_env=trust_env,
                transport=None if trust_env else planning_meter.ModelTransport(trust_env=False),
                event_hooks={"request": [_record_request], "response": [planning_meter.model_response]},
            ),
            default_headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
        )

    def invoke(self, messages, **kwargs):
        """文本调用接口，默认使用流式输出并拼接为纯文本。"""
        token = _requested_model.set(kwargs.get("model", self.model))
        try:
            return self._invoke(messages, **kwargs)
        finally:
            _requested_model.reset(token)

    def _invoke(self, messages, **kwargs):
        stream = kwargs.pop("stream", True)
        # 允许调用方为单次请求覆盖超时（行程规划阶段会传入
        # TRIP_PLANNER_TIMEOUT，需要比 LLM_TIMEOUT 更长）。未提供时沿用
        # 客户端级的 LLM_TIMEOUT，因此不改变既有调用方的行为。
        request_timeout = kwargs.pop("timeout", None)
        client = (
            self._client.with_options(timeout=request_timeout)
            if request_timeout is not None
            else self._client
        )
        request_kwargs = {
            "model": kwargs.get("model", self.model),
            "messages": messages,
            "temperature": kwargs.get("temperature", 0.7),
            "max_tokens": kwargs.get("max_tokens"),
            "top_p": kwargs.get("top_p"),
            "stop": kwargs.get("stop"),
        }

        _apply_deepseek_non_thinking(request_kwargs)

        if kwargs.get("response_format") is not None:
            request_kwargs["response_format"] = kwargs["response_format"]

        if kwargs.get("tools") is not None:
            request_kwargs["tools"] = kwargs["tools"]
        if kwargs.get("tool_choice") is not None:
            request_kwargs["tool_choice"] = kwargs["tool_choice"]

        if stream:
            request_kwargs["stream"] = True
            stream_resp = client.chat.completions.create(**request_kwargs)
            content_parts = []
            usage = None
            for chunk in stream_resp:
                usage = getattr(chunk, "usage", None) or usage
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                piece = getattr(delta, "content", None)
                if piece:
                    content_parts.append(piece)
            planning_meter.model_usage(request_kwargs["model"], usage)
            return "".join(content_parts)

        response = client.chat.completions.create(**request_kwargs)
        planning_meter.model_usage(request_kwargs["model"], getattr(response, "usage", None))
        choice = response.choices[0]
        content = getattr(choice.message, "content", None) or ""
        return content

    def agent_turn(self, messages, tools, timeout=55, max_tokens=None):
        """Return native structured tool calls, never parse tool commands from text."""
        token = _requested_model.set(self.model)
        try:
            params = {"model": self.model, "messages": messages, "stream": False}
            _apply_deepseek_non_thinking(params)
            if tools:
                params.update(tools=tools, tool_choice="auto")
            elif self.model.strip().lower().startswith("deepseek"):
                # 最终只输出 JSON；给足两日及多日路书的输出预算。
                params.update(response_format={"type":"json_object"}, max_tokens=16384)
            if max_tokens is not None:
                params["max_tokens"]=max_tokens
            response = self._client.with_options(timeout=timeout, max_retries=0).chat.completions.create(**params)
            planning_meter.model_usage(self.model, response.usage)
            message = response.choices[0].message.model_dump(exclude_none=True)
            # 部分推理模型要求工具回合保留此字段；仅用于本轮协议，不写日志或数据库。
            return {key: message[key] for key in ("role", "content", "tool_calls", "reasoning_content") if key in message}
        finally:
            _requested_model.reset(token)

    def __call__(self, messages, **kwargs):
        return self.invoke(messages, **kwargs)


def get_llm() -> DirectOpenAILLM:
    """
    获取LLM实例(单例模式)
    
    Returns:
        模型客户端实例
    """
    global _llm_instance
    
    if _llm_instance is None:
        settings = get_settings()

        api_key = (
            settings.openai_api_key
            or os.getenv("LLM_API_KEY")
            or os.getenv("OPENAI_API_KEY")
            or ""
        )
        base_url = (
            settings.openai_base_url
            or os.getenv("LLM_BASE_URL")
            or os.getenv("OPENAI_BASE_URL")
            or "https://api.openai.com/v1"
        )
        model = (
            settings.openai_model
            or os.getenv("LLM_MODEL_ID")
            or os.getenv("OPENAI_MODEL")
            or "gpt-4"
        )
        timeout = int(os.getenv("LLM_TIMEOUT", "60"))

        _llm_instance = DirectOpenAILLM(
            model=model,
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
        )
        
        print(f"✅ LLM服务初始化成功")
        print(f"   提供商: {_llm_instance.provider}")
        print(f"   模型: {_llm_instance.model}")
    
    return _llm_instance


def reset_llm():
    """重置LLM实例(用于测试或重新配置)"""
    global _llm_instance
    _llm_instance = None

