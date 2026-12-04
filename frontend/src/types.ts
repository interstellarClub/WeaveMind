export type NodeStatus =
  | "active"
  | "staged"
  | "quarantined"
  | "promoted"
  | "rejected"
  | "superseded"
  | "archived";

export type RelationType =
  | "similar"
  | "complementary"
  | "tension"
  | "causal"
  | "fusible"
  | "hypernym"
  | "evolves_to"
  | "supports"
  | "contradicts"
  | "derived_from"
  | "supersedes"
  | "topic_membership";

export type NodeType =
  | "Inspiration"
  | "Idea"
  | "Viewpoint"
  | "Thought"
  | "Reference"
  | "TopicRoot";

export type RelationStatus =
  | "active"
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

export interface MaterialReference {
  material_id: string;
  object_id: string;
  url: string;
  filename: string;
  mime_type: string;
  media_type: string;
  size: number;
}

export interface MaterialAssetRecord extends MaterialReference {
  source_id: string;
  created_at: string;
  updated_at: string;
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
  material_refs: MaterialReference[];
  embedding_model: string;
  content_hash?: string | null;
  simhash64?: number | null;
  fingerprint_version?: string | null;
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
  relation_type: RelationType;
  status: RelationStatus;
  confidence: number;
  association_score?: number;
  semantic_similarity?: number;
  lexical_similarity?: number;
  topic_cohesion?: number;
  evidence_support?: number;
  graph_support?: number;
  model_confidence?: number;
  score_version?: string;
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

export interface IngestionRunRecord {
  id: string;
  node_id: string | null;
  status: string;
  pipeline_version: string;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface SourceRecord {
  id: string;
  channel: string;
  event_id: string | null;
  payload_hash: string;
  media_refs: Array<{
    object_id: string;
    filename: string;
    mime_type: string;
    size: number;
    material_id?: string;
    url?: string;
    media_type?: string;
  }>;
  raw_text: string;
  channel_metadata: Record<string, unknown>;
  received_at: string;
  created_at: string;
  latest_run: IngestionRunRecord | null;
}

export interface IngestionAccepted {
  source: SourceRecord;
  accepted: true;
}

export type TaskType = "expand" | "deepen" | "critique" | "fusion" | "research";

export interface TaskStepRecord {
  id: string;
  step_key: string;
  agent_role: string;
  status: string;
  output_ref: Record<string, unknown>;
  retry_count: number;
  started_at: string | null;
  finished_at: string | null;
  error_summary: string | null;
}

export interface TaskRecord {
  id: string;
  type: string;
  status: string;
  priority: number;
  payload_json: Record<string, unknown>;
  result_json: Record<string, unknown>;
  retry_count: number;
  max_retries: number;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  last_error_code: string | null;
  last_error_summary: string | null;
  steps: TaskStepRecord[];
}

export interface TaskDetail extends TaskRecord {
  events: EventRecord[];
}

export interface ReportRecord {
  id: string;
  task_id: string;
  title: string;
  format: string;
  status: string;
  created_at: string;
}

export interface ReportDetail extends ReportRecord {
  content: string;
  citations: Array<{
    id: string;
    source_id: string | null;
    citation_key: string;
    quote_ref: string | null;
    locator: string | null;
    citation_type: string;
  }>;
}

export interface CommitmentRecord {
  id: string;
  user_id: string;
  task_id: string | null;
  description: string;
  due_at: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface QQStatus {
  bound: boolean;
  accounts: Array<{
    binding_id: string;
    external_user_id: string;
    account_id: string;
  }>;
}

export interface TopicResolveResult {
  topic: NodeRecord;
  reused: boolean;
  linked_node_ids: string[];
}

export interface GrowthPolicy {
  max_nodes_per_run: number;
  max_relations_per_run: number;
  max_autonomous_depth: number;
  max_user_depth: number;
  min_association_score: number;
  min_value_score: number;
  max_redundancy: number;
}

export interface GrowthStatus {
  policy: GrowthPolicy;
  node_count: number;
  topic_count: number;
  relation_count: number;
  queued_tasks: number;
}

export interface QualitySummary {
  overview: GraphOverview;
  recent_relations: Array<{
    relation_id: string;
    relation_type: string;
    status: string;
    association_score: number;
    confidence: number;
    semantic_similarity: number;
    evidence_support: number;
    reason: string;
  }>;
  recent_events: Array<{
    event_id: string;
    type: string;
    timestamp: string;
    payload: Record<string, unknown>;
  }>;
}

export interface ModelStatus {
  provider_mode: string;
  model_count: number;
  cross_validation_enabled: boolean;
  models: Array<{
    name: string;
    provider: string;
    has_api_key: boolean;
  }>;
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
  layout_x?: number;
  layout_y?: number;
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

