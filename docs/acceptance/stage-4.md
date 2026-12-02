# 阶段 4 验收日志：多模态来源与关系发现

- 验收日期：2026-12-03
- 验收范围：Web 文字/文件来源、幂等记录、内容寻址存储、文本规范化、
  本地嵌入与混合召回、候选节点和关系生成、Web 收件箱
- 仓库策略：仅使用本地 Git；未配置远程仓库

## 验收结果

| 检查项 | 结果 |
|---|---|
| 来源元数据迁移 | 通过，revision `6e58d3cc5ab1` |
| 迁移 head → base → head | 通过 |
| Alembic schema 漂移检查 | 通过 |
| Web 文字提交 | 通过，HTTP 202 |
| Idempotency-Key | 通过，重复请求返回同一来源 |
| 来源列表与详情 | 通过 |
| 文档上传 | 通过 |
| 20 MB 上传限制 | 通过，超限返回 413 |
| SHA-256 内容寻址 | 通过，数据库仅保存对象引用 |
| 原始来源保留 | 通过 |
| IngestionRun 状态 | 通过，queued/running/completed/awaiting_processor |
| 文字规范化 | 通过，生成标题、摘要、正文和概念标签 |
| 本地哈希 Embedding | 通过，64 维并归一化 |
| 混合召回基线 | 通过，词法 + 本地向量 |
| 候选节点生成 | 通过，状态为 `staged` |
| 候选关系生成 | 通过，关系状态为 `quarantined` |
| 关系理由与证据引用 | 通过 |
| `similar` 关系 | 通过 |
| `complementary` 关系 | 通过 |
| `tension` 关系 | 通过 |
| Web 收件箱 | 通过，文字和文件录入界面可用 |
| 真实 UI 摄入 | 通过，提交后节点进入图谱 |
| 真实 UI 关系发现 | 通过，一次摄入生成 3 条候选关系 |
| SSE 联动 | 通过，节点与关系事件实时出现 |
| 后端自动测试 | 通过，20 passed |
| Python 静态检查 | 通过 |
| React TypeScript 构建 | 通过 |

## 实际执行命令

```bash
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run pytest
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run ruff check backend scripts
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run alembic check
npm run build
```

真实本地联调结果：

```text
GET  /api/v1/sources                    -> 200
POST /api/v1/sources                    -> 202
来源节点                                 -> staged, version 1
候选关系                                 -> 3 条 quarantined
SSE sequence 3-6                        -> node.created / relation.created
```

浏览器验收：

- 收件箱可提交普通文字并选择隐私等级。
- 提交后显示来源接收成功，清空输入区并刷新最近摄入。
- 图谱节点索引从 3 增至 4。
- 新节点详情显示 `staged`、来源 ID 和 3 条候选关系。
- 候选关系分别识别为 `tension` 与 `similar`。
- 演化时间线显示新节点和关系发现事件。

## 已知限制

- 当前关系发现是确定性的离线基线，不等同于经过评估的模型效果。后续可在
  相同接口后替换为云端/本地模型 Provider，并加入人工标注评估集。
- 图片、语音和视频当前完成安全保存与来源记录；未配置 OCR/ASR/视觉 Provider
  时明确标记 `awaiting_processor`，不会伪造理解结果。
- 文字摄入使用 FastAPI BackgroundTasks 作为过渡；阶段 5 将切换为持久
  Job + 独立 Worker，以支持重启恢复、租约和失败重试。

## 结论

阶段 4 通过。输入内容能够安全留档、形成可追溯候选知识，并通过真实关系候选、
治理队列和 Web 实时界面形成闭环。

