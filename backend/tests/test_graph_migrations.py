from pathlib import Path

import ladybug
import pytest
from app.repositories.ladybug.database import GraphStore


@pytest.mark.asyncio
async def test_graph_initialize_migrates_old_schema_without_data_loss(
    tmp_path: Path,
) -> None:
    path = tmp_path / "old-schema.lbug"
    database = ladybug.Database(str(path))
    connection = ladybug.Connection(database)
    connection.execute(
        """CREATE NODE TABLE KnowledgeNode(
        node_id STRING,
        owner_id STRING,
        type STRING,
        title STRING,
        content STRING,
        content_summary STRING,
        entity_tags STRING[],
        status STRING,
        privacy_level STRING,
        source_ids STRING[],
        embedding FLOAT[],
        embedding_model STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        version INT64,
        created_by STRING,
        layout_x DOUBLE,
        layout_y DOUBLE,
        PRIMARY KEY(node_id)
        )"""
    ).close()
    connection.execute(
        """CREATE REL TABLE KnowledgeRelation(
        FROM KnowledgeNode TO KnowledgeNode,
        relation_id STRING,
        relation_type STRING,
        status STRING,
        confidence DOUBLE,
        activity_weight DOUBLE,
        evidence_refs STRING[],
        reason STRING,
        created_by STRING,
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        version INT64
        )"""
    ).close()
    connection.execute(
        """CREATE NODE TABLE RelationScore(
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
        score_version STRING,
        updated_at TIMESTAMP,
        PRIMARY KEY(relation_id)
        )"""
    ).close()
    connection.execute(
        """CREATE (:KnowledgeNode {
        node_id: 'legacy-node',
        owner_id: 'owner',
        type: 'Idea',
        title: '旧节点',
        content: '迁移前内容',
        content_summary: '迁移前内容',
        entity_tags: ['迁移'],
        status: 'active',
        privacy_level: 'L1',
        source_ids: ['source-1'],
        embedding: [],
        embedding_model: 'local',
        created_at: CAST('2026-01-01T00:00:00Z' AS TIMESTAMP),
        updated_at: CAST('2026-01-01T00:00:00Z' AS TIMESTAMP),
        version: 1,
        created_by: 'owner',
        layout_x: NULL,
        layout_y: NULL
        })"""
    ).close()
    connection.close()
    database.close()

    store = GraphStore(path)
    await store.initialize()
    try:
        versions = await store.read(
            "MATCH (m:SchemaMigration) RETURN m.version ORDER BY m.version"
        )
        columns = await store.read("CALL table_info('KnowledgeNode') RETURN *")
        node = await store.read(
            """MATCH (n:KnowledgeNode {node_id: 'legacy-node'})
            RETURN n.title, n.content, n.schema_version, n.quality_score"""
        )
    finally:
        store.close()

    assert [row[0] for row in versions] == [1, 2, 3]
    column_names = {row[1] for row in columns}
    assert {"schema_version", "topic_stability", "attributes_json"} <= column_names
    assert node == [["旧节点", "迁移前内容", None, None]]
