import type {
  EventRecord,
  GraphOverview,
  GrowthStatus,
  ModelStatus,
  IngestionAccepted,
  MaterialAssetRecord,
  CommitmentRecord,
  NodeCreatePayload,
  NodeRecord,
  NodeUpdatePayload,
  PendingGovernance,
  RelationCreatePayload,
  RelationRecord,
  ReportDetail,
  ReportRecord,
  QQStatus,
  SourceRecord,
  Subgraph,
  TaskDetail,
  TaskRecord,
  TaskType,
  TopicResolveResult,
  QualitySummary,
  User,
} from "../types";

const API_PREFIX = "/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(status: number, message: string, code = "request_failed", details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_PREFIX}${path}`, {
    ...init,
    headers,
    credentials: "same-origin",
  });
  if (response.status === 204) {
    return undefined as T;
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = body.error ?? {};
    throw new ApiError(
      response.status,
      error.message ?? "请求失败",
      error.code,
      error.details,
    );
  }
  return body as T;
}

export const api = {
  me: () => request<User>("/auth/me"),
  login: (username: string, password: string) =>
    request<{ user: User; expires_at: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  overview: () => request<GraphOverview>("/graph/overview"),
  nodes: (includeArchived = false) =>
    request<NodeRecord[]>(`/nodes?limit=300&include_archived=${includeArchived}`),
  node: (nodeId: string) => request<NodeRecord>(`/nodes/${nodeId}`),
  createNode: (payload: NodeCreatePayload) =>
    request<NodeRecord>("/nodes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateNode: (nodeId: string, payload: NodeUpdatePayload) =>
    request<NodeRecord>(`/nodes/${nodeId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteNode: (nodeId: string, expectedVersion: number) =>
    request<void>(
      `/nodes/${nodeId}/permanent?expected_version=${expectedVersion}`,
      { method: "DELETE" },
    ),
  subgraph: (centerNodeId: string, depth: number, includeCandidates: boolean) =>
    request<Subgraph>(
      `/graph/subgraph?center_node_id=${encodeURIComponent(centerNodeId)}` +
        `&depth=${depth}&include_candidates=${includeCandidates}`,
    ),
  fullGraph: () => request<Subgraph>("/graph/full"),
  createRelation: (payload: RelationCreatePayload) =>
    request<RelationRecord>("/relations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateRelation: (
    relationId: string,
    payload: {
      relation_type?: string;
      reason?: string;
      confidence?: number;
      expected_version: number;
      change_reason?: string;
    },
  ) =>
    request<RelationRecord>(`/relations/${relationId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  archiveRelation: (relationId: string, expectedVersion: number) =>
    request<RelationRecord>(
      `/relations/${relationId}?expected_version=${expectedVersion}`,
      { method: "DELETE" },
    ),
  pending: () => request<PendingGovernance>("/governance/pending"),
  decideNode: (nodeId: string, decision: "confirm" | "reject", version: number) =>
    request<NodeRecord>(`/governance/nodes/${nodeId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, expected_version: version }),
    }),
  decideRelation: (
    relationId: string,
    decision: "confirm" | "reject",
    version: number,
  ) =>
    request<RelationRecord>(`/governance/relations/${relationId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, expected_version: version }),
    }),
  events: (after = 0) => request<EventRecord[]>(`/events?after=${after}&limit=100`),
  sources: () => request<SourceRecord[]>("/sources"),
  createSource: (text: string, privacyLevel: string) =>
    request<IngestionAccepted>("/sources", {
      method: "POST",
      body: JSON.stringify({ text, privacy_level: privacyLevel }),
    }),
  uploadSource: (file: File, note: string, privacyLevel: string) => {
    const body = new FormData();
    body.set("file", file);
    body.set("note", note);
    body.set("privacy_level", privacyLevel);
    return request<IngestionAccepted>("/sources/upload", {
      method: "POST",
      body,
    });
  },
  tasks: () => request<TaskRecord[]>("/tasks"),
  task: (taskId: string) => request<TaskDetail>(`/tasks/${taskId}`),
  createTask: (taskType: TaskType, centerNodeId: string, inputText: string) =>
    request<TaskRecord>("/tasks", {
      method: "POST",
      body: JSON.stringify({
        task_type: taskType,
        input_text: inputText,
        context: { center_node_ids: [centerNodeId] },
      }),
    }),
  cancelTask: (taskId: string) =>
    request<TaskRecord>(`/tasks/${taskId}/cancel`, { method: "POST" }),
  retryTask: (taskId: string) =>
    request<TaskRecord>(`/tasks/${taskId}/retry`, { method: "POST" }),
  reports: () => request<ReportRecord[]>("/reports"),
  report: (reportId: string) => request<ReportDetail>(`/reports/${reportId}`),
  commitments: () => request<CommitmentRecord[]>("/commitments"),
  createCommitment: (description: string) =>
    request<CommitmentRecord>("/commitments", {
      method: "POST",
      body: JSON.stringify({ description }),
    }),
  qqStatus: () => request<QQStatus>("/integrations/qq/status"),
  createPairingCode: () =>
    request<{ code: string; expires_at: string }>("/integrations/qq/pairing-code", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  revokeQQBinding: (bindingId: string) =>
    request<void>(`/integrations/qq/${bindingId}`, { method: "DELETE" }),
  resolveTopic: (topic: string, description = "") =>
    request<TopicResolveResult>("/topics/resolve", {
      method: "POST",
      body: JSON.stringify({ topic, description, link_existing: true }),
    }),
  topics: () => request<NodeRecord[]>("/topics"),
  growthStatus: () => request<GrowthStatus>("/growth/status"),
  updateGrowthPolicy: (policy: Partial<GrowthStatus["policy"]>) =>
    request<GrowthStatus["policy"]>("/growth/policy", {
      method: "PATCH",
      body: JSON.stringify(policy),
    }),
  qualitySummary: () => request<QualitySummary>("/quality/summary"),
  materials: () => request<MaterialAssetRecord[]>("/materials"),
  modelStatus: () => request<ModelStatus>("/models/status"),
};

