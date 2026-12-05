import type {
  EventRecord,
  EvolutionFrame,
  GraphOverview,
  GrowthStatus,
  GrowthSuppression,
  ModelStatus,
  ModelProviderConfig,
  IngestionAccepted,
  MaterialAssetRecord,
  CommitmentRecord,
  NodeCreatePayload,
  NodeActivity,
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
  nodeActivity: (nodeId: string) =>
    request<NodeActivity>(`/nodes/${nodeId}/activity`),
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
  assignNodeTopics: (nodeId: string, topicIds: string[], version: number) =>
    request<NodeRecord>(`/nodes/${nodeId}/topics`, {
      method: "PATCH",
      body: JSON.stringify({
        topic_ids: topicIds,
        expected_version: version,
        reason: "图谱工作台人工调整主题",
      }),
    }),
  rollbackNode: (nodeId: string, versionId: string, version: number) =>
    request<NodeRecord>(`/nodes/${nodeId}/rollback`, {
      method: "POST",
      body: JSON.stringify({
        version_id: versionId,
        expected_version: version,
        reason: "图谱工作台回滚节点版本",
      }),
    }),
  mergeNodes: (primaryNodeId: string, duplicateNodeIds: string[]) =>
    request<NodeRecord>("/nodes/merge", {
      method: "POST",
      body: JSON.stringify({
        primary_node_id: primaryNodeId,
        duplicate_node_ids: duplicateNodeIds,
        reason: "图谱工作台合并重复节点",
      }),
    }),
  splitNode: (
    nodeId: string,
    parts: Array<{ type: string; title: string; content: string }>,
  ) =>
    request<NodeRecord[]>(`/nodes/${nodeId}/split`, {
      method: "POST",
      body: JSON.stringify({ parts, reason: "图谱工作台拆分节点" }),
    }),
  subgraph: (centerNodeId: string, depth: number, includeCandidates: boolean) =>
    request<Subgraph>(
      `/graph/subgraph?center_node_id=${encodeURIComponent(centerNodeId)}` +
        `&depth=${depth}&include_candidates=${includeCandidates}`,
    ),
  fullGraph: () => request<Subgraph>("/graph/full"),
  graphEvolution: () => request<EvolutionFrame[]>("/graph/evolution?limit=500"),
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
      source_node_id?: string;
      target_node_id?: string;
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
  topic: (topicId: string) =>
    request<{ topic: NodeRecord; members: Array<Record<string, unknown>> }>(
      `/topics/${topicId}`,
    ),
  updateTopic: (
    topicId: string,
    payload: {
      title?: string;
      description?: string;
      aliases?: string[];
      quality_score?: number;
      expected_version: number;
    },
  ) =>
    request<NodeRecord>(`/topics/${topicId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  mergeTopics: (sourceTopicId: string, targetTopicId: string) =>
    request<{ topic: NodeRecord; members: Array<Record<string, unknown>> }>(
      `/topics/${sourceTopicId}/merge`,
      {
        method: "POST",
        body: JSON.stringify({
          source_topic_id: sourceTopicId,
          target_topic_id: targetTopicId,
          reason: "主题中心合并相似主题",
        }),
      },
    ),
  growthStatus: () => request<GrowthStatus>("/growth/status"),
  updateGrowthPolicy: (policy: Partial<GrowthStatus["policy"]>) =>
    request<GrowthStatus["policy"]>("/growth/policy", {
      method: "PATCH",
      body: JSON.stringify(policy),
    }),
  pauseGrowth: () =>
    request<GrowthStatus["policy"]>("/growth/pause", { method: "POST" }),
  resumeGrowth: () =>
    request<GrowthStatus["policy"]>("/growth/resume", { method: "POST" }),
  suppressedGrowth: () =>
    request<GrowthSuppression[]>("/growth/suppressed"),
  qualitySummary: () => request<QualitySummary>("/quality/summary"),
  qualitySuppressed: () =>
    request<GrowthSuppression[]>("/quality/suppressed"),
  materials: () => request<MaterialAssetRecord[]>("/materials"),
  modelStatus: () => request<ModelStatus>("/models/status"),
  modelConfig: () => request<ModelProviderConfig[]>("/models/config"),
  saveModelConfig: (models: ModelProviderConfig[]) =>
    request<ModelProviderConfig[]>("/models/config", {
      method: "PUT",
      body: JSON.stringify({ models }),
    }),
  exportData: async () => {
    const response = await fetch(`${API_PREFIX}/data/export`, {
      credentials: "same-origin",
    });
    if (!response.ok) throw new ApiError(response.status, "数据导出失败");
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `weavemind-export-${new Date().toISOString().slice(0, 10)}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  },
  anonymizeData: () =>
    request<{ ok: boolean; anonymized_sources: number }>("/data/anonymize", {
      method: "POST",
    }),
  deleteData: (userId: string) =>
    request<{ ok: boolean }>(
      `/data?confirm=${encodeURIComponent(`DELETE:${userId}`)}`,
      { method: "DELETE" },
    ),
};

