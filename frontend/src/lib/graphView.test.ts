import { describe, expect, it } from "vitest";

import type { NodeRecord, RelationRecord } from "../types";
import { filterGraph } from "./graphView";

const now = new Date().toISOString();

function node(overrides: Partial<NodeRecord>): NodeRecord {
  return {
    node_id: "node",
    owner_id: "owner",
    schema_version: 2,
    type: "Idea",
    language: "zh",
    title: "节点",
    content: "内容",
    content_summary: "内容",
    entity_tags: [],
    status: "active",
    origin: "user",
    generation_depth: 0,
    privacy_level: "L1",
    quality_score: 0.5,
    value_score: 0.5,
    novelty_score: 0.5,
    topic_fit_score: 0.5,
    manual_override: false,
    status_reason: "",
    primary_source_id: null,
    source_count: 0,
    evidence_count: 0,
    source_ids: [],
    material_refs: [],
    embedding_model: "",
    created_at: now,
    updated_at: now,
    version: 1,
    created_by: "owner",
    updated_by: "owner",
    last_manual_edit_at: null,
    manual_edit_count: 0,
    attributes: {},
    topic_key: null,
    topic_aliases: [],
    member_count: 0,
    topic_stability: 0.5,
    induction_source: null,
    layout_x: null,
    layout_y: null,
    display_color: null,
    display_pinned: false,
    ...overrides,
  };
}

function relation(overrides: Partial<RelationRecord>): RelationRecord {
  return {
    relation_id: "relation",
    source_node_id: "a",
    target_node_id: "b",
    relation_type: "similar",
    status: "active",
    confidence: 0.8,
    association_score: 0.7,
    activity_weight: 0,
    evidence_refs: [],
    reason: "",
    origin: "automatic",
    manual_override: false,
    created_by: "owner",
    created_at: now,
    updated_at: now,
    version: 1,
    ...overrides,
  };
}

describe("filterGraph", () => {
  const nodes = [
    node({ node_id: "a", title: "知识图谱", privacy_level: "L1", source_ids: ["src-a"] }),
    node({ node_id: "b", title: "私密观点", privacy_level: "L3", source_ids: ["src-b"] }),
    node({ node_id: "t", type: "TopicRoot", title: "研究主题" }),
  ];
  const relations = [
    relation({ source_node_id: "a", target_node_id: "b", association_score: 0.8 }),
    relation({
      relation_id: "topic",
      source_node_id: "a",
      target_node_id: "t",
      relation_type: "topic_membership",
    }),
  ];

  it("filters by privacy, source, topic, relation score and search", () => {
    const result = filterGraph(nodes, relations, {
      relationType: "similar",
      privacyLevel: "L1",
      minimumScore: 0.75,
      topicId: "t",
      sourceId: "src-a",
      search: "知识",
      sinceHours: 0,
    });

    expect(result.nodes.map((item) => item.node_id)).toEqual(["a"]);
    expect(result.relations).toEqual([]);
  });

  it("keeps only edges whose endpoints survive filtering", () => {
    const result = filterGraph(nodes, relations, {
      relationType: "all",
      privacyLevel: "L3",
      minimumScore: 0,
      topicId: "",
      sourceId: "",
      search: "",
      sinceHours: 0,
    });

    expect(result.nodes.map((item) => item.node_id)).toEqual(["b"]);
    expect(result.relations).toEqual([]);
  });
});
