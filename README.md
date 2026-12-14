<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/art/opentrip-wordmark-light.svg">
    <img src="frontend/public/art/opentrip-wordmark.svg" width="262" height="64" alt="OpenTrip">
  </picture>
</p>

<h1 align="center">OpenTrip 2.0</h1>
<p align="center"><strong>Agent 版 · 私有开发中</strong><br>把预约和酒店定下来，让 Agent 核对沿途交通。想换一站，先看路线怎么变。</p>
<p align="center"><strong>简体中文</strong> · <a href="README_en.md">English</a></p>
<p align="center"><a href="#核心体验">核心体验</a> &nbsp;·&nbsp; <a href="#快速开始">快速开始</a> &nbsp;·&nbsp; <a href="#技术架构">技术架构</a> &nbsp;·&nbsp; <a href="#开发说明">开发说明</a></p>

## 核心体验

上午约了博物馆，中午想去吃一家老店，下午还要赶车。OpenTrip 会核对前后两段交通，判断这顿饭能否排进日程。时间太紧时，Agent 会尝试调整当天安排，保留已确定的预约。

| 功能 | 能做什么 |
| --- | --- |
| 行程概览 | 指定必去景点、日期、到站时间和已订酒店。在景点卡片上换一站或调整顺序，先预览再保存，也能撤回。 |
| 景点地图 | 对比耗时、步行距离和换乘次数。公交太绕时可单独建议某段打车，未核验的路段会明确标注。 |
| 住宿与美食 | 按景点分布选择住宿片区。偏好美食时，优先寻找顺路的特色餐厅，时间合适才排入日程。 |
| 攻略与天气 | 给出游览顺序和时间有限时的取舍建议。预报覆盖对应城市和日期时，可根据雨雪优先考虑室内活动。 |

## 快速开始

准备好有私库访问权限的 Git 和 Docker Compose。

```bash
git clone https://github.com/wangliangjava/OpenTrip2.0.git
cd OpenTrip2.0
cp -n .env.example .env
```

构建前，编辑项目根目录的 `.env`。

| 服务 | 配置项 |
| --- | --- |
| 支持原生工具调用的 OpenAI 兼容模型 | `LLM_BASE_URL`、`LLM_MODEL_ID`、`LLM_API_KEY` |
| 高德 Web 服务 | `VITE_AMAP_WEB_KEY` |
| 高德浏览器地图 | `VITE_AMAP_WEB_JS_KEY`、`VITE_AMAP_SECURITY_JS_CODE` |
| 攻略检索与天气 | `TAVILY_API_KEY`，按需填写和风天气 `QWEATHER_*` 配置 |

```bash
docker compose up -d --build
```

打开 [OpenTrip](http://127.0.0.1:7864) 或 [API 文档](http://127.0.0.1:7864/docs)。单机版没有账号鉴权，请仅在本机访问。浏览器地图配置会随前端打包，请限制允许访问的域名，修改后重新构建。

## 技术架构

Vue 3 与 TypeScript 负责行程和地图交互。FastAPI 提供页面、任务查询和 WebSocket 进度推送，并负责校验与保存。[LangGraph 规划引擎](backend/app/agents/trip_planner_agent.py) 按以下流程工作。

```mermaid
flowchart LR
    A[收集资料] --> B[生成草稿] --> C[核验路线]
    C -->|发现冲突| D[局部重排]
    D -->|最多两轮| C
    C --> E[标记未解决问题并保存]
```

模型决定何时请求工具，后端执行调用并控制单次规划的调用次数。[局部编辑服务](backend/app/services/itinerary_edits.py) 保护必去点和预约时间。亲友版使用独立的 SQLite 数据卷和 Fernet 密钥。

## 开发说明

- 亲友版默认使用 7865 端口。启动、管理员创建与隔离测试见[开发指南](README_AGENT.md)。与 1.0 分开管理密钥、账号和数据。
- 凭证、Cookie、数据库和本地服务配置请勿提交。美团酒店检索仅供本地内测，推荐和切换住宿不会自动下单。
- **后续计划**　探索用 Deep Agents 处理复杂行程，并尝试并行查询酒店与试算路线。
