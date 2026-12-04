# Evaluation Plan

## Functional regression

The automated suite covers authentication, graph versions, governance, SSE,
source ingestion, durable jobs, Worker recovery, reports, QQ pairing and Outbox.

## Retrieval and relation quality

Use `docs/evaluation/relation-cases-v2.json` and:

```bash
PYTHONPATH=backend uv run python scripts/evaluate_relation_quality.py
```

The report contains per-relation Precision, Recall and F1, Macro-F1, PR-AUC,
false-positive rate, Brier Score and ECE. The dataset must contain positives,
hard negatives and explicit `no_relation` cases. Splits must be grouped by topic
to prevent leakage.

Compare lexical, current Hash Embedding, topic-aware scoring and external
model-assisted scoring. The initial small set is a regression smoke test, not a
claim of production accuracy.

## Reliability

- Duplicate QQ event
- Worker crash and expired lease
- API restart with queued/running tasks
- Model timeout
- Outbox delivery failure
- Backup restore and checksum verification

