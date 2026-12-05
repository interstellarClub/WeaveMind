# WeaveMind

WeaveMind 是一个以 FastAPI 为业务核心、以 LadybugDB 持久化知识图谱、
以 React 提供完整工作台，并通过 OpenClaw 官方 QQ 通道接入 QQ 的个人
灵感图谱与创新生产系统。

最新目标架构见[项目设计书 v1.2](docs/项目设计书v1.2.md)。当前代码已接入
统一节点指纹、自动正式关系、关系评分、主题根节点、受控自动生长和新的关系
质量评估；SQLite 业务仓储向纯 LadybugDB 的全量迁移仍在进行。v1.1 保留为
Web/OpenClaw-QQ 双入口和本地部署的历史基线。松果CAM 端侧方案已停止推进，
相关实验代码只保留在 `legacy/pineacam/`，不属于测试、构建或运行入口。

## 架构边界

- Web 与 QQ 是两个入口，共用同一套用户、来源、图谱、任务和治理数据。
- FastAPI 是唯一业务后端；所有节点、关系、任务、报告和权限操作都经过
  FastAPI。
- OpenClaw 只承担 QQ 登录、消息收发和媒体通道；官方 QQ Bot 插件负责连接
  QQ 平台，本项目的受限 Bridge 负责在 OpenClaw 与 FastAPI 之间转换消息。
- LadybugDB 保存知识节点和关系，SQLite 保存用户、任务、消息、治理、报告与
  Outbox 等业务元数据。
- Worker 只通过 FastAPI 内部接口提交图谱变更，不直接打开 LadybugDB。
- SQLite、LadybugDB、对象文件和报告都位于运行 WeaveMind 的用户电脑上。
  系统不把业务数据库放到云端，也不允许 OpenClaw 直接访问数据库。

```text
QQ <-> OpenClaw + official QQ plugin <-> FastAPI bridge
                                           |
Web browser <-------------------------- FastAPI
                                           |
                         +-----------------+-----------------+
                         |                 |                 |
                      SQLite          LadybugDB         local objects
                    business DB        graph DB          and reports
                                           ^
                                           |
                                     Python Worker
                              (internal API only; no DB file access)
```

## 本地启动

要求 Python 3.12、Node.js 20+ 和 uv。所有数据默认写入仓库所在的用户电脑，
具体路径见 `.env.example`。

```bash
cp .env.example .env
uv sync --all-groups
uv run alembic upgrade head
PYTHONPATH=backend uv run python scripts/create_user.py \
  --username owner \
  --password 'replace-with-a-strong-password' \
  --name 'Owner'
scripts/start_all.sh
```

`scripts/start_all.sh` 会启动 FastAPI、持久任务 Worker 和前端开发服务器。
打开 <http://127.0.0.1:5173>。健康检查地址为：

```bash
curl http://127.0.0.1:8000/health
```

生产环境必须替换 `.env` 中的 `SESSION_SECRET` 和 `INTERNAL_API_TOKEN`，并保持
Uvicorn 单 Worker 运行，避免多个进程同时打开同一个 LadybugDB 文件。

## 多模型交叉验证

未配置外部模型时系统使用单个 `local-analytic` 规则模型，不会产生 API 费用。
配置两个或更多模型时，关系判断和 AI DAG 阶段会并行调用各模型并记录一致率：

```dotenv
AI_MODELS_JSON=[{"name":"model-a","provider":"openai_compatible","base_url":"https://provider-a/v1","model":"model-a","api_key":"..."},{"name":"model-b","provider":"openai_compatible","base_url":"https://provider-b/v1","model":"model-b","api_key":"..."}]
```

模型状态可在 Web 设置页或 `GET /api/v1/models/status` 查看。API Key 只通过
本地环境变量提供，不写入 Git。

也可以在本机“设置中心 → 多模型交叉验证”中配置 Provider。配置写入
`data/model_providers.json`，文件权限为 `600`，读取接口不会返回 API Key。

## OpenClaw 接入 QQ

先在用户电脑上安装 OpenClaw 及 Tencent 官方 QQ Bot 插件，并完成 QQ 开放平台
机器人配置：

