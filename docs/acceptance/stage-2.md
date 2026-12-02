# 阶段 2 验收日志：图谱与治理核心

- 验收日期：2026-12-03
- 验收范围：LadybugDB Schema、单写 GraphService、节点与关系版本化 CRUD、
  子图查询、合并/拆分、治理状态机和候选审核 API
- 仓库策略：仅使用本地 Git；未配置远程仓库

## 验收结果

| 检查项 | 结果 |
|---|---|
| LadybugDB Schema 初始化 | 通过 |
| 图数据库关闭后重开 | 通过，节点仍可读取 |
| 应用级单写锁 | 通过，所有写命令经 GraphService 串行执行 |
| 事务边界 | 通过，同一写事务固定使用一个连接 |
| 创建节点 | 通过，HTTP 201 |
| 节点乐观版本控制 | 通过，过期版本返回 HTTP 409 |
| 创建候选关系 | 通过，默认状态 `quarantined` |
| 节点/关系详情 | 通过 |
| 局部子图 | 通过，中心节点深度 0-3 |
| 图谱概览 | 通过，统计节点与待审核项 |
| 治理确认 | 通过，候选关系晋升为 `promoted` |
| 归档 | 通过，保留节点并更新版本 |
| 合并节点 | 通过，保留重复来源并归档重复节点 |
| 拆分节点 | 通过，新节点以 `derived_from` 关系连接原节点 |
| SQLite 节点版本 | 通过 |
| SQLite 关系版本 | 通过 |
| 审计记录 | 通过 |
| 图库实际文件验收 | 通过，真实 API 创建 2 节点与 1 关系 |
| 后端自动测试 | 通过，14 passed |
| Python 静态检查 | 通过 |

## 实际执行命令

```bash
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run pytest
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run ruff check backend scripts
```

真实本地 API 流程：

```text
POST /api/v1/nodes                         -> 201
POST /api/v1/nodes                         -> 201
POST /api/v1/relations                     -> 201
GET  /api/v1/graph/subgraph?depth=1        -> 200
```

子图结果摘要：

```json
{
  "nodes": 2,
  "relations": 1,
  "relation_status": "quarantined",
  "depth": 1
}
```

## 已知限制

- 当前 HTTP 层使用一个统一 `KnowledgeNode` 物理表，通过 `type` 保存五种核心
  语义类型；该实现保留完整语义字段，若后续类型专属查询性能成为瓶颈再拆表。
- LadybugDB 与 SQLite 无法共享同一个原生事务。图谱写入成功但业务版本提交
  失败时，需要后续补偿任务处理；当前错误不会返回成功。
- 子图查询当前使用有界逐层邻域读取，适合 MVP 局部图；超大图社区折叠将在
  前端大图性能阶段继续优化。

## 结论

阶段 2 通过。持久图谱、真实版本历史、候选治理、局部子图与合并拆分能力已经
形成可测试闭环。

