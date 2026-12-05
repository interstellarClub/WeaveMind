from dataclasses import dataclass

NODE_COLUMNS = (
    "node_id",
    "owner_id",
    "schema_version",
    "type",
    "language",
    "title",
    "content",
    "content_summary",
    "entity_tags",
    "status",
    "origin",
    "generation_depth",
    "privacy_level",
    "quality_score",
    "value_score",
    "novelty_score",
    "topic_fit_score",
    "manual_override",
    "status_reason",
    "primary_source_id",
    "source_count",
    "evidence_count",
    "source_ids",
    "embedding",
    "embedding_model",
    "created_at",
    "updated_at",
    "version",
    "created_by",
    "updated_by",
    "last_manual_edit_at",
    "manual_edit_count",
    "attributes_json",
    "topic_key",
    "topic_aliases",
    "member_count",
    "topic_stability",
    "induction_source",
    "layout_x",
    "layout_y",
    "display_color",
    "display_pinned",
)

RELATION_COLUMNS = (
    "relation_id",
    "source_node_id",
    "target_node_id",
    "relation_type",
    "status",
    "confidence",
    "activity_weight",
    "evidence_refs",
    "reason",
    "origin",
    "manual_override",
    "created_by",
    "created_at",
    "updated_at",
    "version",
)

