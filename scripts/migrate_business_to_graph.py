#!/usr/bin/env python3
import argparse
import hashlib
import json
import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.repositories.ladybug.database import GraphStore


def _json(value: Any) -> str:
    return json.dumps(value if value is not None else {}, ensure_ascii=False)


def _timestamp(value: Any) -> str:
    if isinstance(value, str):
        return value
    return datetime.now(UTC).isoformat() if value is None else str(value)


async def migrate(
    *,
    sqlite_path: Path,
    graph_path: Path,
    dry_run: bool,
) -> dict[str, Any]:
    connection = sqlite3.connect(sqlite_path)
    connection.row_factory = sqlite3.Row
    store = GraphStore(graph_path)
    await store.initialize()
    counts: dict[str, int] = {}
    statements: list[tuple[str, dict[str, Any]]] = []
    try:
        counts["users"] = await _merge_rows(
            statements,
            _rows(connection, "users"),
            """MERGE (u:User {user_id: $user_id})
            SET u.username = $username,
                u.password_hash = $password_hash,
                u.display_name = $display_name,
                u.status = $status,
                u.created_at = CAST($created_at AS TIMESTAMP),
                u.updated_at = CAST($updated_at AS TIMESTAMP)""",
            lambda row: {
                "user_id": row["id"],
                "username": row["username"],
                "password_hash": row["password_hash"],
                "display_name": row["display_name"],
                "status": row["status"],
                "created_at": _timestamp(row["created_at"]),
                "updated_at": _timestamp(row["updated_at"]),
            },
        )
        counts["sessions"] = await _merge_rows(
            statements,
            _rows(connection, "user_sessions"),
            """MERGE (s:UserSession {session_id: $session_id})
            SET s.user_id = $user_id,
                s.token_hash = $token_hash,
                s.expires_at = CAST($expires_at AS TIMESTAMP),
                s.revoked_at = CAST($revoked_at AS TIMESTAMP),
                s.created_at = CAST($created_at AS TIMESTAMP),
                s.last_seen_at = CAST($last_seen_at AS TIMESTAMP)""",
            lambda row: {
                "session_id": row["id"],
                "user_id": row["user_id"],
                "token_hash": row["token_hash"],
                "expires_at": _timestamp(row["expires_at"]),
                "revoked_at": _timestamp(row["revoked_at"]) if row["revoked_at"] else None,
                "created_at": _timestamp(row["created_at"]),
                "last_seen_at": _timestamp(row["last_seen_at"]),
            },
        )
        counts["channel_accounts"] = await _merge_rows(
            statements,
            _rows(connection, "channel_accounts"),
            """MERGE (a:ChannelAccount {binding_id: $binding_id})
            SET a.user_id = $user_id,
                a.channel = $channel,
                a.external_user_id = $external_user_id,
                a.account_id = $account_id,
                a.status = $status,
                a.created_at = CAST($created_at AS TIMESTAMP),
                a.updated_at = CAST($updated_at AS TIMESTAMP)""",
            lambda row: {
                "binding_id": row["id"],
                "user_id": row["user_id"],
                "channel": row["channel"],
                "external_user_id": row["external_user_id"],
                "account_id": row["account_id"],
                "status": row["status"],
                "created_at": _timestamp(row["created_at"]),
                "updated_at": _timestamp(row["updated_at"]),
            },
        )
        counts["sources"] = await _merge_rows(
            statements,
            _rows(connection, "source_records"),
            """MERGE (s:SourceRecord {source_id: $source_id})
            SET s.user_id = $user_id,
                s.channel = $channel,
                s.event_id = $event_id,
                s.idempotency_key = $idempotency_key,
                s.payload_hash = $payload_hash,
                s.raw_text = $raw_text,
                s.media_refs_json = $media_refs_json,
                s.channel_metadata_json = $channel_metadata_json,
                s.received_at = CAST($received_at AS TIMESTAMP),
                s.created_at = CAST($created_at AS TIMESTAMP)""",
            lambda row: {
                "source_id": row["id"],
                "user_id": row["user_id"],
                "channel": row["channel"],
                "event_id": row["event_id"],
                "idempotency_key": row["idempotency_key"],
                "payload_hash": row["payload_hash"],
                "raw_text": row["raw_text"],
                "media_refs_json": _json(json.loads(row["media_refs"] or "[]")),
                "channel_metadata_json": _json(
                    json.loads(row["channel_metadata"] or "{}")
                ),
                "received_at": _timestamp(row["received_at"]),
                "created_at": _timestamp(row["created_at"]),
            },
        )
        counts["materials"] = await _merge_rows(
            statements,
            _rows(connection, "material_assets"),
            """MERGE (m:MediaObject {object_id: $object_id})
            SET m.source_id = $source_id,
                m.sha256 = $sha256,
                m.mime_type = $mime_type,
                m.detected_mime = $detected_mime,
                m.size = $size,
                m.storage_ref = $storage_ref,
                m.scan_status = $scan_status,
                m.quarantined = $quarantined,
                m.retention = 'local'""",
            lambda row: {
                "object_id": row["object_id"],
                "source_id": row["source_id"],
                "sha256": row["object_id"],
                "mime_type": row["mime_type"],
                "detected_mime": row["detected_mime"],
                "size": row["size"],
                "storage_ref": row["url"],
                "scan_status": row["scan_status"],
                "quarantined": bool(row["quarantined"]),
            },
        )
        counts["ingestion_runs"] = await _merge_rows(
            statements,
            _rows(connection, "ingestion_runs"),
            """MERGE (r:IngestionRun {run_id: $run_id})
            SET r.source_id = $source_id,
                r.node_id = $node_id,
                r.status = $status,
                r.pipeline_version = $pipeline_version,
                r.error_code = $error_code,
                r.error_message = $error_message,
                r.created_at = CAST($created_at AS TIMESTAMP),
                r.updated_at = CAST($updated_at AS TIMESTAMP)""",
            lambda row: {
                "run_id": row["id"],
                "source_id": row["source_id"],
                "node_id": row["node_id"],
                "status": row["status"],
                "pipeline_version": row["pipeline_version"],
                "error_code": row["error_code"],
                "error_message": row["error_message"],
                "created_at": _timestamp(row["created_at"]),
                "updated_at": _timestamp(row["updated_at"]),
            },
        )
        counts["tasks"] = await _merge_rows(
            statements,
            _rows(connection, "jobs"),
            """MERGE (t:Task {task_id: $task_id})
            SET t.user_id = $user_id,
                t.type = $type,
                t.status = $status,
                t.priority = $priority,
                t.payload_json = $payload_json,
                t.result_json = $result_json,
                t.idempotency_key = $idempotency_key,
                t.retry_count = $retry_count,
                t.max_retries = $max_retries,
                t.lease_owner = $lease_owner,
                t.lease_until = CAST($lease_until AS TIMESTAMP),
                t.next_attempt_at = CAST($next_attempt_at AS TIMESTAMP),
                t.created_at = CAST($created_at AS TIMESTAMP),
                t.updated_at = CAST($updated_at AS TIMESTAMP)""",
            lambda row: {
                "task_id": row["id"],
                "user_id": row["user_id"],
                "type": row["type"],
                "status": row["status"],
                "priority": row["priority"],
                "payload_json": _json(json.loads(row["payload_json"] or "{}")),
                "result_json": _json(json.loads(row["result_json"] or "{}")),
                "idempotency_key": row["idempotency_key"],
                "retry_count": row["retry_count"],
                "max_retries": row["max_retries"],
                "lease_owner": row["lease_owner"],
                "lease_until": _timestamp(row["lease_until"]) if row["lease_until"] else None,
                "next_attempt_at": (
                    _timestamp(row["next_attempt_at"])
                    if row["next_attempt_at"]
                    else None
                ),
                "created_at": _timestamp(row["created_at"]),
                "updated_at": _timestamp(row["updated_at"]),
            },
        )
        counts["task_steps"] = await _merge_rows(
            statements,
            _rows(connection, "task_steps"),
            """MERGE (s:TaskStep {step_id: $step_id})
            SET s.task_id = $task_id,
                s.step_key = $step_key,
                s.agent_role = $agent_role,
                s.status = $status,
                s.input_ref = $input_ref,
                s.output_ref = $output_ref,
                s.created_at = CAST($created_at AS TIMESTAMP),
                s.updated_at = CAST($updated_at AS TIMESTAMP)""",
            lambda row: {
                "step_id": row["id"],
                "task_id": row["task_id"],
                "step_key": row["step_key"],
                "agent_role": row["agent_role"],
                "status": row["status"],
                "input_ref": _json(json.loads(row["input_ref"] or "{}")),
                "output_ref": _json(json.loads(row["output_ref"] or "{}")),
                "created_at": _timestamp(row["created_at"]),
                "updated_at": _timestamp(row["updated_at"]),
            },
        )
        counts["task_events"] = await _merge_rows(
            statements,
            _rows(connection, "task_events"),
            """MERGE (e:TaskEvent {event_id: $event_id})
            SET e.user_id = $user_id,
                e.task_id = $task_id,
                e.sequence = $sequence,
                e.event_type = $event_type,
                e.payload_json = $payload_json,
                e.created_at = CAST($created_at AS TIMESTAMP)""",
            lambda row: {
                "event_id": row["id"],
                "user_id": row["user_id"],
                "task_id": row["task_id"],
                "sequence": row["sequence"],
                "event_type": row["event_type"],
                "payload_json": _json(json.loads(row["payload_json"] or "{}")),
                "created_at": _timestamp(row["created_at"]),
            },
        )
        counts["reports"] = await _merge_rows(
            statements,
            _rows(connection, "reports"),
            """MERGE (r:Report {report_id: $report_id})
            SET r.task_id = $task_id,
                r.title = $title,
                r.format = $format,
                r.object_ref = $object_ref,
                r.status = $status,
                r.created_at = CAST($created_at AS TIMESTAMP),
                r.updated_at = CAST($updated_at AS TIMESTAMP)""",
            lambda row: {
                "report_id": row["id"],
                "task_id": row["task_id"],
                "title": row["title"],
                "format": row["format"],
                "object_ref": row["object_ref"],
                "status": row["status"],
                "created_at": _timestamp(row["created_at"]),
                "updated_at": _timestamp(row["updated_at"]),
            },
        )
        counts["citations"] = await _merge_rows(
            statements,
            _rows(connection, "report_citations"),
            """MERGE (c:Citation {citation_id: $citation_id})
            SET c.report_id = $report_id,
                c.source_id = $source_id,
                c.citation_key = $citation_key,
                c.quote_ref = $quote_ref,
                c.locator = $locator,
                c.citation_type = $citation_type,
                c.metadata_json = $metadata_json""",
            lambda row: {
                "citation_id": row["id"],
                "report_id": row["report_id"],
                "source_id": row["source_id"],
                "citation_key": row["citation_key"],
                "quote_ref": row["quote_ref"],
                "locator": row["locator"],
                "citation_type": row["citation_type"],
                "metadata_json": _json(json.loads(row["metadata_json"] or "{}")),
            },
        )
        counts["commitments"] = await _merge_rows(
            statements,
            _rows(connection, "commitments"),
            """MERGE (c:Commitment {commitment_id: $commitment_id})
            SET c.user_id = $user_id,
                c.task_id = $task_id,
                c.description = $description,
                c.due_at = CAST($due_at AS TIMESTAMP),
                c.status = $status,
                c.reminder_ref = $reminder_ref,
                c.reminder_sent_at = CAST($reminder_sent_at AS TIMESTAMP),
                c.last_revisit_at = CAST($last_revisit_at AS TIMESTAMP),
                c.revisit_count = $revisit_count,
                c.last_revisit_note = $last_revisit_note,
                c.created_at = CAST($created_at AS TIMESTAMP),
                c.updated_at = CAST($updated_at AS TIMESTAMP)""",
            lambda row: {
                "commitment_id": row["id"],
                "user_id": row["user_id"],
                "task_id": row["task_id"],
                "description": row["description"],
                "due_at": _timestamp(row["due_at"]) if row["due_at"] else None,
                "status": row["status"],
                "reminder_ref": row["reminder_ref"],
                "reminder_sent_at": (
                    _timestamp(row["reminder_sent_at"])
                    if row["reminder_sent_at"]
                    else None
                ),
                "last_revisit_at": (
                    _timestamp(row["last_revisit_at"])
                    if row["last_revisit_at"]
                    else None
                ),
                "revisit_count": row["revisit_count"],
                "last_revisit_note": row["last_revisit_note"],
                "created_at": _timestamp(row["created_at"]),
                "updated_at": _timestamp(row["updated_at"]),
            },
        )
        counts["audit_events"] = await _merge_rows(
            statements,
            _rows(connection, "audit_logs"),
            """MERGE (e:AuditEvent {audit_id: $audit_id})
            SET e.actor_id = $actor_id,
                e.action = $action,
                e.entity_type = $entity_type,
                e.entity_id = $entity_id,
                e.before_json = $before_json,
                e.after_json = $after_json,
                e.request_id = $request_id,
                e.created_at = CAST($created_at AS TIMESTAMP)""",
            lambda row: {
                "audit_id": row["id"],
                "actor_id": row["actor_id"],
                "action": row["action"],
                "entity_type": row["entity_type"],
                "entity_id": row["entity_id"],
                "before_json": _json(json.loads(row["before_ref"] or "{}")),
                "after_json": _json(json.loads(row["after_ref"] or "{}")),
                "request_id": row["request_id"],
                "created_at": _timestamp(row["created_at"]),
            },
        )
        counts["outbox"] = await _merge_rows(
            statements,
            _rows(connection, "outbox_messages"),
            """MERGE (m:OutboxMessage {message_id: $message_id})
            SET m.channel = $channel,
                m.recipient = $recipient,
                m.payload_json = $payload_json,
                m.status = $status,
                m.idempotency_key = $idempotency_key,
                m.retry_count = $retry_count,
                m.lease_owner = $lease_owner,
                m.lease_until = CAST($lease_until AS TIMESTAMP),
                m.sent_at = CAST($sent_at AS TIMESTAMP),
                m.created_at = CAST($created_at AS TIMESTAMP),
                m.updated_at = CAST($updated_at AS TIMESTAMP)""",
            lambda row: {
                "message_id": row["id"],
                "channel": row["channel"],
                "recipient": row["recipient"],
                "payload_json": _json(json.loads(row["payload_json"] or "{}")),
                "status": row["status"],
                "idempotency_key": row["idempotency_key"],
                "retry_count": row["retry_count"],
                "lease_owner": row["lease_owner"],
                "lease_until": _timestamp(row["lease_until"]) if row["lease_until"] else None,
                "sent_at": _timestamp(row["sent_at"]) if row["sent_at"] else None,
                "created_at": _timestamp(row["created_at"]),
                "updated_at": _timestamp(row["updated_at"]),
            },
        )
        counts["settings"] = await _merge_rows(
            statements,
            _rows(connection, "app_settings"),
            """MERGE (s:AppSetting {key: $key})
            SET s.user_id = '',
                s.value_json = $value_json,
                s.updated_at = CAST($updated_at AS TIMESTAMP)""",
            lambda row: {
                "key": row["key"],
                "value_json": _json(json.loads(row["value_json"] or "null")),
                "updated_at": _timestamp(row["updated_at"]),
            },
        )
        if dry_run:
            return {
                "dry_run": True,
                "counts": counts,
                "statements_prepared": len(statements),
            }
        for start in range(0, len(statements), 100):
            await store.write(statements[start : start + 100])
        await _create_edges(store, connection)
        reconciliation = await reconcile(store, connection)
        return {
            "dry_run": False,
            "counts": counts,
            "statements_executed": len(statements),
            "reconciliation": reconciliation,
            "source_sha256": hashlib.sha256(sqlite_path.read_bytes()).hexdigest(),
        }
    except Exception:
        if not dry_run and statements:
            # The migration is idempotent; a crash leaves a partial copy that can be
            # safely re-run. Reconciliation never reports success for partial data.
            pass
        raise
    finally:
        connection.close()
        store.close()


