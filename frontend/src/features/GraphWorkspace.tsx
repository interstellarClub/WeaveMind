import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Braces,
  Check,
  Filter,
  GitPullRequest,
  LocateFixed,
  Plus,
  Search,
  Sparkles,
} from "lucide-react";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../api/client";
import GraphCanvas from "../components/GraphCanvas";
import type {
  NodeRecord,
  NodeType,
  RelationCreatePayload,
  RelationRecord,
} from "../types";
import EventTimeline from "./EventTimeline";

const nodeTypes: NodeType[] = [
  "Inspiration",
  "Idea",
  "Viewpoint",
  "Thought",
  "Reference",
  "TopicRoot",
];

const relationTypes = [
  "similar",
  "complementary",
  "tension",
  "causal",
  "fusible",
  "supports",
  "contradicts",
  "derived_from",
];

export default function GraphWorkspace() {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [depth, setDepth] = useState(1);
  const [includeCandidates, setIncludeCandidates] = useState(true);
  const [search, setSearch] = useState("");
  const [showNodeForm, setShowNodeForm] = useState(false);
  const [showRelationForm, setShowRelationForm] = useState(false);
  const [notice, setNotice] = useState("");

  const nodes = useQuery({
    queryKey: ["nodes"],
    queryFn: () => api.nodes(false),
  });
  const filteredNodes = useMemo(
    () =>
      (nodes.data ?? []).filter((node) =>
        `${node.title} ${node.content} ${node.entity_tags.join(" ")}`
          .toLowerCase()
          .includes(search.toLowerCase()),
      ),
    [nodes.data, search],
  );

  useEffect(() => {
    if (!selectedId && nodes.data?.length) {
      setSelectedId(nodes.data[0].node_id);
    }
  }, [nodes.data, selectedId]);

  const subgraph = useQuery({
    queryKey: ["subgraph", selectedId, depth, includeCandidates],
    queryFn: () => api.subgraph(selectedId!, depth, includeCandidates),
    enabled: Boolean(selectedId),
  });

  const refresh = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["nodes"] });
    void queryClient.invalidateQueries({ queryKey: ["subgraph"] });
    void queryClient.invalidateQueries({ queryKey: ["overview"] });
    void queryClient.invalidateQueries({ queryKey: ["pending"] });
    void queryClient.invalidateQueries({ queryKey: ["events"] });
  }, [queryClient]);

  const createNode = useMutation({
    mutationFn: api.createNode,
    onSuccess: (node) => {
      setSelectedId(node.node_id);
      setShowNodeForm(false);
      setNotice("节点已写入图谱");
      refresh();
    },
  });
  const createRelation = useMutation({
    mutationFn: api.createRelation,
    onSuccess: () => {
      setShowRelationForm(false);
      setNotice("候选关系已创建，等待治理确认");
      refresh();
    },
  });
  const selectedNode =
    subgraph.data?.nodes.find((node) => node.node_id === selectedId) ??
    nodes.data?.find((node) => node.node_id === selectedId);

  const onSelectNode = useCallback((nodeId: string) => {
    setSelectedId(nodeId);
    setNotice("");
  }, []);

  return (
    <div className="page graph-page">
      <header className="workspace-toolbar">
        <div>
          <p className="section-kicker">GRAPH WORKSPACE</p>
          <h1>灵感图谱</h1>
        </div>
        <div className="toolbar-actions">
          <label className="search-box">
            <Search size={15} />
            <input
              placeholder="搜索节点、标签"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          <button className="secondary-button" onClick={() => setShowRelationForm(true)} type="button">
            <GitPullRequest size={16} />
            新建关系
          </button>
          <button className="primary-button" onClick={() => setShowNodeForm(true)} type="button">
            <Plus size={16} />
            新建节点
          </button>
        </div>
      </header>

      <div className="workspace-grid">
        <aside className="node-rail panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">LOCAL ATLAS</p>
              <h2>节点索引</h2>
            </div>
            <span className="small-count">{filteredNodes.length}</span>
          </div>
          <div className="node-list">
            {filteredNodes.map((node) => (
              <button
                className={selectedId === node.node_id ? "node-row selected" : "node-row"}
                key={node.node_id}
                onClick={() => setSelectedId(node.node_id)}
                type="button"
              >
                <i className={`node-type ${node.type.toLowerCase()}`} />
                <div>
                  <strong>{node.title}</strong>
                  <span>
                    {node.type} · {node.status}
                  </span>
                </div>
              </button>
            ))}
          </div>
        </aside>

        <section className="graph-stage">
          <div className="graph-controls">
            <span>
              <Filter size={14} />
              深度
              <select value={depth} onChange={(event) => setDepth(Number(event.target.value))}>
                <option value={0}>0</option>
                <option value={1}>1</option>
                <option value={2}>2</option>
                <option value={3}>3</option>
              </select>
            </span>
            <label>
              <input
                checked={includeCandidates}
                onChange={(event) => setIncludeCandidates(event.target.checked)}
                type="checkbox"
              />
              显示候选
            </label>
            <span className="graph-count">
              {subgraph.data?.nodes.length ?? 0} 节点 ·{" "}
              {subgraph.data?.relations.length ?? 0} 关系
            </span>
          </div>
          {selectedId ? (
            <GraphCanvas
              nodes={subgraph.data?.nodes ?? []}
              relations={subgraph.data?.relations ?? []}
              selectedNodeId={selectedId}
              onSelectNode={onSelectNode}
            />
          ) : (
            <div className="graph-empty">
              <LocateFixed size={26} />
              <h2>从一个灵感开始</h2>
              <p>创建第一个节点，图谱会随后续检索和治理持续生长。</p>
              <button className="primary-button" onClick={() => setShowNodeForm(true)} type="button">
                <Plus size={16} />
                创建节点
              </button>
            </div>
          )}
          {notice && <div className="toast">{notice}</div>}
        </section>

        <aside className="inspector">
          {selectedNode ? (
            <NodeInspector
              node={selectedNode}
              onUpdated={() => {
                setNotice("节点已更新并记录版本");
                refresh();
              }}
              relations={subgraph.data?.relations ?? []}
            />
          ) : (
            <section className="panel empty-inspector">
              <Braces size={22} />
              <h2>节点详情</h2>
              <p>在画布或左侧索引中选择一个节点。</p>
            </section>
          )}
          <EventTimeline compact />
        </aside>
      </div>

      {showNodeForm && (
        <NodeForm
          busy={createNode.isPending}
          error={createNode.error?.message}
          onClose={() => setShowNodeForm(false)}
          onSubmit={(payload) => createNode.mutate(payload)}
        />
      )}
      {showRelationForm && (
        <RelationForm
          busy={createRelation.isPending}
          error={createRelation.error?.message}
          nodes={nodes.data ?? []}
          defaultSource={selectedId ?? undefined}
          onClose={() => setShowRelationForm(false)}
          onSubmit={(payload) => createRelation.mutate(payload)}
        />
      )}
    </div>
  );
}