SCHEMA_STATEMENTS = (
    """CREATE NODE TABLE IF NOT EXISTS KnowledgeNode(
        node_id STRING,
        owner_id STRING,
        schema_version INT64,
        type STRING,
        language STRING,
        title STRING,
        content STRING,
        content_summary STRING,
        entity_tags STRING[],
        status STRING,
        origin STRING,
        generation_depth INT64,
        privacy_level STRING,
        quality_score DOUBLE,
        value_score DOUBLE,
        novelty_score DOUBLE,
        topic_fit_score DOUBLE,
        manual_override BOOLEAN,
        status_reason STRING,
        primary_source_id STRING,
        source_count INT64,
        evidence_count INT64,
        source_ids STRING[],
        embedding FLOAT[],
        embedding_model STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        version INT64,
        created_by STRING,
        updated_by STRING,
        last_manual_edit_at TIMESTAMP,
        manual_edit_count INT64,
        attributes_json STRING,
        topic_key STRING,
        topic_aliases STRING[],
        member_count INT64,
        topic_stability DOUBLE,
        induction_source STRING,
        layout_x DOUBLE,
        layout_y DOUBLE,
        display_color STRING,
        display_pinned BOOLEAN,
        PRIMARY KEY(node_id)
    )""",
    """CREATE REL TABLE IF NOT EXISTS KnowledgeRelation(
        FROM KnowledgeNode TO KnowledgeNode,
        relation_id STRING,
        relation_type STRING,
        status STRING,
        confidence DOUBLE,
        activity_weight DOUBLE,
        evidence_refs STRING[],
        reason STRING,
        origin STRING,
        manual_override BOOLEAN,
        created_by STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        version INT64
    )""",
    """CREATE NODE TABLE IF NOT EXISTS NodeFingerprint(
        node_id STRING,
        owner_id STRING,
        content_hash STRING,
        simhash64 INT64,
        embedding FLOAT[],
        embedding_model STRING,
        embedding_dimension INT64,
        fingerprint_version STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        PRIMARY KEY(node_id)
    )""",
    """CREATE REL TABLE IF NOT EXISTS HasFingerprint(
        FROM KnowledgeNode TO NodeFingerprint,
        created_at TIMESTAMP
    )""",
    """CREATE NODE TABLE IF NOT EXISTS RelationScore(
        relation_id STRING,
        owner_id STRING,
        association_score DOUBLE,
        confidence DOUBLE,
        semantic_similarity DOUBLE,
        lexical_similarity DOUBLE,
        topic_cohesion DOUBLE,
        evidence_support DOUBLE,
        graph_support DOUBLE,
        model_confidence DOUBLE,
        contradiction_penalty DOUBLE,
        score_version STRING,
        calibration_version STRING,
        updated_at TIMESTAMP,
        PRIMARY KEY(relation_id)
    )""",
    """CREATE REL TABLE IF NOT EXISTS TopicMembership(
        FROM KnowledgeNode TO KnowledgeNode,
        membership_id STRING,
        membership_role STRING,
        association_score DOUBLE,
        confidence DOUBLE,
        assigned_by STRING,
        manual_override BOOLEAN,
        created_at TIMESTAMP,
        updated_at TIMESTAMP
    )""",
    """CREATE NODE TABLE IF NOT EXISTS SchemaMigration(
        version INT64,
        name STRING,
        checksum STRING,
        applied_at TIMESTAMP,
        PRIMARY KEY(version)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS User(
        user_id STRING,
        username STRING,
        password_hash STRING,
        display_name STRING,
        status STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        PRIMARY KEY(user_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS UserSession(
        session_id STRING,
        user_id STRING,
        token_hash STRING,
        expires_at TIMESTAMP,
        revoked_at TIMESTAMP,
        created_at TIMESTAMP,
        last_seen_at TIMESTAMP,
        PRIMARY KEY(session_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS ChannelAccount(
        binding_id STRING,
        user_id STRING,
        channel STRING,
        external_user_id STRING,
        account_id STRING,
        status STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        PRIMARY KEY(binding_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS SourceRecord(
        source_id STRING,
        user_id STRING,
        channel STRING,
        event_id STRING,
        idempotency_key STRING,
        payload_hash STRING,
        raw_text STRING,
        media_refs_json STRING,
        channel_metadata_json STRING,
        received_at TIMESTAMP,
        created_at TIMESTAMP,
        PRIMARY KEY(source_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS MediaObject(
        object_id STRING,
        source_id STRING,
        sha256 STRING,
        mime_type STRING,
        detected_mime STRING,
        size INT64,
        storage_ref STRING,
        scan_status STRING,
        quarantined BOOLEAN,
        retention STRING,
        PRIMARY KEY(object_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS IngestionRun(
        run_id STRING,
        source_id STRING,
        node_id STRING,
        status STRING,
        pipeline_version STRING,
        error_code STRING,
        error_message STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        PRIMARY KEY(run_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS Task(
        task_id STRING,
        user_id STRING,
        type STRING,
        status STRING,
        priority INT64,
        payload_json STRING,
        result_json STRING,
        idempotency_key STRING,
        retry_count INT64,
        max_retries INT64,
        lease_owner STRING,
        lease_until TIMESTAMP,
        next_attempt_at TIMESTAMP,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        PRIMARY KEY(task_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS TaskStep(
        step_id STRING,
        task_id STRING,
        step_key STRING,
        agent_role STRING,
        status STRING,
        input_ref STRING,
        output_ref STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        PRIMARY KEY(step_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS TaskEvent(
        event_id STRING,
        user_id STRING,
        task_id STRING,
        sequence INT64,
        event_type STRING,
        payload_json STRING,
        created_at TIMESTAMP,
        PRIMARY KEY(event_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS NodeVersion(
        version_id STRING,
        node_id STRING,
        version INT64,
        snapshot_json STRING,
        change_reason STRING,
        created_by STRING,
        created_at TIMESTAMP,
        PRIMARY KEY(version_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS RelationVersion(
        version_id STRING,
        relation_id STRING,
        source_node_id STRING,
        target_node_id STRING,
        version INT64,
        snapshot_json STRING,
        change_reason STRING,
        created_by STRING,
        created_at TIMESTAMP,
        PRIMARY KEY(version_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS EvidenceSnapshot(
        snapshot_id STRING,
        task_id STRING,
        snapshot_json STRING,
        created_at TIMESTAMP,
        PRIMARY KEY(snapshot_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS Report(
        report_id STRING,
        task_id STRING,
        title STRING,
        format STRING,
        object_ref STRING,
        status STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        PRIMARY KEY(report_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS Citation(
        citation_id STRING,
        report_id STRING,
        source_id STRING,
        citation_key STRING,
        quote_ref STRING,
        locator STRING,
        citation_type STRING,
        metadata_json STRING,
        PRIMARY KEY(citation_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS Commitment(
        commitment_id STRING,
        user_id STRING,
        task_id STRING,
        description STRING,
        due_at TIMESTAMP,
        status STRING,
        reminder_ref STRING,
        reminder_sent_at TIMESTAMP,
        last_revisit_at TIMESTAMP,
        revisit_count INT64,
        last_revisit_note STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        PRIMARY KEY(commitment_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS AuditEvent(
        audit_id STRING,
        actor_id STRING,
        action STRING,
        entity_type STRING,
        entity_id STRING,
        before_json STRING,
        after_json STRING,
        request_id STRING,
        created_at TIMESTAMP,
        PRIMARY KEY(audit_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS OutboxMessage(
        message_id STRING,
        channel STRING,
        recipient STRING,
        payload_json STRING,
        status STRING,
        idempotency_key STRING,
        retry_count INT64,
        lease_owner STRING,
        lease_until TIMESTAMP,
        sent_at TIMESTAMP,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        PRIMARY KEY(message_id)
    )""",
    """CREATE NODE TABLE IF NOT EXISTS AppSetting(
        key STRING,
        user_id STRING,
        value_json STRING,
        updated_at TIMESTAMP,
        PRIMARY KEY(key)
    )""",
    """CREATE REL TABLE IF NOT EXISTS OWNS(
        FROM User TO KnowledgeNode, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS HAS_SESSION(
        FROM User TO UserSession, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS BINDS(
        FROM User TO ChannelAccount, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS SUBMITS(
        FROM User TO SourceRecord, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS INGESTED_BY(
        FROM SourceRecord TO IngestionRun, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS HAS_MEDIA(
        FROM SourceRecord TO MediaObject, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS PRODUCED(
        FROM IngestionRun TO KnowledgeNode, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS STARTED(
        FROM User TO Task, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS HAS_STEP(
        FROM Task TO TaskStep, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS EMITTED(
        FROM Task TO TaskEvent, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS HAS_VERSION(
        FROM KnowledgeNode TO NodeVersion, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS HAS_RELATION_VERSION(
        FROM KnowledgeNode TO RelationVersion, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS CAPTURED(
        FROM Task TO EvidenceSnapshot, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS CREATED_REPORT(
        FROM Task TO Report, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS CITES(
        FROM Report TO Citation, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS REFERENCES_SOURCE(
        FROM Citation TO SourceRecord, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS HAS_COMMITMENT(
        FROM User TO Commitment, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS RECORDED(
        FROM User TO AuditEvent, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS DELIVERS(
        FROM User TO OutboxMessage, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS CONFIGURED_BY(
        FROM User TO AppSetting, created_at TIMESTAMP
    )""",
    """CREATE REL TABLE IF NOT EXISTS BELONGS_TO_TOPIC(
        FROM KnowledgeNode TO KnowledgeNode,
        membership_id STRING,
        membership_role STRING,
        association_score DOUBLE,
        confidence DOUBLE,
        assigned_by STRING,
        manual_override BOOLEAN,
        created_at TIMESTAMP,
        updated_at TIMESTAMP
    )""",
)


