# WeaveMind Architecture

## Runtime boundaries

- React SPA owns presentation and local interaction state.
- FastAPI owns authentication, APIs, governance, events and the sole open
  LadybugDB read-write connection.
- Python Worker owns durable job execution and calls FastAPI internal APIs for
  graph commands. It never opens LadybugDB directly.
- OpenClaw Bridge maps QQ messages to restricted FastAPI endpoints and delivers
  Outbox messages. It has no graph, shell or SQLite access.

## Data ownership

- LadybugDB: nodes, relations and graph traversal.
- SQLite: users, sessions, sources, jobs, steps, events, versions, reports,
  commitments, audit, bindings and Outbox.
- Object store: content-addressed uploads and Markdown reports.

## Core flow

```text
Web / QQ
  -> FastAPI intake
  -> SourceRecord + IngestionRun
  -> candidate nodes / relations
  -> governance
  -> durable AI task
  -> Worker DAG
  -> internal graph commands
  -> report + Outbox
  -> Web SSE / QQ delivery
```

