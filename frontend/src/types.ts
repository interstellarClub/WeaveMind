export type NodeStatus =
  | "staged"
  | "quarantined"
  | "promoted"
  | "rejected"
  | "archived";

export type NodeType =
  | "Inspiration"
  | "Idea"
  | "Viewpoint"
  | "Thought"
  | "Reference";

export type RelationStatus =
  | "staged"
  | "quarantined"
  | "promoted"
  | "rejected"
  | "superseded"
  | "archived";

export interface User {
  id: string;
  username: string;
  display_name: string;
  status: string;
  created_at: string;
}

export interface NodeRecord {
  node_id: string;
  owner_id: string;
  type: NodeType;
  title: string;
  content: string;
  content_summary: string;
  entity_tags: string[];
  status: NodeStatus;
  privacy_level: string;
  source_ids: string[];
  embedding_model: string;
  created_at: string;
  updated_at: string;
  version: number;
  created_by: string;
  layout_x: number | null;
  layout_y: number | null;
}

export interface RelationRecord {
  relation_id: string;
  source_node_id: string;
  target_node_id: string;
  relation_type: string;
  status: RelationStatus;
  confidence: number;
  activity_weight: number;
  evidence_refs: string[];
  reason: string;
  created_by: string;
  created_at: string;
  updated_at: string;
  version: number;
}

export interface GraphOverview {
  node_count: number;
  relation_count: number;
  pending_nodes: number;
  pending_relations: number;
}

export interface Subgraph {
  nodes: NodeRecord[];
  relations: RelationRecord[];
  depth: number;
}

export interface PendingGovernance {
  nodes: NodeRecord[];
  relations: RelationRecord[];
}

export interface EventRecord {
  event_id: string;
  sequence: number;
  type: string;
  task_id: string | null;
  timestamp: string;
  payload: Record<string, unknown>;
}

export interface NodeCreatePayload {
  type: NodeType;
  title: string;
  content: string;
  content_summary?: string;
  entity_tags?: string[];
  status?: "staged" | "promoted";
  privacy_level?: string;
}

export interface NodeUpdatePayload {
  title?: string;
  content?: string;
  content_summary?: string;
  type?: NodeType;
  entity_tags?: string[];
  privacy_level?: string;
  expected_version: number;
  change_reason?: string;
}

export interface RelationCreatePayload {
  source_node_id: string;
  target_node_id: string;
  relation_type: string;
  reason?: string;
  confidence?: number;
  evidence_refs?: string[];
}

