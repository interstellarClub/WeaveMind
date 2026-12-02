# 阶段 3 验收日志：Web 图谱工作台与实时事件

- 验收日期：2026-12-03
- 验收范围：React Web 工作台、Cytoscape 图谱画布、节点与关系编辑、
  治理审核、SSE 持久事件与断线游标
- 仓库策略：仅使用本地 Git；未配置远程仓库

## 验收结果

| 检查项 | 结果 |
|---|---|
| 用户范围事件表迁移 | 通过，revision `377c240efe2b` |
| 迁移 head → base → head | 通过 |
| Alembic schema 漂移检查 | 通过 |
| 事件持久化 | 通过，事件写入 `task_events` |
| SSE 事件流 | 通过，实际收到 `node.created` |
| SSE `Last-Event-ID` 游标模型 | 通过，支持 `after` 与事件 sequence |
| SSE 心跳 | 通过，超时不取消订阅队列 |
| Web 登录 | 通过 |
| 总览统计 | 通过，节点、关系与待审核数可见 |
| 节点索引与搜索 | 通过 |
| Cytoscape 图谱画布 | 通过，节点位置、可见性和缩放已验证 |
| 邻域深度 0-3 | 通过 |
| 候选节点/关系显示 | 通过，使用不同视觉状态 |
| 节点详情 | 通过 |
| 节点编辑与版本更新 | 通过 |
| 新建节点 | 通过，API 返回 201 |
| 新建候选关系 | 通过，API 返回 201 |
| 治理页面 | 通过，候选节点和关系可确认或拒绝 |
| Web 治理确认 | 通过，待审核数量实时减少 |
| 演化时间线 | 通过，来自持久事件 |
| 后端自动测试 | 通过，16 passed |
| Python 静态检查 | 通过 |
| React TypeScript 构建 | 通过 |
| 前端分包 | 通过，React/图谱/图标独立 chunk |

## 实际执行命令

```bash
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run pytest
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run ruff check backend scripts
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run alembic check
npm run build
```

真实联调结果：

```text
POST /api/v1/auth/login                    -> 200
GET  /api/v1/graph/overview                -> 200
GET  /api/v1/nodes                         -> 200
GET  /api/v1/graph/subgraph?depth=1        -> 200
GET  /api/v1/events/stream                 -> 200
POST /api/v1/nodes                         -> 201
SSE event                                  -> node.created, sequence 1
POST governance relation decision          -> 200
```

浏览器端已检查：

- 登录页正常渲染。
- 总览显示 3 个节点、1 条关系及待审核项。
- 图谱工作台显示节点索引、深度筛选、候选关系和节点详情。
- 图谱节点处于可见状态，缩放上限限制为 `1.55`，避免小图被过度放大。
- 选择有关系的节点后显示 2 个节点和 1 条候选关系。
- 治理中心确认候选关系后，待审核项实时减少。

## 已知限制

- AI 工作台、收件箱、任务中心和报告中心当前保留清晰占位页面，分别在后续
  阶段接入。
- 当前 SSE 使用进程内订阅队列与 SQLite 事件表；断线后可按游标恢复，
  但跨多 API 进程实时广播仍需专用消息总线，V2 再处理。
- 当前前端尚未加入浏览器级自动化 E2E 测试，已通过实际浏览器检查和 API
  集成测试覆盖主流程。

## 结论

阶段 3 通过。用户可以在 Web 工作台查看、创建、编辑和治理图谱，所有视觉
更新均有对应的持久化后端事件。

