# Threat Model

## Trust boundaries

- Browser and QQ payloads are untrusted.
- OpenClaw and Worker are separate service principals.
- LLM output is untrusted candidate data.
- LadybugDB files are private local data and must not be exposed.

## Primary controls

- Session tokens are hashed in SQLite; the raw token exists only in the
  HttpOnly cookie.
- Internal APIs require a separate service token and are intended for loopback
  or protected networks.
- Uploads are size-limited and stored by SHA-256, not user-provided paths.
- L3 content is blocked from external models by the provider boundary.
- Agents submit structured graph commands; arbitrary Cypher is never accepted
  from clients or Agents.
- Outbox delivery has stable idempotency keys and leased claims.

## Residual risks

- An attacker with local filesystem access can read local databases.
- The development service token must be replaced before any remote deployment.
- OpenClaw plugin APIs are experimental and require pinned versions and updates.
- In-memory SSE fan-out remains process-local; persisted cursor replay covers
  API/Worker process boundaries.