function NodeInspector({
  node,
  relations,
  onUpdated,
}: {
  node: NodeRecord;
  relations: RelationRecord[];
  onUpdated: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(node.title);
  const [content, setContent] = useState(node.content);
  useEffect(() => {
    setTitle(node.title);
    setContent(node.content);
    setEditing(false);
  }, [node.node_id, node.version, node.title, node.content]);

  const update = useMutation({
    mutationFn: () =>
      api.updateNode(node.node_id, {
        title,
        content,
        expected_version: node.version,
        change_reason: "Web 工作台手动编辑",
      }),
    onSuccess: onUpdated,
  });

  return (
    <section className="panel inspector-panel">
      <div className="node-type-line">
        <span>{node.type}</span>
        <span className={`status-pill ${node.status}`}>{node.status}</span>
      </div>
      {editing ? (
        <div className="edit-stack">
          <input value={title} onChange={(event) => setTitle(event.target.value)} />
          <textarea
            rows={8}
            value={content}
            onChange={(event) => setContent(event.target.value)}
          />
          <div className="form-actions">
            <button className="text-button" onClick={() => setEditing(false)} type="button">
              取消
            </button>
            <button
              className="primary-button"
              disabled={update.isPending}
              onClick={() => update.mutate()}
              type="button"
            >
              <Check size={15} />
              保存版本
            </button>
          </div>
        </div>
      ) : (
        <>
          <h2>{node.title}</h2>
          <p className="node-content">{node.content}</p>
          <div className="tag-row">
            {node.entity_tags.map((tag) => (
              <span key={tag}>{tag}</span>
            ))}
          </div>
          <button className="secondary-button full-width" onClick={() => setEditing(true)} type="button">
            编辑节点
          </button>
        </>
      )}
      <dl className="node-meta">
        <div>
          <dt>隐私等级</dt>
          <dd>{node.privacy_level}</dd>
        </div>
        <div>
          <dt>版本</dt>
          <dd>v{node.version}</dd>
        </div>
        <div>
          <dt>关系</dt>
          <dd>{relations.length}</dd>
        </div>
      </dl>
      <div className="relation-mini-list">
        {relations.slice(0, 5).map((relation) => (
          <div key={relation.relation_id}>
            <span>{relation.relation_type}</span>
            <small>
              {(relation.association_score ?? 0).toFixed(2)} /{" "}
              {relation.confidence.toFixed(2)}
            </small>
            <code>{relation.status}</code>
          </div>
        ))}
      </div>
      <div className="ai-actions">
        <p className="section-kicker">AI ACTIONS</p>
        <button disabled type="button">
          <Sparkles size={15} />
          发散与深化
          <ArrowRight size={14} />
        </button>
        <small>任务编排将在阶段 5 接入</small>
      </div>
    </section>
  );
}

function NodeForm({
  busy,
  error,
  onClose,
  onSubmit,
}: {
  busy: boolean;
  error?: string;
  onClose: () => void;
  onSubmit: (payload: {
    type: NodeType;
    title: string;
    content: string;
    entity_tags: string[];
    privacy_level: string;
  }) => void;
}) {
  const [type, setType] = useState<NodeType>("Inspiration");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [tags, setTags] = useState("");
  const [privacy, setPrivacy] = useState("L1");

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit({
      type,
      title,
      content,
      entity_tags: tags.split(/[,，]/).map((tag) => tag.trim()).filter(Boolean),
      privacy_level: privacy,
    });
  }

  return (
    <Modal title="创建知识节点" onClose={onClose}>
      <form className="modal-form" onSubmit={submit}>
        <div className="two-column">
          <label>
            类型
            <select value={type} onChange={(event) => setType(event.target.value as NodeType)}>
              {nodeTypes.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label>
            隐私等级
            <select value={privacy} onChange={(event) => setPrivacy(event.target.value)}>
              <option>L0</option>
              <option>L1</option>
              <option>L2</option>
              <option>L3</option>
            </select>
          </label>
        </div>
        <label>
          标题
          <input required value={title} onChange={(event) => setTitle(event.target.value)} />
        </label>
        <label>
          内容
          <textarea
            required
            rows={7}
            value={content}
            onChange={(event) => setContent(event.target.value)}
          />
        </label>
        <label>
          标签
          <input
            placeholder="用逗号分隔"
            value={tags}
            onChange={(event) => setTags(event.target.value)}
          />
        </label>
        {error && <p className="form-error">{error}</p>}
        <div className="form-actions">
          <button className="text-button" onClick={onClose} type="button">
            取消
          </button>
          <button className="primary-button" disabled={busy} type="submit">
            {busy ? "正在写入…" : "写入图谱"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function RelationForm({
  nodes,
  defaultSource,
  busy,
  error,
  onClose,
  onSubmit,
}: {
  nodes: NodeRecord[];
  defaultSource?: string;
  busy: boolean;
  error?: string;
  onClose: () => void;
  onSubmit: (payload: RelationCreatePayload) => void;
}) {
  const [source, setSource] = useState(defaultSource ?? nodes[0]?.node_id ?? "");
  const [target, setTarget] = useState(nodes.find((node) => node.node_id !== defaultSource)?.node_id ?? "");
  const [relationType, setRelationType] = useState("complementary");
  const [reason, setReason] = useState("");
  const [confidence, setConfidence] = useState(0.7);

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit({
      source_node_id: source,
      target_node_id: target,
      relation_type: relationType,
      reason,
      confidence,
    });
  }

  return (
    <Modal title="创建候选关系" onClose={onClose}>
      <form className="modal-form" onSubmit={submit}>
        <label>
          起点节点
          <select value={source} onChange={(event) => setSource(event.target.value)}>
            {nodes.map((node) => (
              <option key={node.node_id} value={node.node_id}>
                {node.title}
              </option>
            ))}
          </select>
        </label>
        <label>
          目标节点
          <select value={target} onChange={(event) => setTarget(event.target.value)}>
            {nodes
              .filter((node) => node.node_id !== source)
              .map((node) => (
                <option key={node.node_id} value={node.node_id}>
                  {node.title}
                </option>
              ))}
          </select>
        </label>
        <div className="two-column">
          <label>
            关系类型
            <select value={relationType} onChange={(event) => setRelationType(event.target.value)}>
              {relationTypes.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label>
            置信度：{Math.round(confidence * 100)}%
            <input
              min="0"
              max="1"
              step="0.05"
              type="range"
              value={confidence}
              onChange={(event) => setConfidence(Number(event.target.value))}
            />
          </label>
        </div>
        <label>
          判断理由
          <textarea rows={4} value={reason} onChange={(event) => setReason(event.target.value)} />
        </label>
        {error && <p className="form-error">{error}</p>}
        <div className="form-actions">
          <button className="text-button" onClick={onClose} type="button">
            取消
          </button>
          <button className="primary-button" disabled={busy || !target} type="submit">
            {busy ? "正在创建…" : "创建候选关系"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: React.ReactNode;
  onClose: () => void;
}) {
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <section className="modal" onMouseDown={(event) => event.stopPropagation()}>
        <div className="modal-heading">
          <div>
            <p className="section-kicker">GRAPH INPUT</p>
            <h2>{title}</h2>
          </div>
          <button className="icon-button" onClick={onClose} type="button">
            ×
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}

