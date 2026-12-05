// @vitest-environment jsdom

import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { NodeRecord, RelationRecord } from "../types";
import { I18nProvider } from "../lib/i18n";
import GraphCanvas from "./GraphCanvas";

const timestamp = new Date().toISOString();

function node(nodeId: string, title: string, x: number): NodeRecord {
  return {
    node_id: nodeId,
    owner_id: "owner",
    schema_version: 2,
    type: "Idea",
    language: "zh",
    title,
    content: `${title}内容`,
    content_summary: `${title}内容`,
    entity_tags: [],
    status: "active",
    origin: "user",
    generation_depth: 0,
    privacy_level: "L1",
    quality_score: 0.7,
    value_score: 0.7,
    novelty_score: 0.7,
    topic_fit_score: 0.7,
    manual_override: false,
    status_reason: "",
    primary_source_id: null,
    source_count: 0,
    evidence_count: 0,
    source_ids: [],
    material_refs: [],
    embedding_model: "",
    created_at: timestamp,
    updated_at: timestamp,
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
    layout_x: x,
    layout_y: 200,
    display_color: null,
    display_pinned: false,
  };
}

const relation: RelationRecord = {
  relation_id: "relation-1",
  source_node_id: "node-a",
  target_node_id: "node-b",
  relation_type: "similar",
  status: "active",
  confidence: 0.8,
  association_score: 0.7,
  activity_weight: 0,
  evidence_refs: [],
  reason: "测试关系",
  origin: "automatic",
  manual_override: false,
  created_by: "owner",
  created_at: timestamp,
  updated_at: timestamp,
  version: 1,
};

describe("GraphCanvas", () => {
  it("selects nodes, opens the node menu and selects relations", () => {
    const onSelectNode = vi.fn();
    const onSelectRelation = vi.fn();
    const onOpenNodeMenu = vi.fn();
    render(
      <I18nProvider>
        <GraphCanvas
          nodes={[node("node-a", "甲", 220), node("node-b", "乙", 520)]}
          relations={[relation]}
          selectedNodeId={null}
          onSelectNode={onSelectNode}
          onSelectRelation={onSelectRelation}
          onOpenNodeMenu={onOpenNodeMenu}
        />
      </I18nProvider>,
    );

    fireEvent.click(screen.getByText("甲"));
    expect(onSelectNode).toHaveBeenCalledWith("node-a", false);

    fireEvent.contextMenu(screen.getByText("乙"), {
      clientX: 120,
      clientY: 80,
    });
    expect(onOpenNodeMenu).toHaveBeenCalledWith(
      expect.objectContaining({ node_id: "node-b" }),
      120,
      80,
    );

    fireEvent.click(screen.getByText("similar"));
    expect(onSelectRelation).toHaveBeenCalledWith("relation-1");
  });
});
