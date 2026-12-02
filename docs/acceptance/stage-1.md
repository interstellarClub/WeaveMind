# 阶段 1 验收日志：后端与数据地基

- 验收日期：2026-12-03
- 验收范围：SQLite 业务数据模型、Alembic 迁移、认证、会话、统一错误协议、
  请求 ID、审计记录和内容寻址对象存储
- 仓库策略：仅使用本地 Git；未配置远程仓库

## 验收结果

| 检查项 | 结果 |
|---|---|
| 初始数据库迁移 | 通过，revision `c38a3e9c9c73` |
| 迁移回滚到 base | 通过 |
| 回滚后重新升级到 head | 通过 |
| Alembic schema 漂移检查 | 通过，无待生成操作 |
| 业务表 | 17 张；另有 Alembic 版本表 |
| 用户密码哈希 | 通过，scrypt + 独立随机盐 |
| 会话令牌存储 | 通过，仅保存 SHA-256 哈希 |
| 登录 | 通过，HTTP 200，HttpOnly Cookie |
| 当前用户查询 | 通过，HTTP 200 |
| 退出登录 | 通过，HTTP 204，会话撤销 |
| 退出后访问 | 通过，HTTP 401 |
| 统一错误结构 | 通过，包含 code/message/details/request_id |
| 请求 ID 透传 | 通过，响应头返回 X-Request-ID |
| 审计记录 | 通过，登录与退出写入 audit_logs |
| 内容寻址对象存储 | 通过，SHA-256 去重与路径校验 |
| 后端自动测试 | 通过，8 passed |
| Python 静态检查 | 通过 |

## 实际执行命令

```bash
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv sync --all-groups
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run alembic upgrade head
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run alembic check
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run pytest
UV_CACHE_DIR=/private/tmp/weavemind-uv-cache uv run ruff check backend scripts
```

本地 API 实测：

```text
POST /api/v1/auth/login  -> 200
GET  /api/v1/auth/me     -> 200
POST /api/v1/auth/logout -> 204
GET  /api/v1/auth/me     -> 401
```

## 已知限制

- CSRF、限流和远程部署 TLS 策略将在安全加固阶段补齐。
- 未提供公开注册接口；本地账号通过受控 CLI 创建，避免默认开放注册。
- 真实数据目录、SQLite 文件与会话 Cookie 不进入 Git。

## 结论

阶段 1 通过。业务元数据、身份会话、审计和对象文件已有可迁移、可测试的地基。