```bash
export PATH="$HOME/.npm-global/bin:$PATH"
openclaw plugins install 'npm:@tencent-connect/openclaw-qqbot@2.0.4'
openclaw channels add --channel qqbot --token "AppID:AppSecret"
openclaw channels status --probe
```

WeaveMind 侧启用内部适配接口：

```dotenv
INTERNAL_API_TOKEN=replace-with-a-separate-service-token
```

`openclaw-bridge/` 提供 QQ 事件转换、媒体转交和 Outbox 投递所需的受限客户端，
只调用以下白名单接口：

- `POST /internal/v1/channel-events/qq`
- `GET /internal/v1/outbox/claim`
- `POST /internal/v1/outbox/{message_id}/ack`
- `POST /api/v1/sources/upload`

将本项目的原生插件链接到 OpenClaw：

```bash
cd openclaw-bridge && npm run build
openclaw plugins install --link "$PWD" --force --accept-capabilities
openclaw config set plugins.entries.weavemind-fastapi-bridge.config.baseUrl \
  http://127.0.0.1:8000
openclaw config set plugins.entries.weavemind-fastapi-bridge.config.internalToken \
  development-internal-token
```

插件运行时注册 `before_agent_reply`，只拦截 `qqbot` 渠道用户消息并转发给
FastAPI。OpenClaw Agent 不会获得 WeaveMind 的图数据库或 Shell 权限。

启动 WeaveMind 后，在 Web 设置页生成一次性绑定码，并在 QQ 私聊中发送该绑定码。
绑定成功后，文字、语音、图片和文件都由 QQ 进入同一个 FastAPI 知识核心。
QQ 群聊默认不应直接写入个人图谱；需要群聊时必须显式配置群 ID、@ 规则和用户绑定。

OpenClaw 与本项目的 Bridge 不持有 LadybugDB、SQLite、Cypher 或任意 shell
权限。FastAPI 仍独立执行身份校验、幂等、隐私策略和知识治理。

## 本地数据库与备份

默认数据位置：

| 数据 | 默认路径 | 环境变量 |
|---|---|---|
| 用户、任务、消息、Outbox 等业务元数据 | `data/sqlite/weavemind.db` | `DATABASE_URL` |
| 知识节点与关系 | `data/ladybug/weavemind.lbug` | `LADYBUG_DATABASE_PATH` |
| 上传媒体与原始文件 | `data/objects/` | `OBJECT_STORE_PATH` |
| Markdown 报告 | `data/reports/` | `REPORT_STORE_PATH` |

默认 `DATABASE_URL` 为本地 SQLite。应用启动和 Alembic 迁移会拒绝非本机数据库
地址。数据库文件、WAL/SHM 文件和 LadybugDB 文件不得放在云盘实时同步目录，
以免多个进程并发打开导致损坏。

备份前停止 API 和 Worker：

```bash
uv run python scripts/backup.py --output data/backups/manual-01
uv run python scripts/restore.py \
  --backup data/backups/manual-01 \
  --force
```

## 验证

```bash
uv run pytest
uv run ruff check backend scripts
PYTHONPATH=backend uv run python scripts/evaluate_relation_quality.py
PYTHONPATH=backend uv run python scripts/evaluate_graph_quality.py
PYTHONPATH=backend uv run python scripts/benchmark_performance.py
PYTHONPATH=backend uv run python scripts/seed_v1_2_demo.py
cd frontend && npm run build
cd ../openclaw-bridge && npm run build
```

每个阶段的验收记录位于 `docs/acceptance/`。当前真实验收边界是：Web 全链路、
FastAPI 内部 QQ 协议、桥接客户端和 Outbox 已可验证；真实 QQ Gateway、QQ
AppSecret 和外部模型仍需在部署环境配置后做联调。

逐项实施和验收状态记录在
[`docs/v1.2-待完成功能.md`](docs/v1.2-待完成功能.md)。Markdown 报告可直接
下载；安装 Pandoc 和 XeLaTeX 后，也可使用
`GET /api/v1/reports/{report_id}/download?format=pdf` 生成 PDF。