@dataclass(frozen=True)
class GraphMigration:
    version: int
    name: str
    statements: tuple[str, ...]


GRAPH_MIGRATIONS = (
    GraphMigration(
        version=1,
        name="knowledge-node-v2",
        statements=(
            "ALTER TABLE KnowledgeNode ADD schema_version INT64",
            "ALTER TABLE KnowledgeNode ADD language STRING",
            "ALTER TABLE KnowledgeNode ADD origin STRING",
            "ALTER TABLE KnowledgeNode ADD generation_depth INT64",
            "ALTER TABLE KnowledgeNode ADD quality_score DOUBLE",
            "ALTER TABLE KnowledgeNode ADD value_score DOUBLE",
            "ALTER TABLE KnowledgeNode ADD novelty_score DOUBLE",
            "ALTER TABLE KnowledgeNode ADD topic_fit_score DOUBLE",
            "ALTER TABLE KnowledgeNode ADD manual_override BOOLEAN",
            "ALTER TABLE KnowledgeNode ADD status_reason STRING",
            "ALTER TABLE KnowledgeNode ADD primary_source_id STRING",
            "ALTER TABLE KnowledgeNode ADD source_count INT64",
            "ALTER TABLE KnowledgeNode ADD evidence_count INT64",
            "ALTER TABLE KnowledgeNode ADD updated_by STRING",
            "ALTER TABLE KnowledgeNode ADD last_manual_edit_at TIMESTAMP",
            "ALTER TABLE KnowledgeNode ADD manual_edit_count INT64",
            "ALTER TABLE KnowledgeNode ADD attributes_json STRING",
            "ALTER TABLE KnowledgeNode ADD topic_key STRING",
            "ALTER TABLE KnowledgeNode ADD topic_aliases STRING[]",
            "ALTER TABLE KnowledgeNode ADD member_count INT64",
            "ALTER TABLE KnowledgeNode ADD topic_stability DOUBLE",
            "ALTER TABLE KnowledgeNode ADD induction_source STRING",
            "ALTER TABLE KnowledgeNode ADD display_color STRING",
            "ALTER TABLE KnowledgeNode ADD display_pinned BOOLEAN",
            "ALTER TABLE KnowledgeRelation ADD origin STRING",
            "ALTER TABLE KnowledgeRelation ADD manual_override BOOLEAN",
        ),
    ),
    GraphMigration(
        version=2,
        name="relation-calibration-v2",
        statements=(
            "ALTER TABLE RelationScore ADD contradiction_penalty DOUBLE",
            "ALTER TABLE RelationScore ADD calibration_version STRING",
        ),
    ),
    GraphMigration(
        version=3,
        name="business-graph-v1",
        statements=(),
    ),
)
