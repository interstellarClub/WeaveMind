# 阶段 5 验收日志：持久任务与 AI 工作流

- 验收日期：2026-12-03
- 验收范围：持久 Job、独立 Worker、租约恢复、任务事件、自建 Agent DAG、
  发散/深化/批判/融合、内部图谱命令、AI 工作台与任务中心
- 仓库策略：仅使用本地 Git；未配置远程仓库

## 验收结果

| 检查项 | 结果 |
|---|---|
| Job 结果字段迁移 | 通过，revision `e80d6b496c01` |
| 迁移 head → base → head | 通过 |
| Alembic schema 漂移检查 | 通过 |
| 任务创建 | 通过，HTTP 202 |
| 任务幂等键 | 通过，返回同一 Job |
| 任务列表与详情 | 通过 |
| 任务事件历史 | 通过 |
| 取消任务 | 通过 |
| 失败/取消任务重试 | 通过，回到 `queued` |
| Worker 领取任务 | 通过 |
| Worker 租约过期恢复 | 通过，过期任务重新入队 |
| Worker 不直接打开 LadybugDB | 通过，仅访问 SQLite Job 与内部 HTTP API |
| 内部服务凭据 | 通过，独立 `X-Internal-Token` |
| Agent DAG | 通过，Planner/Retriever/Thinkers/Synthesizer |
| 发散工作流 | 通过 |
| 深化工作流 | 通过 |
| 批判工作流 | 通过 |
| 融合工作流 | 通过 |
| DAG 步骤持久化 | 通过 |
| TaskEvent 持久化 | 通过 |
| 候选节点写回 | 通过，状态 `staged` |
| 候选关系写回 | 通过，状态 `quarantined` |
| 外部模型隐私边界 | 通过，L3 拒绝外发 |
| 外部模型未配置降级 | 通过，使用本地分析模型 |
| AI 工作台 | 通过，节点上下文与四类操作可用 |
| 任务中心 | 通过，显示 DAG 阶段与结果 |
| 跨进程 SSE 可见性 | 通过，Worker 事件经 SQLite 游标进入 API SSE |
| 真实 API + Worker 联调 | 通过 |
| 后端自动测试 | 通过，24 passed |
| Python 静态检查 | 通过 |
| React TypeScript 构建 | 通过 |

## 真实联调结果

创建任务：

```text
POST /api/v1/tasks -> 202
task_id: task_65d2a5d3b1dc4db78b1522df7c50c067
task_type: fusion
```

Worker 执行结果：

```json
{
  "status": "succeeded",
  "steps": [
    "Planner: completed",
    "Retriever: completed",
    "DivergentThinker: completed",
    "Critic: completed",
    "FusionDesigner: completed",
    "Synthesizer: completed"
  ],
  "candidate_count": 3,
  "model": "local-analytic"
}
```

任务事件序列包含：

```text
task.created
task.started
task.step.started / task.step.completed × 6
task.completed
```

候选节点与关系已进入治理队列，浏览器中任务中心显示完整 DAG 阶段。

## 已知限制

- 当前默认使用确定性的 `local-analytic` 模型，便于离线运行和回归测试。
  外部 OpenAI-compatible Provider 已实现接口与隐私拦截，但尚未使用真实密钥
  评估输出质量。
- 同一 DAG 波次当前在单个 Worker 会话内顺序落库，确保 SQLite 步骤状态可靠。
  无依赖 Agent 的独立执行/并行持久化可在后续吞吐优化中增强。
- 任务取消会阻止后续候选写入；正在进行的单个外部模型请求需等待当前步骤返回。

## 结论

阶段 5 通过。任务从同步请求中解耦，长流程具备持久状态、阶段事件、租约恢复、
独立 Worker 边界和可治理的候选写回能力。

