"""验证传到兼容接口的 JSON，不产生外网调用。"""
import json

import httpx
from openai import OpenAI

from backend.app.services.llm_service import DirectOpenAILLM


def test_deepseek_disables_thinking_for_tools_json_and_text():
    requests = []
    messages = [{"role": "user", "content": "返回 JSON"}]
    tools = [{"type": "function", "function": {"name": "locate", "parameters": {"type": "object"}}}]

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        common = {"id": "test", "created": 1, "model": body["model"]}
        if body.get("stream"):
            delta = {"index": 0, "finish_reason": None, "delta": {"content": "测试文本"}}
            frame = json.dumps({**common, "object": "chat.completion.chunk", "choices": [delta]})
            return httpx.Response(200, text=f"data: {frame}\n\ndata: [DONE]\n\n",
                                  headers={"Content-Type": "text/event-stream"})
        return httpx.Response(200, json={**common, "object": "chat.completion",
                                          "choices": [{"index": 0, "finish_reason": "stop",
                                                       "message": {"role": "assistant", "content": '{"days":[]}'}}]})

    client = OpenAI(api_key="not-a-real-key", base_url="https://api.example.test/v1",
                    http_client=httpx.Client(transport=httpx.MockTransport(respond)))
    model = DirectOpenAILLM.__new__(DirectOpenAILLM)
    model._client = client
    model.model = "deepseek-flash"
    with client:
        model.agent_turn(messages, tools)
        assert model.agent_turn(messages, [])["content"] == '{"days":[]}'
        assert model.invoke(messages, stream=False) == '{"days":[]}'
        assert model.invoke(messages) == "测试文本"
        model.invoke(messages, model="other-compatible-model", stream=False)
        model.model = "other-compatible-model"
        model.agent_turn(messages, tools)
        model.invoke(messages, model="deepseek-v4-pro", stream=False)

    assert len(requests) == 7
    for i in (0, 1, 2, 3, 6):
        assert requests[i]["thinking"] == {"type": "disabled"}
    assert "thinking" not in requests[4] and "thinking" not in requests[5]
    assert requests[0]["tools"] == tools and requests[0]["tool_choice"] == "auto"
    assert "tools" not in requests[1] and requests[1]["response_format"] == {"type": "json_object"}
    assert requests[1]["max_tokens"] == 16384 and requests[3]["stream"] is True