async def _merge_rows(
    statements: list[tuple[str, dict[str, Any]]],
    rows: Iterable[sqlite3.Row],
    query: str,
    mapper,
) -> int:
    count = 0
    for row in rows:
        statements.append((query, mapper(row)))
        count += 1
    return count


async def _create_edges(
    store: GraphStore,
    connection: sqlite3.Connection,
) -> None:
    statements: list[tuple[str, dict[str, Any] | None]] = []
    statements.append(
        (
            """MATCH (u:User), (n:KnowledgeNode {owner_id: u.user_id})
            MERGE (u)-[:OWNS]->(n)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (u:User), (s:UserSession {user_id: u.user_id})
            MERGE (u)-[:HAS_SESSION]->(s)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (u:User), (a:ChannelAccount {user_id: u.user_id})
            MERGE (u)-[:BINDS]->(a)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (u:User), (s:SourceRecord {user_id: u.user_id})
            MERGE (u)-[:SUBMITS]->(s)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (s:SourceRecord), (r:IngestionRun {source_id: s.source_id})
            MERGE (s)-[:INGESTED_BY]->(r)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (s:SourceRecord), (m:MediaObject {source_id: s.source_id})
            MERGE (s)-[:HAS_MEDIA]->(m)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (r:IngestionRun), (n:KnowledgeNode {node_id: r.node_id})
            MERGE (r)-[:PRODUCED]->(n)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (u:User), (t:Task {user_id: u.user_id})
            MERGE (u)-[:STARTED]->(t)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (t:Task), (s:TaskStep {task_id: t.task_id})
            MERGE (t)-[:HAS_STEP]->(s)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (t:Task), (e:TaskEvent {task_id: t.task_id})
            MERGE (t)-[:EMITTED]->(e)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (t:Task), (r:Report {task_id: t.task_id})
            MERGE (t)-[:CREATED_REPORT]->(r)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (r:Report), (c:Citation {report_id: r.report_id})
            MERGE (r)-[:CITES]->(c)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (c:Citation), (s:SourceRecord {source_id: c.source_id})
            MERGE (c)-[:REFERENCES_SOURCE]->(s)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (u:User), (c:Commitment {user_id: u.user_id})
            MERGE (u)-[:HAS_COMMITMENT]->(c)""",
            None,
        )
    )
    statements.append(
        (
            """MATCH (u:User), (e:AuditEvent {actor_id: u.user_id})
            MERGE (u)-[:RECORDED]->(e)""",
            None,
        )
    )
    await store.write(statements)


