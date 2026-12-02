# API Contract

- Public API prefix: `/api/v1`
- Internal API prefix: `/internal/v1`
- Public authentication: HttpOnly `weavemind_session` cookie.
- Internal authentication: `X-Internal-Token`; never use a user cookie.
- Errors:

```json
{
  "error": {
    "code": "version_conflict",
    "message": "节点已被其他操作修改，请刷新后重试",
    "details": {},
    "request_id": "req_..."
  }
}
```

All node/relation edits use optimistic versions. AI tasks, sources and channel
events use idempotency keys where the caller can provide them.

