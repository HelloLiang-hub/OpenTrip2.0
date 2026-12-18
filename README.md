<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/art/opentrip-wordmark-light.svg">
    <img src="frontend/public/art/opentrip-wordmark.svg" width="262" height="64" alt="OpenTrip">
  </picture>
</p>

<h1 align="center">OpenTrip 2.0</h1>
<p align="center"><strong>把预约、酒店和想去的地方，排成一份最丝滑的旅行路书。</strong></p>
<p align="center">
  <a href="LICENSE"><img alt="GPL-2.0-only" src="https://img.shields.io/badge/license-GPL--2.0--only-22577A"></a>
  <img alt="Vue 3" src="https://img.shields.io/badge/Vue-3-34866B">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-00796B">
  <img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-334155">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-1673B1">
</p>
<p align="center"><strong>简体中文</strong> · <a href="README_en.md">English</a> · <a href="https://120.26.5.224:7865/intro">产品介绍</a></p>
<p align="center"><a href="#移动端预览">移动端预览</a> · <a href="#核心功能">核心功能</a> · <a href="#快速开始">快速开始</a> · <a href="#规划流程">规划流程</a> · <a href="#项目结构">项目结构</a> · <a href="#常见问题">常见问题</a> · <a href="#参与开发">参与开发</a></p>

**OpenTrip 2.0 是一款可用 Docker 自托管的开源 AI 旅行规划助手。** 基于 LangGraph、FastAPI、Vue 3 和高德地图以及多个服务构建，智能体自主规划。

用户只需填写目的地、旅行日期、交通方式和个人偏好，即可生成包含景点、酒店、美食、交通及天气信息的个性化旅行路书。

OpenTrip 支持真实地图路线核验、行程冲突检测、局部行程重排、公共交通与打车方案比较，以及移动端行程管理。

## 移动端预览

| 规划旅程 | 每日路书 | 景点地图 |
| :---: | :---: | :---: |
| ![选择目的地、日期和交通方式](docs/screenshots/home.png) | ![青岛三日游的每日行程与地图入口](docs/screenshots/book.png) | ![青岛栈桥景区地图、酒店出发路线与地铁换乘详情](docs/screenshots/map.png) |

从规划青岛三日游到查看每日路书，再到查询酒店前往栈桥景区的公交路线。点击图片可查看大图。

## 核心功能

**下午两点约了博物馆，午饭还能绕去老城区吗？** OpenTrip 会核对上一站到餐厅、餐厅到博物馆两段交通。如果赶不上预约，Agent 会尝试重排当天行程，并标出仍需确认的路段。

| 场景 | OpenTrip 能做什么 |
| --- | --- |
| 安排多城行程 | 指定必去景点、预约时间、到站地点和已订酒店。换景点或调顺序时，先预览路线变化，再保存或撤回。 |
| 对照景点地图 | 按天查看景点顺序，点选地图编号切换站点，对照耗时、步行距离和换乘次数。未核验的路段会单独标注。 |
| 比较公交与打车 | 选择公共交通后，遇到公交不可用或打车更快的路段，系统会给出打车建议。有估价时可直接查看该段预算。 |
| 挑酒店和餐厅 | 根据景点分布和偏好推荐住宿片区和酒店。选择美食偏好后，顺路且时间合适的餐厅可加入行程。酒店推荐可自行跳转下单。 |
| 临时调整计划 | 查看景点攻略和逐日天气。预报覆盖出行日期时，规划会考虑雨雪对户外活动的影响，智能推荐室内或室外活动。 |
| 管理随行事项 | 勾选出发清单，逐笔记录交通、住宿和餐饮开销，查看总额与分类占比。 |

## 快速开始

准备好 Git 和带 Compose 插件的 Docker。以下命令适用于 macOS、Linux 或 WSL。

### 1. 获取源码

```bash
git clone https://github.com/HelloLiang-hub/OpenTrip2.0.git
cd OpenTrip2.0
cp -n .env.example .env
```

### 2. 配置服务

首次构建前，编辑项目根目录的 `.env`。字段示例见 [配置模板](.env.example)。

| 服务 | 配置项 | 用途 |
| --- | --- | --- |
| OpenAI 兼容模型 | `LLM_BASE_URL`、`LLM_MODEL_ID`、`LLM_API_KEY` | 选择支持原生工具调用的模型。 |
| 高德 Web 服务 | `VITE_AMAP_WEB_KEY` | 后端查询地点、路线和天气。 |
| 高德 Web 端 JS API | `VITE_AMAP_WEB_JS_KEY`、`VITE_AMAP_SECURITY_JS_CODE` | 浏览器渲染地图。请限制可用域名，修改后重新构建。 |
| Tavily | `TAVILY_API_KEY` | 检索公开网页上的旅行攻略。亲友版提交规划前必须配置。 |
| 和风天气（可选） | `QWEATHER_*` | 未配置时使用高德天气。 |
| 路书二维码（可选） | `VITE_OPENTRIP_PUBLIC_ORIGIN` | 填写公开站点，如 `https://travel.example.com`。默认使用当前站点，导出时链接到 `/intro`。两者均无合适的 HTTPS 地址时省略二维码。修改后需重新构建。 |

### 3. 启动单机版