async def reconcile(
    store: GraphStore,
    connection: sqlite3.Connection,
) -> dict[str, Any]:
    result = {}
    mappings = {
        "users": ("users", "User", "user_id"),
        "sources": ("source_records", "SourceRecord", "source_id"),
        "tasks": ("jobs", "Task", "task_id"),
        "reports": ("reports", "Report", "report_id"),
        "audit": ("audit_logs", "AuditEvent", "audit_id"),
    }
    for key, (table, label, _identifier) in mappings.items():
        sql_count = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        graph_rows = await store.read(f"MATCH (n:{label}) RETURN count(n)")
        graph_count = int(graph_rows[0][0]) if graph_rows else 0
        result[key] = {
            "sqlite": int(sql_count),
            "graph": graph_count,
            "ok": int(sql_count) == graph_count,
        }
    return result


def _rows(connection: sqlite3.Connection, table: str) -> list[sqlite3.Row]:
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    if not exists:
        return []
    return connection.execute(f"SELECT * FROM {table}").fetchall()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sqlite",
        type=Path,
        default=Path("data/sqlite/weavemind.db"),
    )
    parser.add_argument(
        "--graph",
        type=Path,
        default=Path("data/ladybug/weavemind.lbug"),
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    import asyncio

    result = asyncio.run(
        migrate(
            sqlite_path=args.sqlite,
            graph_path=args.graph,
            dry_run=args.dry_run,
        )
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
