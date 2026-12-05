# 演示数据说明 / Demo Data Guide

> 数据集：`demo_dataset.json` · 版本：1.0 · 生成时间：2026-12-05
> 场景：个人知识管理——让系统主动发现想法之间的冲突与融合机会。
> Scenario: personal knowledge management that surfaces contradictions and fusion opportunities.

---

## 1. 这套数据包含什么 / What is included

| 实体 Entity | 数量 Count | 用途 Demo purpose |
|---|---:|---|
| 节点 Nodes | 12 | 6 类知识节点 + 3 个主题根节点；覆盖灵感、观点、思考、创意、资料与隐私约束 |
| 关系 Relations | 12 | 11 条 `active` 正式边 + 1 条已归档边；含 complementary / similar / supports / fusible / tension / derived_from / evolves_to / supersedes |
| 主题归属 Topic memberships | 10 | 主主题与次主题，最多 3 个主题/节点 |
| 来源 Sources | 5 | 文本、PDF、图片、语音、近重复文本（用于指纹去重演示） |
| 素材 Materials | 3 | 图片、音频、文档；含扫描状态与下载路径 |
| 任务 Tasks | 5 | succeeded / running / queued / failed / cancelled 五种状态，含 DAG 步骤 |
| 报告 Reports | 2 | 10 段式研究报告 + 融合方案；含引用与证据快照 ID |
| 事件 Events | 17 | 节点创建、关系通过门控、主题创建、生长抑制、任务失败、报告就绪 |
| 生长抑制 Suppressions | 4 | 低主题契合、近重复、超预算、矛盾惩罚过高 |
| 模型调用 Model invocations | 3 | 多模型一致率 0.86 / 0.71，以及本地降级调用 |
| 承诺 Commitments | 2 | 行动承诺、到期时间、提醒与回访记录 |
| QQ 消息 QQ messages | 6 | 文字捕获、快速回执、媒体等待标签、`::` 指令、Outbox 回传 |

所有 ID 以 `demo_` 开头，便于演示后识别与清理。关系分数由项目真实的 `relation_scorer` 计算，指纹由真实的 `fingerprint_service` 计算；不是随意填写的展示数字。
All IDs start with `demo_` for easy identification and cleanup. Relation scores and fingerprints are produced by the project's real scoring and fingerprint services, not hand-picked numbers.

---

## 2. 三种查看方式 / Three ways to view it

### 2.1 离线可视化（推荐用于路演）/ Offline viewer (recommended)

直接用浏览器打开 `index.html`。它内嵌完整数据，不需要后端、不需要网络，也不需要真实 QQ 或模型密钥。支持中文/英文切换、图谱搜索、节点与关系详情、任务/报告/事件/治理分栏。

Open `index.html` directly in a browser. The data is embedded, so no backend, network, QQ account or model key is required. It supports Chinese/English switching, graph search, node and relation details, and tabs for tasks, reports, events and governance.

### 2.2 JSON 数据文件 / Raw JSON

`demo_dataset.json` 可直接用于：
- 讲解 API 返回结构（字段与 `frontend/src/types.ts` 对齐）；
- 编写前端组件测试夹具；
- 生成截图或视频脚本中的“真实数据”画面。

Use it to explain API response shapes (fields align with `frontend/src/types.ts`), build frontend test fixtures, or capture realistic screenshots for a video script.

### 2.3 导入运行中的系统（可选）/ Optional API import

先按 `README.md` 启动 WeaveMind 并创建用户，然后执行：

```bash
DEMO_USERNAME=owner DEMO_PASSWORD='your-password' \
  PYTHONPATH=backend uv run python scripts/seed_demo_dataset.py
```

导入器通过公开 API 幂等写入：主题根节点、知识节点、关系、主题归属和承诺。重复执行不会创建重复节点。历史任务、报告、事件和 QQ 消息不会导入——它们是演示快照，直接导入会触发真实 Worker 或需要内部服务凭据。

The importer idempotently writes topic roots, nodes, relations, memberships and commitments via the public API. Re-running it will not create duplicates. Historical tasks, reports, events and QQ messages are demo snapshots only: importing them would trigger real workers or require internal-service credentials.

---

## 3. 六步演示脚本 / Six-step walkthrough

| 步骤 Step | 页面/位置 Where | 讲解要点 What to say |
|---|---|---|
| 1 | `#/graph` | 图谱是主页；搜索“知识管理”即时高亮；12 节点、12 关系稳定 ID |
| 2 | 点击关系 `demo_rel_006` | fusible 关系通过门控直接 active；展示关联度、置信度和分项分数 |
| 3 | `#/topics` | 三个 TopicRoot；节点最多 3 个主题；成员数与稳定性可观测 |
| 4 | `#/tasks` → `#/reports` | 五种任务状态；研究 DAG 五角色；报告可下载 Markdown / PDF |
| 5 | `#/quality` → `#/growth` | 4 条抑制候选；每日预算、冷却时间、深度边界 |
| 6 | 图谱页“展示演化过程” + QQ 消息表 | 事件驱动的演化回放；QQ 先回执任务号，Outbox 再回传报告 |

英文讲解词见 `demo_dataset.json` 中的 `walkthrough[].detail_en`。
English narration lines are in `walkthrough[].detail_en` inside the JSON file.

---

## 4. 数据与代码一致性 / Consistency with the code

- 节点字段覆盖 `NodeResponse`；关系字段覆盖 `RelationResponse`。
- Node fields cover `NodeResponse`; relation fields cover `RelationResponse`.
- 指纹包含 `content_hash`、`simhash64`、`fingerprint_version`、`embedding_model`。
- Fingerprints include `content_hash`, `simhash64`, `fingerprint_version` and `embedding_model`.
- 关系包含 `score_version=relation-score-v2`、`calibration_version=heuristic-v1`，以及语义/词法/主题/证据/图结构/模型置信/矛盾惩罚七项指标。
- Relations carry `score_version=relation-score-v2`, `calibration_version=heuristic-v1` and all seven component metrics.
- 所有 `active` 关系都真实通过 `relation_passes()`；未通过者只作为历史归档记录出现。
- Every `active` relation really passes `relation_passes()`; non-passing candidates appear only as historical/archived records.
- L3 节点 `demo_node_privacy` 用于演示隐私过滤；它不会被导入外部模型上下文。
- The L3 node `demo_node_privacy` demonstrates privacy filtering and is never sent to an external model context.

---

## 5. 重新生成 / Regenerate

```bash
PYTHONPATH=backend uv run python scripts/build_demo_dataset.py
```

脚本会覆盖 `demo_dataset.json`；离线查看器 `index.html` 内嵌了同一份数据，重新生成后如需同步，可重新运行构建脚本生成的嵌入步骤，或直接查看 JSON。
The script overwrites `demo_dataset.json`. The offline viewer embeds the same dataset; regenerate its embedded copy with the build step if you change the data.

---

*中英双语说明见上一级目录的 `用户说明-中英双语.md` / See `../用户说明-中英双语.md` for the bilingual user guide.*
