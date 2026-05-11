# 珞珈微游 AI 规划师

基于 `LangGraph + Tool Calling + 高德地图 API + FastAPI + Next.js + Gradio` 的周末微度假规划原型，面向武汉大学及周边学生场景，把自然语言需求转成可执行的结构化路线。

## 当前能力

- 解析自然语言需求，如“安静看书”“情侣约会”“预算 80 内”
- 调用高德地图搜索周边 POI
- 调用高德步行路线规划
- 输出结构化 `TravelPlan`
- 通过 FastAPI 向前端提供统一接口
- 支持 Next.js 前端本地联调
- 支持偏好筛选正式入参
- 支持“换一个”的真实再规划
- 支持 Gradio 调试模式查看 Agent 行为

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

如果你本地有代理：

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

### 1. 启动 FastAPI

仓库根目录下：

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

### 2. 启动 Next.js 前端

```powershell
cd fronted
npm run dev
```

默认地址：

```text
http://127.0.0.1:3000
```

### 3. 启动 Gradio 调试版

仓库根目录下：

```powershell
.\.venv\Scripts\python.exe main.py
```

默认地址：

```text
http://127.0.0.1:7860
```

## 当前接口

### `GET /health`

返回服务健康状态。

### `POST /api/plan`

请求体示例：

```json
{
  "query": "我想在武大附近找个安静的咖啡馆看书，预算 50 内",
  "preferences": ["预算 < 200", "安静", "武大周边"],
  "excluded_poi_names": [],
  "regenerate_index": null
}
```

用途：

- 首次规划
- 带偏好规划
- “换一个”再规划

## 当前架构要点

- `search_poi` 返回 JSON 字符串，而不是拼接文本
- 每个 POI 都带 `route_token`
- `plan_walking_route` 带地理围栏
- 图状态中有 `search_count`
- 一旦模型调用 `submit_final_plan`，图谱立即结束
- API 和 UI 调用都带 `recursion_limit=15`

## 已知限制

- 默认推荐偏保守，容易偏武大近场
- 当前算路以步行为主
- 校内 / 校外平衡尚未显式建模
- “换一个”是带排除条件的整条路线重规划，不是严格单卡局部最优替换

## 推荐的开发顺序

1. 先用 Gradio 调通 Agent、工具和日志
2. 再用 FastAPI 固化接口协议
3. 最后用 Next.js 验证真实前后端交互
