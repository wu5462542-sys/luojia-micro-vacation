# 珞珈微游 AI 规划师

基于 `LangGraph + Tool Calling + 高德地图 API + FastAPI + Next.js + Gradio` 的周末微度假规划原型，面向武汉大学及周边学生场景，把自然语言需求转成可执行的结构化路线。

## 当前能力

- 解析自然语言需求，如“安静看书”“情侣约会”“预算 50 内”
- 调用高德地图实时搜索周边 POI
- 根据用户意图和距离，在步行 / 骑行 / 公交之间选择合适路线
- 输出结构化 `TravelPlan`
- 通过 FastAPI 向前端提供统一接口
- 支持 Next.js 前端本地联调
- 支持“偏好筛选”和“换一个”的真实再规划
- 支持 Gradio 调试页观察 Agent 行为

## 多交通方式升级

当前版本已经从“默认全步行”升级为“多交通方式路线规划”：

- 新增高德真实工具：
  - `plan_walking_route`
  - `plan_cycling_route`
  - `plan_transit_route`
- Agent 会优先读取用户明确偏好：
  - “步行 / 散步 / 走走” -> 优先步行
  - “骑车 / 骑行” -> 优先骑行
  - “公交 / 地铁” -> 优先公交
- 如果用户没有明确指定，则按估计距离选择：
  - 20 分钟内优先步行
  - 20~40 分钟优先骑行
  - 40 分钟以上优先公交
- 算路优先使用 `search_poi` 返回的 `route_token`，避免店名重解析导致跑偏
- 前端卡片会展示真实交通方式，API 也会返回对应的交通字段

## 技术栈

- Python 3.11
- LangChain / LangGraph
- FastAPI
- Gradio
- Next.js
- 高德 Web Service API
- OpenAI Compatible Chat Completions API

## 项目结构

```text
weekend/
├─ .env
├─ main.py
├─ run_api.py
├─ start_all.ps1
├─ requirements.txt
├─ README.md
├─ docs/
│  ├─ PRD_v1.1.md
│  └─ architecture.md
├─ fronted/
│  ├─ app/
│  ├─ components/
│  ├─ package.json
│  └─ next.config.mjs
└─ src/
   └─ luojia_micro_vacation/
      ├─ api/
      │  └─ server.py
      ├─ config.py
      ├─ graph/
      │  ├─ nodes.py
      │  ├─ state.py
      │  └─ workflow.py
      ├─ schemas/
      │  ├─ plan.py
      │  └─ poi.py
      ├─ tools/
      │  ├─ __init__.py
      │  └─ amap_tools.py
      └─ ui/
         └─ app.py
```

## 环境要求

- Windows
- Python 3.11
- Node.js 24+
- 高德 Web Service API Key
- 一个兼容 OpenAI Chat Completions 的模型接口

## `.env` 配置

```env
AMAP_API_KEY=your_amap_key
LLM_API_KEY=your_llm_key
LLM_BASE_URL=https://your-openai-compatible-endpoint/v1
LLM_MODEL=gpt-5.4(high)
LLM_TEMPERATURE=0.2
LLM_TIMEOUT=60
LLM_MAX_RETRIES=2
```

## 安装后端依赖

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

如果本地使用代理：

```powershell
$env:HTTP_PROXY='http://127.0.0.1:17891'
$env:HTTPS_PROXY='http://127.0.0.1:17891'
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 安装前端依赖

```powershell
cd fronted
npm install
```

## 启动方式

### 方式 1：一键启动前后端

仓库根目录下运行：

```powershell
.\start_all.ps1
```

如果希望启动后自动打开浏览器：

```powershell
.\start_all.ps1 -OpenBrowser
```

### 方式 2：分别启动

启动 FastAPI：

```powershell
.\.venv\Scripts\python.exe run_api.py
```

默认地址：

```text
http://127.0.0.1:8000
```

健康检查：

```text
http://127.0.0.1:8000/health
```

启动 Next.js 前端：

```powershell
cd fronted
npm run dev
```

默认地址：

```text
http://127.0.0.1:3000
```

### 方式 3：启动 Gradio 调试页

仓库根目录下运行：

```powershell
.\.venv\Scripts\python.exe main.py
```

默认地址：

```text
http://127.0.0.1:7860
```

## API

### `GET /health`

返回服务健康状态。

### `POST /api/plan`

请求体示例：

```json
{
  "query": "我想在武大附近找个安静的咖啡馆看书，预算 50 内，最好步行",
  "preferences": ["预算 < 200", "安静", "武大周边"],
  "excluded_poi_names": [],
  "regenerate_index": null
}
```

主要用途：

- 首次规划
- 带偏好规划
- “换一个”再规划

返回体中的 `cards` 会尽量贴合前端展示需求，包含：

- `time`
- `title`
- `description`
- `poiName`
- `costPerPerson`
- `category`
- `transportMode`
- `transportModeCode`
- `transitToNext`
- `transitToNextCode`

## 当前架构要点

- `search_poi` 返回 JSON 字符串，而不是拼接文本
- 每个 POI 都带 `route_token`
- 路线工具支持步行 / 骑行 / 公交三种真实高德算路
- 算路前带地理围栏，避免跑偏到武汉大学 30km 以外
- 图状态中有 `search_count`，限制过度搜索
- 一旦模型调用 `submit_final_plan`，图谱立即收口
- API 和 UI 调用都带 `recursion_limit=15`

## 已知限制

- 默认推荐仍然偏保守，容易偏武大近场
- 公交规划依赖高德返回策略，少数近距离场景可能仍会给出较慢公交解
- 当前交通选择是“单次主决策”，不是全局最优搜索
- “换一个”是带排除条件的整条路线再规划，不是严格单卡局部最优替换

## 推荐开发顺序

1. 先用 Gradio 调试 Agent、工具和日志
2. 再用 FastAPI 固化接口协议
3. 最后用 Next.js 验证真实前后端交互
