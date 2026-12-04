# ADR 0001: Return to OpenClaw + QQ and Local-First Storage

- Status: accepted
- Date: 2026-12-04
- Supersedes: PineCAM on-device architecture

## Context

The previous iteration made PineCAM the business runtime, preprocessing center,
graph database host and synchronization controller. That technical path has
been proven infeasible for this project.

The existing v1.1 design already defines a viable architecture: a local FastAPI
business core, a React graph workbench, OpenClaw plus the official QQ Bot channel
as the lightweight input, LadybugDB for graph persistence and SQLite for
business metadata.

## Decision

1. PineCAM is removed from the supported runtime, deployment and test paths.
2. FastAPI is again the only business backend.
3. OpenClaw is again the QQ channel runtime. The official
   `@tencent-connect/openclaw-qqbot` plugin owns QQ connectivity.
4. The WeaveMind Bridge remains a restricted adapter. It may submit QQ events,
   upload media and claim/acknowledge Outbox messages. It cannot access graph,
   SQL, model or arbitrary shell capabilities.
5. SQLite, LadybugDB, object files and reports are maintained on the user's
   computer. Remote/cloud relational databases are not part of the supported
   architecture.
6. The API process is the sole writer of the local LadybugDB file. The Worker
   sends graph commands through FastAPI.

## Consequences

- The Web and QQ entry points share one identity, graph and task model.
- Local data remains easy to back up, inspect and restore.
- OpenClaw API/plugin changes stay isolated behind the Bridge.
- The project no longer needs PineCAM deployment scripts, device services,
  camera integration or device-side synchronization code.
- Real QQ Gateway and model-provider credentials are deployment concerns; the
  repository can validate their protocol and permission boundaries without
  embedding secrets.

## Rejected alternatives

- Keeping PineCAM as a secondary supported runtime: creates two sources of truth
  and two incompatible deployment paths.
- Moving SQLite/LadybugDB to a remote service: violates the local ownership
  requirement and complicates the single-writer graph invariant.
- Letting OpenClaw agents read/write the graph directly: bypasses governance,
  user authorization and audit.