```bash
docker compose up -d --build
docker compose ps
```

打开 [OpenTrip](http://127.0.0.1:7864) 或 [API 文档](http://127.0.0.1:7864/docs)。首次使用可以试试青岛三日游，指定栈桥为必去点，选择公共交通，生成后切到地图查看每段路线。

**单机版没有登录鉴权，请勿直接暴露到公网。** 需要独立账号、邀请码和管理后台时，请按[亲友版部署指南](README_AGENT.md#亲友版)配置独立密钥和数据卷，默认端口为 `7865`。

查看日志用 `docker compose logs -f trip-planner`，停止服务用 `docker compose down`。行程数据保存在 Docker 命名卷中。

## 规划流程

Vue 3 与 TypeScript 负责路书和地图交互。FastAPI 执行工具调用，通过 WebSocket 推送进度。LangGraph 控制路线核验与重排次数。

```mermaid
flowchart TD
    A[收集预约、偏好与地点资料] --> B[生成每日行程]
    B --> C[逐段核验交通和时间]
    C -->|有冲突且重排未满两轮| D[只调整受影响的日期]
    D --> C
    C -->|核验通过或达到上限| E[标注待确认项并保存路书]
```

浏览器断线后可重新连接原任务。服务重启会中断正在生成的行程。

## 项目结构

想跟踪一次行程生成，可以从 [前端请求](frontend/src/services/) 进入 [行程接口](backend/app/api/routes/trip.py)，再看 [规划 Agent](backend/app/agents/trip_planner_agent.py) 如何调用工具。

```text
OpenTrip2.0/
├── frontend/
│   ├── src/
│   │   ├── main.ts               Vue 应用入口
│   │   ├── views/                规划、路书、设置和管理页面
│   │   ├── components/           地图、路书导出等界面组件
│   │   ├── content/              路书排版、配图和交通文案
│   │   ├── services/             前端服务与接口调用
│   │   ├── styles/               共享样式和移动端适配
│   │   └── i18n/                 多语言资源
│   └── public/art/               品牌标识与旅行图片
├── backend/
│   ├── app/
│   │   ├── api/                  FastAPI 入口与路由
│   │   ├── agents/               LangGraph 行程规划流程
│   │   ├── services/             路线核验、行程编辑与外部服务
│   │   ├── models/               请求与行程数据结构
│   │   ├── memory/               用户偏好记忆
│   │   └── club/                 亲友版账号、权限与用量
│   └── tests/                    后端自动化测试
├── scripts/                      隔离测试服务和浏览器回归脚本
├── docs/                         截图、图片署名和地图说明
├── .env.example                  部署配置模板
├── Dockerfile                    构建前端并打包后端
├── docker-compose.yaml           单机版配置
└── docker-compose.club.yaml      亲友版覆盖配置
```

## 常见问题

### 部署与费用

**自托管后可以离线规划吗？** 默认配置仍需联网。应用和行程数据可以保存在自己的设备上，规划时会向所配置的模型、地图和搜索服务发送相关请求。各服务的免费额度和费用由供应商决定。

**可以接入自己的模型吗？** 可以。模型端点需兼容 OpenAI 接口并支持原生工具调用。按[配置模板](.env.example)填写 `LLM_BASE_URL`、`LLM_MODEL_ID` 和 `LLM_API_KEY`。

**能在手机上和家人一起用吗？** 手机浏览器可以直接打开可访问的部署地址，无需安装 App。需要独立账号和邀请码时，请使用[亲友版](README_AGENT.md#亲友版)。默认单机地址 `127.0.0.1` 只能从部署设备本机访问。

### 路线与住宿

**地图上的路线都核验过吗？** 请查看每一段的标记。缺少可靠的坐标或路线数据时，路书会提示待确认或未核验。出行当天以实时导航为准。

**选了公交，为什么有时会建议打车？** 如果某一段公交不可用，或打车能节省时间，系统会单独提示。只有该段已核验且有有效估价时才显示[出租车参考费用](frontend/src/content/routeModeText.ts)。

**酒店推荐会自动预订吗？** 不会。你可以填入已订酒店，或根据景点分布挑选住宿。默认部署通过高德查询酒店，美团酒店检索仅供本地内测。

## 参与开发

| 入口 | 适合从这里了解 |
| --- | --- |
| [规划 Agent](backend/app/agents/trip_planner_agent.py) | 工具调用、规划节点与路线核验 |
| [行程编辑服务](backend/app/services/itinerary_edits.py) | 修改行程时如何保留预约和必去点 |
| [路书页面](frontend/src/views/Result.vue) | 每日行程、地图和随行工具 |
| [开发与测试指南](README_AGENT.md) | 亲友版配置、后端测试、前端构建与浏览器回归 |

欢迎提交 Issue 和 Pull Request。报告路线问题时，请附上脱敏后的城市、交通方式、复现步骤和预期结果。请勿上传密钥、Cookie、真实订单或数据库。

## 开源协议

OpenTrip 源码采用 [GNU 通用公共许可证第 2 版](LICENSE)（`GPL-2.0-only`）。随附照片沿用各自的许可，详见[图片署名](docs/PHOTO-CREDITS.md)与[版权声明](NOTICE.md)。
