import type { NodeRecord, RelationRecord } from "../types";

export interface GraphFilterOptions {
  relationType: string;
  privacyLevel: string;
  minimumScore: number;
  topicId: string;
  sourceId: string;
  search: string;
  sinceHours: number;
}

export function filterGraph(
  nodes: NodeRecord[],
  relations: RelationRecord[],
  filters: GraphFilterOptions,
): { nodes: NodeRecord[]; relations: RelationRecord[] } {
  const topicsByNode = new Map<string, string[]>();
  for (const relation of relations) {
    if (relation.relation_type !== "topic_membership") continue;
    topicsByNode.set(relation.source_node_id, [
      ...(topicsByNode.get(relation.source_node_id) ?? []),
      relation.target_node_id,
    ]);
  }
  const search = filters.search.trim().toLowerCase();
  const filteredNodes = nodes.filter((node) => {
    if (filters.privacyLevel !== "all" && node.privacy_level !== filters.privacyLevel) {
      return false;
    }
    if (
      filters.topicId &&
      !(topicsByNode.get(node.node_id) ?? []).includes(filters.topicId)
    ) {
      return false;
    }
    if (
      filters.sourceId &&
      !node.source_ids.some((sourceId) =>
        sourceId.toLowerCase().includes(filters.sourceId.toLowerCase()),
      )
    ) {
      return false;
    }
    if (
      search &&
      !`${node.title} ${node.content} ${node.entity_tags.join(" ")}`
        .toLowerCase()
        .includes(search)
    ) {
      return false;
    }
    if (
      filters.sinceHours > 0 &&
      Date.now() - new Date(node.updated_at).getTime() >
        filters.sinceHours * 3_600_000
    ) {
      return false;
    }
    return true;
  });
  const ids = new Set(filteredNodes.map((node) => node.node_id));
  return {
    nodes: filteredNodes,
    relations: relations.filter(
      (relation) =>
        ids.has(relation.source_node_id) &&
        ids.has(relation.target_node_id) &&
        (filters.relationType === "all" ||
          relation.relation_type === filters.relationType) &&
        (relation.association_score ?? 0) >= filters.minimumScore,
    ),
  };
}
