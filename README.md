# WeaveMind

WeaveMind 是一个以 FastAPI 为业务核心、LadybugDB 为持久图谱、React 为工作台、
OpenClaw/QQ 为轻量入口的个人灵感图谱与创新生产系统。

设计基线见 [项目设计书 v1.1](docs/项目设计书v1.1.md)。

## 本地开发

```bash
uv sync --all-groups
uv run alembic upgrade head
PYTHONPATH=backend uv run python scripts/create_user.py \
  --username owner --password 'replace-with-a-strong-password' --name 'Owner'
uv run uvicorn app.main:app --app-dir backend --reload
cd frontend && npm install && npm run dev
```

另开终端启动持久任务 Worker：

```bash
PYTHONPATH=backend uv run python -m app.worker.main
```

健康检查：

```bash
curl http://127.0.0.1:8000/health
```

## 验证

```bash
uv run pytest
uv run ruff check backend scripts
cd frontend && npm run build
```

每个阶段的验收结果记录在 `docs/acceptance/`。

本仓库当前只使用本地 Git，不配置远程仓库。


