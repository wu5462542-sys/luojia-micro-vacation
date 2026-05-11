# 珞珈微游架构说明

## 1. 总览

当前系统采用“前端应用 + FastAPI 服务层 + LangGraph Agent + 高德工具”的分层结构。

```text
User
  -> Next.js Frontend
  -> FastAPI /api/plan
  -> LangGraph App
  -> Agent Node
  -> Amap Tools
  -> Structured TravelPlan
  -> Frontend Card Rendering
```

同时保留 Gradio 调试入口，用于快速验证 Agent 行为与工具轨迹。

## 2. 项目模块

### 2.1 `src/luojia_micro_vacation/config.py`

- 统一读取 `.env`
- 提供：
  - `AMAP_API_KEY`
  - `LLM_API_KEY`
  - `LLM_BASE_URL`
  - `LLM_MODEL`
  - 其他模型超参数

### 2.2 `src/luojia_micro_vacation/schemas/`

- `poi.py`
  - 定义 `POIDetail`
- `plan.py`
  - 定义 `TravelPlan`
  - 是图状态、结构化输出和接口映射的共同协议

### 2.3 `src/luojia_micro_vacation/tools/amap_tools.py`

- 封装高德地图工具
- 当前核心工具：
  - `search_poi`
  - `plan_walking_route`
- 特性：
  - 返回 JSON 字符串
  - POI 结果中带 `route_token`
  - 支持坐标直传
  - 带参数校验与地理围栏

### 2.4 `src/luojia_micro_vacation/graph/`

- `state.py`
  - 定义 `AgentState`
  - 当前核心字段：
    - `messages`
    - `final_plan`
    - `search_count`
- `nodes.py`
  - Agent 推理节点
  - 工具执行节点
  - `submit_final_plan` 收口工具
- `workflow.py`
  - 构建并编译 LangGraph
  - 导出全局可调用实例 `app`

### 2.5 `src/luojia_micro_vacation/api/server.py`

- 提供 FastAPI 服务层
- 当前职责：
  - 解析前端请求
  - 整理 `query / preferences / excluded_poi_names / regenerate_index`
  - 调用 `graph_app.invoke(...)`
  - 将 `final_plan` 转换为前端卡片结构

### 2.6 `src/luojia_micro_vacation/ui/app.py`

- Gradio 本地调试界面
- 调用 LangGraph
- 将 `final_plan` 渲染为 Markdown 时间轴

### 2.7 `fronted/`

- Next.js 前端验证项目
- 当前职责：
  - 输入自然语言需求
  - 管理偏好筛选状态
  - 请求 FastAPI
  - 渲染 itinerary 卡片
  - 支持“换一个”的真实再规划交互

## 3. 状态机设计

当前 LangGraph 为精简闭环：

```text
START -> agent -> tools -> agent -> ... -> END
```

关键点：

- `agent` 负责推理与决定是否调用工具
- `tools` 是自定义工具执行节点
- 一旦 `agent` 输出 `submit_final_plan`
  - 立即解析为 `final_plan`
  - 条件边直接进入 `END`

## 4. 请求链路

### 4.1 首次规划

1. 用户在 Next.js 前端输入 `query`
2. 用户可勾选偏好标签
3. 前端请求 `POST /api/plan`
4. FastAPI 将结构化偏好拼入 Agent 提示词
5. LangGraph 调用高德工具完成搜索和算路
6. Agent 调用 `submit_final_plan`
7. FastAPI 将 `final_plan` 映射为 `cards`
8. 前端渲染时间线卡片

### 4.2 “换一个”再规划

1. 用户点击某张卡片的“换一个”
2. 前端记录当前卡片的 `poiName`
3. 前端再次调用 `POST /api/plan`
4. 请求中携带：
   - 原始 `query`
   - 当前 `preferences`
   - `excluded_poi_names`
   - `regenerate_index`
5. 后端将这些约束注入提示词
6. Agent 重新规划并避开当前地点
7. 前端用新路线替换当前展示结果

## 5. 接口协议

### 5.1 请求体

```json
{
  "query": "我想在武大附近找个安静的咖啡馆看书",
  "preferences": ["预算 < 200", "安静", "武大周边"],
  "excluded_poi_names": ["某某咖啡馆"],
  "regenerate_index": 0
}
```

### 5.2 响应体

```json
{
  "success": true,
  "query": "我想在武大附近找个安静的咖啡馆看书",
  "preferences": ["预算 < 200", "安静", "武大周边"],
  "message": "规划完成",
  "cards": [
    {
      "id": 1,
      "time": "14:00",
      "title": "某咖啡馆",
      "description": "适合安静停留与看书",
      "poiName": "某咖啡馆",
      "costPerPerson": "约35元",
      "category": "cafe",
      "transportMode": "步行",
      "transitToNext": "步行"
    }
  ],
  "finalPlan": []
}
```

## 6. 程序级护栏

### 6.1 `route_token`

- `search_poi` 返回坐标 token
- 后续算路优先直接用坐标
- 减少重名地点误解析

### 6.2 Geofence

- 武大中心坐标：
  - `114.364514,30.536243`
- 超过约 `30km` 的地点直接判定为跑偏

### 6.3 Search Rate Limiter

- `search_count` 存在于图状态
- 达到上限后，`search_poi` 会被短路

### 6.4 Early Exit

- 一旦 Agent 调用 `submit_final_plan`
- 图立即结束，不再继续循环

### 6.5 Recursion Limit

- API / UI 调用时统一传：
  - `config={"recursion_limit": 15}`

## 7. 当前设计特点

- Tool Calling 已从“演示型字符串输出”升级为“结构化 JSON 输出”
- 前端偏好不再是装饰，而是进入正式协议
- 再规划交互已进入系统闭环
- 当前系统仍偏保守，推荐会更倾向武大周边近距离地点

## 8. 已知限制

- 目前仍以步行路线为主
- 校内 / 校外平衡尚未显式建模
- “换一个”目前是带排除条件的整条路线重规划，不是局部图优化
- POI rerank 仍较基础
