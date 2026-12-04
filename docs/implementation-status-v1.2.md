# v1.2 Implementation Status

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

The current implementation is therefore an incremental v1.2 rollout, not a
claim that the pure-graph migration is complete.
