# 阶段 10 验收日志：自动建边与 LadybugDB 迁移

- 验收日期：2026-12-04
- DEMO 版本：0.3.0
- 验收范围：取消用户确认状态、AI 自动建边、节点/关系人工修改、
  SQLite 存储层移除、LadybugDB 真机部署
- 开发版：`192.168.117.88`
- 图数据库：`/root/weavemind-demo-data/weavemind.lbug`

## 业务调整

| 项目 | 调整结果 |
|---|---|
| 用户确认/拒绝 | 已移除 |
| 治理页面 | 已移除 |
| 自动建边 | 新输入经本地规则或外部模型判断后直接写入关系边 |
| 节点人工修改 | 支持类型、标题、摘要、正文、标签 |
| 关系人工修改 | 支持类型、置信度和说明 |
| 关系删除 | 支持删除边，保留两端节点 |
| 底层存储 | 全部结构化业务数据使用 LadybugDB 顶点和边 |

## 图模型

```text
Vertex
├── Source
├── Inspiration
├── Idea
├── Event
└── SyncSnapshot

Edge
├── produces  来源 → 知识节点
├── records   事件 → 被记录实体
└── similar / complementary / tension / evolves_to / ...
```

## 自动化验收

```text
端侧专项测试：7/7 passed
完整后端测试：31 passed，3 skipped
Ruff：All checks passed
JavaScript 语法：通过
LadybugDB 重启持久化：通过
节点人工修改：通过
关系人工修改：通过
关系人工删除：通过
图快照导出与完整性验证：通过
```

## 真机验收

```text
GET /api/health
database_type: LadybugDB
database: /root/weavemind-demo-data/weavemind.lbug
status: ok

自动建边
node: node_e9ec41dbe72f45c5bdc0
relations_created: 2

人工修改节点
title: 人工修改：图数据库自动建边

人工修改关系
relation_type: supports
confidence: 0.87

人工删除关系
deleted: true

最终图状态
nodes: 3
relations: 2
sources: 2
events: 6
```

摄像头回归仍然通过：

```text
mime_type: image/jpeg
width: 1280
height: 720
```

图快照：

```text
snapshot: weavemind-20261204T043202Z.wmsync
snapshot_size: 372198
node_count: 3
relation_count: 2
object_count: 8
verification: ok
plaintext_uploaded: false
```

资源检查：

```text
主进程 RSS：约 65 MB
设备可用内存：约 295 MB
活动数据目录：weavemind.lbug + weavemind.lbug.wal + objects/sync/tmp
旧 SQLite 测试库：已移动至 /root/weavemind-legacy-sqlite-backup
```

## 已知限制

- 当前使用统一 `Vertex/Edge` 属性表，尚未按 Source、Knowledge、Event、Task 拆分专用标签。
- 人工编辑暂无历史版本、撤销、节点合并和拆分。
- 前端尚未提供人工创建新关系的表单，API 已支持。
- 旧的 `backend/`、`frontend/` 和 `openclaw-bridge/` 是历史全栈代码，不是松果CAM DEMO
  的运行入口；设备部署只使用 `pineacam_demo/`。
