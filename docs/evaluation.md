# Evaluation Plan

## Functional regression

The automated suite covers authentication, graph versions, governance, SSE,
source ingestion, durable jobs, Worker recovery, reports, QQ pairing and Outbox.

## Retrieval and relation quality

Build a manually labeled set containing positive and negative examples for:

- `similar`
- `complementary`
- `tension`

Report precision, recall, F1, false-positive rate and evidence coverage by
relation type. Compare:

1. Lexical baseline.
2. Local hash embedding.
3. Hybrid lexical + graph neighborhood.
4. Optional model-assisted classification.

## Reliability

- Duplicate QQ event
- Worker crash and expired lease
- API restart with queued/running tasks
- Model timeout
- Outbox delivery failure
- Backup restore and checksum verification

