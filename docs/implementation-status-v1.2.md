# v1.2 Implementation Status

> 最新逐项状态见 [v1.2 待完成功能清单](./v1.2-待完成功能.md)。

## Implemented

- Unified `KnowledgeNode v2` extension fields are represented by graph-side
  `NodeFingerprint` vertices without requiring destructive changes to the
  existing node table.
- Every newly created node receives SHA-256, SimHash64, embedding, model and
  fingerprint version metadata.
- External OpenAI-compatible embeddings are attempted for L0-L2 content with
  deterministic local Hash Embedding fallback.
- Newly discovered relations are automatically admitted as `active` when they
  pass semantic, association and confidence gates.
- Relation scores persist association, confidence and six component metrics in
  `RelationScore` vertices.
- `TopicRoot` nodes, `TopicMembership` edges and `/api/v1/topics` resolution are
  implemented. User topics reuse an existing similar root before creating one.
- New knowledge nodes receive automatic topic resolution.
- Worker growth uses deterministic `GrowthPolicy` limits, quality admission and
  at most one automatic child expansion level.
- Suppressed growth candidates emit `growth.suppressed` events.
- `scripts/evaluate_relation_quality.py` reports per-class Precision, Recall,
  F1, Macro-F1, PR-AUC, false-positive rate, Brier Score and ECE.
- React workbench includes topic, growth-control and quality-control pages.
- Growth policy can be inspected and updated through the UI/API.
- Quality summary exposes recent scored relations and admission/suppression
  events.
- A separate v1.2 demo dataset can be seeded with
  `scripts/seed_v1_2_demo.py`.

## Deferred by product decision

- Migration of existing SQLite business records was explicitly deferred. The
  current test/demo data can be regenerated instead.

## Still required for the full v1.2 architecture

- Enable LadybugDB HNSW/FTS indexes after target-platform verification.
- Enforce persistent daily/topic node budgets and cooldown timestamps across
  worker restarts.
- Expand the relation evaluation set, calibrate confidence, and establish
  release gates from real sampled results.

Additional implementation completed on 2026-12-05:

- Complete business graph schema, versioned graph migrations and an idempotent
  SQLite-to-Ladybug mirror/reconciliation tool.
- SHA-256, SimHash and Embedding duplicate cascade; fingerprint recomputation
  on content changes.
- Recursive per-node privacy filtering and external model call audit.
- Complete `KnowledgeNode v2`, calibrated relation scores, unified admission,
  topic governance APIs and persistent growth boundaries.
- STT/vision/video-frame providers, media quarantine and MIME signature checks.
- Parallel DAG, checkpoint restore, expanded agents, ten-section Markdown and
  PDF reports, citation verification, commitments and reminders.
- Single-page graph filters, box/multi-select, context menu, canvas linking,
  topic assignment, version rollback, suppression panels and event-based replay.
- Quantified relation evaluation, graph-quality evaluation, performance
  benchmark, consistency backup/restore and frontend interaction tests.

The current implementation is therefore a substantially complete v1.2 feature
rollout. The remaining architecture blocker is the final repository/runtime
switch from SQLite/SQLAlchemy/Alembic to the already-populated business graph.
