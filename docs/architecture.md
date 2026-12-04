# WeaveMind Architecture

## Runtime boundaries

- React SPA owns presentation and local interaction state.
- FastAPI owns authentication, APIs, governance, events and the sole open
  LadybugDB read-write connection.
- Python Worker owns durable job execution and calls FastAPI internal APIs for
  graph commands. It never opens LadybugDB directly.
- OpenClaw is the local QQ channel runtime. Its official QQ Bot plugin owns the
  QQ connection and media transport.
- The WeaveMind Bridge maps QQ events to restricted FastAPI endpoints and
  delivers Outbox messages. It has no graph, shell, SQLite or model access.

## Data ownership

- LadybugDB: nodes, relations and graph traversal.
- SQLite: users, sessions, sources, jobs, steps, events, versions, reports,
  commitments, audit, bindings and Outbox.
- Object store: content-addressed uploads and Markdown reports.
- All three stores live on the user's computer under `data/` by default. Cloud
  storage is optional export/backup media, never the authoritative business
  database.

## Core flow

```text
Web ---------------------------> FastAPI intake
QQ -> OpenClaw QQ plugin -> Bridge
                              |
                              +-> FastAPI intake
  -> SourceRecord + IngestionRun
  -> candidate nodes / relations
  -> governance
  -> durable AI task
  -> Worker DAG
  -> internal graph commands
  -> report + Outbox
  -> Web SSE / QQ delivery
```

## QQ ingress contract

1. The official `@tencent-connect/openclaw-qqbot` plugin receives a QQ C2C or
   explicitly configured group event.
2. The Bridge normalizes it to the internal `qqbot` event schema, including a
   provider event ID, sender OpenID, conversation type and attachment refs.
3. The Bridge calls `POST /internal/v1/channel-events/qq` with
   `X-Internal-Token`.
4. FastAPI applies internal-token authentication, QQ binding checks, event
   idempotency and source persistence.
5. Outbound acknowledgements and results are persisted in `outbox_messages` and
   claimed by the Bridge. A successful QQ delivery is acknowledged explicitly.

OpenClaw is never the source of truth for long-term memory and cannot bypass
FastAPI governance.

## Local storage invariant

- The default `DATABASE_URL` is local SQLite.
- Non-local relational database hosts are rejected at startup and migration.
- LadybugDB is opened only by the single API process.
- The Worker uses `/internal/v1/graph/commands`; it never opens graph files.
- OpenClaw Bridge does not receive database paths or the `INTERNAL_API_TOKEN`
  of unrelated services.

