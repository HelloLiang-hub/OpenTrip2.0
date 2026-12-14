# OpenTrip 2.0（Agent 版）

这是 1.0 定版后的独立项目，不复用旧库、旧运行配置、个人账号或加密密钥。保留 1.0 页面结构与主要功能，规划运行时使用 LangGraph 和 OpenAI 兼容的工具调用接口。

## 启动

1. 把根目录的 .env.example 复制为 .env，配置模型、高德 REST 与 JS API、Tavily。模型端点需支持原生工具调用。
2. 单机：docker compose -f docker-compose.yaml up -d --build 。默认仅监听 http://127.0.0.1:7864 ，不要直接开放这个无账号模式。
3. 亲友版：准备一份只允许自己读取的新 Fernet 密钥文件，设置 OPENTRIP_CLUB_KEY_FILE。然后运行：
   docker compose -f docker-compose.yaml -f docker-compose.club.yaml up -d --build
   docker compose -f docker-compose.yaml -f docker-compose.club.yaml exec -it trip-planner sh -c 'cd /app/backend && python -m app.club.manage create-admin YOUR_USERNAME'
   默认仅监听 http://127.0.0.1:7865。管理后台 → 行程 → 调用明细，可查看 Agent 执行记录。

模型默认不继承系统代理；确需使用所在环境允许的代理时设置 OPENTRIP_LLM_TRUST_ENV=1。它不更改全局环境。模型、高德、搜索各有单任务调用限制，重排最多两轮。Docker 镜像在有 Docker 的环境下构建，开发用例可以直接跑 FastAPI 和 Vite 构建产物。

## 主要路径

- 生成：收集资料 → 草稿 → 路线验证 → 必要时只重排出问题的日期 → 保存。工具有地点解析、路线试算、酒店、周边和 Tavily 主题补查。模型不绑定密钥或通用命令。没有坐标就不画路径。
- 表单：可明确必去点、所属日、预约时间与不驾车；后续城市可填已知到站地点和时间。常见目的地区域支持行政城市映射（例如阿那亚→秦皇岛），未知项核验失败时展示待确认。
- 概览：换景点、上下调整、锁定、预览、保存、撤回。移动端与桌面共用组件。周边推荐仅供参考；选择美食偏好后，符合路线和时间要求的餐厅可加入行程。
- 任务：浏览器断线只恢复原任务，不重新生成。暂不支持服务重启后续跑，也不自动迁移 1.0 的历史与账号。
- 调用明细：保存接口成本字段、物理调用失败原因、Agent 节点、工具、缓存命中、核验问题和重排结果，不保存原始提示词及供应商内容。
- TT 代改、Deep Agents 深度规划和在线订票订房不属于首版。

## 可重复测试

- 后端：创建虚拟环境，安装 backend/requirements.txt 和 pytest、pytest-asyncio。项目根目录执行：
  PYTHONPATH=.:backend python -m pytest -q backend/tests --ignore=backend/tests/test_club.py
- 亲友版回归：test_club.py 会阻止对真实库运行。设置 OPENTRIP_TEST_ISOLATED=1、OPENTRIP_AUTH_ENABLED=true、OPENTRIP_ALLOW_LOCAL_HTTP=1、临时 OPENTRIP_CLUB_DATA、新的 OPENTRIP_SETTINGS_KEY_FILE 和准确的回环 OPENTRIP_ORIGIN 后再单独运行。
- 前端：cd frontend && npm ci && npm run build 。
- 浏览器：安装 Playwright 和 Chromium，或设置 OPENTRIP_CHROMIUM 指定可用的 Chromium。两个脚本使用同一个测试回环地址。先启动：
  OPENTRIP_TEST_ISOLATED=1 PYTHONPATH=.:backend:backend/tests python scripts/qa_cloud_server.py
  再运行 python scripts/qa_browser.py。测试服务只用临时数据库、测试账号和模拟供应商。
