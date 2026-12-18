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
<p align="center"><a href="#移动端预览">移动端预览</a> · <a href="#核心功能">核心功能</a> · <a href="#快速开始">快速开始</a> · <a href="#规划流程">技术方案</a> · <a href="#项目结构">项目结构</a> · <a href="#常见问题">常见问题</a> · <a href="#参与开发">参与开发</a></p>

**OpenTrip 2.0 是一个会查路线、算时间、改行程的开源 AI 旅行助手。** 给它目的地、日期、交通偏好和不能改的预约，它会把景点、住宿、美食与天气放进一份可编辑的移动端路书。支持 Docker 自托管。

**订房前试算酒店往返** · **公交太绕时比较打车** · **预约赶不上时局部重排**

基于 LangGraph、FastAPI、Vue 3 和高德地图构建。可接入支持原生工具调用的 OpenAI 兼容模型。另提供[美团酒店推荐（本地试用）](#美团酒店推荐)。

## 移动端预览

| 规划旅程 | 每日路书 | 景点地图 |
| :---: | :---: | :---: |
| ![选择目的地、日期和交通方式](docs/screenshots/home.png) | ![青岛三日游的每日行程与地图入口](docs/screenshots/book.png) | ![青岛栈桥景区地图、酒店出发路线与地铁换乘详情](docs/screenshots/map.png) |

从规划青岛三日游到查看每日路书，再到查询酒店前往栈桥景区的公交路线。点击图片可查看大图。

## 核心功能

### 两个景点相隔 48 分钟，为什么全天要开近两小时？

在一份万宁三日自驾路书里，第三天只有东山岭和神州半岛灯塔两个景点。从石梅湾的酒店出发，再回到酒店，时间表就变了。

| 酒店 → 东山岭 | 东山岭 → 神州半岛灯塔 | 灯塔 → 酒店 | 预计总车程 |
| :---: | :---: | :---: | :---: |
| 37 分钟 | 48 分钟 | 28 分钟 | **1 小时 53 分钟** |

光是酒店往返就占了 **65 分钟**。OpenTrip 把住宿点纳入每天的路线，按站展示时间和距离。订房前，你就能判断住在海边值不值得多开这一段路。以上为该次规划估算，不含停车和游览时间。

### 美团酒店推荐

**想知道住哪家更顺路？** 默认部署使用高德查询酒店。启用美团本地试用后，路书还会展示美团候选酒店的档次、评分、参考价和预订入口。

1. **按偏好选酒店。** 根据住宿片区、入住日期和档次偏好检索候选，保留已订或手动设置的酒店。
2. **用高德试算路线。** 选取有可靠定位的代表日，同时评估最多 3 家候选。常规游览日计算「酒店 → 首站」和「末站 → 酒店」，再结合住宿偏好、路程耗时和评分排序。
3. **看清路线再决定。** 可切换备选酒店查看路线变化，也可以跳转到美团自行下单。选择住宿不会自动预订。

> 美团检索仅供本机运行的亲友版管理员试用，需要[额外配置](docker-compose.meituan-local.yaml)和本地凭据。试算基于选定日期，预订前请核对分店、地址及实时价格。

### 行程有变，哪些安排可以保留？

| 你关心的事 | OpenTrip 怎么处理 |
| --- | --- |
| 下午两点的博物馆已经约好 | 锁定必去点与预约时间，核对前后交通。发现冲突时尝试重排当天，保留仍需确认的提示。 |
| 公交要绕一个多小时 | 按段比较出租车和公交。达到省时门槛时建议打车，公交无法核验时可提供备选，有有效估价时显示参考费用。 |
| 想在两站之间吃顿当地菜 | 选择美食偏好后，结合公开攻略、地点和时间筛选餐厅，顺路且排得下才加入行程。 |
| 周末预报有雨 | 预报覆盖旅行日期时，规划会考虑室内外活动的取舍。景点卡片还会提示游览顺序和时间紧时的取舍。 |
| 途中想换下一站 | 在地图上按天切换、点选站点查看步行和换乘。换景点或调顺序前可预览路线，保存后可撤回上次修改。 |
| 多城出行，想少切几个应用 | 填写各城市的到站地点和时间，在同一份路书里查天气、勾选待办、记录开销，还能导出长图分享。 |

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

**模型提出方案，地图提供证据，程序决定是否采纳。** [LangGraph 规划引擎](backend/app/agents/trip_planner_agent.py)把一次规划拆成五个节点。模型通过原生工具调用请求查地点、试算路线或补查攻略。FastAPI 校验工具名、参数和行程范围后执行请求，并通过 WebSocket 向 Vue 3 前端推送进度。

### Agent 如何决定下一步查什么？

假设你约了下午两点的博物馆，想在附近吃午饭。Agent 可以按需调用五种工具，拿到结果后再决定下一步。一次可能的规划过程如下。

| 要解决的问题 | 工具 | 结果如何影响行程 |
| --- | --- | --- |
| 同名博物馆，约的是哪一家？ | `resolve_location` | 先匹配高德地图上的具体地点，再计算交通。 |
| 入馆前需要准备什么？ | `lookup_guides` | 一次补查开放时间与预约规则。没查到规则时保留待确认状态。 |
| 午饭在哪儿吃？ | `search_nearby` | 从附近的真实餐厅中挑选候选，自驾时也可查停车场。 |
| 吃完还能准时入馆吗？ | `compare_routes` | 分别试算上一站到餐厅、餐厅到博物馆的路程和步行距离。 |
| 次日还想逛这一带，住哪儿？ | `find_hotels` | 围绕已定位的景点查找附近酒店，供后续路线试算。 |

### 从草稿到路书

```mermaid
flowchart TD
    A["prepare · 整理约束与资料"] --> B["draft · 生成每日草稿"]
    B --> C["verify · 匹配酒店并逐段核验"]
    C --> D{"还有未尝试的冲突日期且重排未满两轮？"}
    D -->|是| E["repair · 重排一天并重新核验"]
    E --> F{"满足锁定条件且评分更优？"}
    F -->|是| G["替换当天计划"]
    F -->|否| H["保留原计划"]
    G --> D
    H --> D
    D -->|否| I["finish · 标出待确认项并保存"]
```

### 技术亮点

**1. 重排有验收标准。** 假设新方案声称能省 20 分钟，却有一段路没查到。直接比较总时长，就会奖励缺失数据。为避免这个问题，`score()` 按顺序比较未定位景点、未核验路段、时间冲突、步行限制与距离，最后才比较总耗时。锁定的景点及预约时间不能被改动。候选方案重新核验后，只有严格优于原方案才会生效。

**2. 交通建议有明确门槛。** 允许驾车备选时，[交通决策逻辑](backend/app/services/stay_routing.py)会为公交无法核验的路段尝试驾车备选。对已核验的慢公交，进入比较的门槛是 60 分钟。预留 5 分钟叫车时间后，仍需至少省下 25 分钟，且节省比例达到 30%。例如公交 80 分钟、驾车 45 分钟，扣掉缓冲后能省 30 分钟，达到建议门槛。

**3. 多个工具共享调用预算。** [单次规划预算](backend/app/services/agent_budget.py)通过 `ContextVar` 隔离任务，默认上限为 9 次模型调用、12 次 Tavily 检索和 85 次高德请求。工具试算阶段为后续核验预留 12 次高德额度。同一任务内相同的高德查询共享一个异步任务，失败后移除缓存，允许重试。

**4. 酒店检索可以降级。** [美团酒店服务](backend/app/services/meituan_hotel.py)将门店评分、价格和预订链接保留在原始门店上，用高德返回的地点标识和坐标计算路线。候选并发试算，按地点标识去重。检索超时、不可用或没有合适结果时，回到默认住宿推荐流程。

**5. 预览和保存分开执行。** [行程编辑接口](backend/app/api/routes/trip.py)为预览签发 7 分钟有效的令牌。保存时在锁内核对原行程指纹，若另一页面已提交变更，就返回 `409` 要求重新试算，避免覆盖新版本。成功后保留上一版供撤回。

亲友版管理员可在「行程 → 调用明细」查看工具调用、缓存命中和重排结果。浏览器断线后可以重新连接原任务，服务重启会中断尚未完成的规划。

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

**选了公交，为什么有时会建议打车？** 如果某一段公交无法核验，或打车达到省时门槛，系统会单独提示。只有该段已核验且有有效估价时才显示[出租车参考费用](frontend/src/content/routeModeText.ts)。

**酒店推荐会自动预订吗？** 不会。你可以填入已订酒店，或根据景点分布挑选住宿。使用[美团酒店推荐](#美团酒店推荐)时，可跳转至美团核对并下单。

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
