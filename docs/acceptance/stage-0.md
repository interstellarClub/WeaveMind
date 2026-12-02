# 阶段 0 验收日志：工程初始化与平台验证

- 验收日期：2026-12-03
- 验收范围：纯本地 Monorepo 工程骨架、FastAPI 启动、React 构建、LadybugDB
  平台能力与 OpenClaw 消息契约
- 仓库策略：仅使用本地 Git；不配置远程仓库、不推送

## 验收结果

| 检查项 | 结果 |
|---|---|
| GitHub 远程隔离 | 通过，本地仓库未配置 remote |
| Python 版本 | 通过，3.12.14 |
| Node.js / npm | 通过，24.18.0 / 11.16.0 |
| macOS 架构 | 通过，arm64 |
| LadybugDB 安装 | 通过，0.23.0 wheel |
| 数据库创建与重开 | 通过 |
| 同步查询 | 通过 |
| AsyncConnection 查询 | 通过 |
| 事务回滚 | 通过 |
| 同进程第二读写实例拦截 | 通过 |
| vector 扩展加载 | 通过 |
| fts 扩展加载 | 通过 |
| FastAPI 健康接口 | 通过，HTTP 200 |
| 后端自动测试 | 通过，2 passed |
| Python 静态检查 | 通过 |
| React 生产构建 | 通过 |
| 生产前端依赖安全审计 | 通过，0 vulnerabilities |

## 实际执行命令

```bash
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv sync --all-groups
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run python scripts/ladybug_probe.py
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run pytest
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run ruff check backend scripts
npm_config_cache=/private/tmp/weavemind-npm-cache npm install
npm run build
npm_config_cache=/private/tmp/weavemind-npm-cache npm audit --omit=dev
```

LadybugDB 探测输出摘要：

```json
{
  "status": "ok",
  "module_version": "0.23.0",
  "created": true,
  "reopened": true,
  "transaction_rollback": true,
  "single_writer_lock": true,
  "async_api": true,
  "extensions": {
    "vector": "loaded",
    "fts": "loaded"
  }
}
```

## 已知限制

- QQ/OpenClaw 尚未使用真实账号登录。本阶段使用 Pydantic 消息契约夹具验证边界；
  真实 QQ 私聊与媒体接收将在阶段 6 使用本地模拟器和有效凭证联调。
- 安装依赖时的 npm 全量开发依赖审计提示 3 个开发工具链漏洞；生产依赖
  `--omit=dev` 审计结果为 0，后续升级工具链时继续复查。
- FastAPI 测试环境出现 `TestClient` 关于未来 `httpx2` 迁移的弃用提示，
  不影响当前测试结果，后续升级 FastAPI 生态时处理。

## 结论

阶段 0 通过。目标平台具备继续建设持久图谱、异步 API、混合检索和本地
Worker 的技术条件。

