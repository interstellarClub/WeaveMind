import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  BrainCircuit,
  Check,
  ChevronDown,
  Download,
  FilePlus2,
  FolderTree,
  GitMerge,
  GripHorizontal,
  LayoutDashboard,
  Library,
  Network,
  Pause,
  Paperclip,
  Play,
  Search,
  Settings2,
  Sparkles,
  SquareKanban,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { api } from "../api/client";
import GraphCanvas from "../components/GraphCanvas";
import type { View } from "../components/Sidebar";
import useDraggablePanel from "../components/useDraggablePanel";
import type { NodeRecord, RelationRecord, TaskType } from "../types";

const workflowActions: Array<{
  type: TaskType;
  label: string;
  detail: string;
  icon: typeof Sparkles;
}> = [
  { type: "expand", label: "发散", detail: "扩展新方向", icon: Sparkles },
  { type: "deepen", label: "深化", detail: "拆解机制条件", icon: BrainCircuit },
  { type: "critique", label: "批判", detail: "寻找漏洞反例", icon: Search },
  { type: "fusion", label: "融合", detail: "组合观点方案", icon: GitMerge },
  { type: "research", label: "研究", detail: "生成研究报告", icon: Activity },
];

function formatEvolutionTime(timestamp: number) {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(timestamp));
}

export default function UnifiedGraphWorkspace({
  onNavigate,
}: {
  onNavigate: (view: View) => void;
}) {
  const queryClient = useQueryClient();
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedRelationId, setSelectedRelationId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [instruction, setInstruction] = useState("围绕当前节点生成一份结构化研究报告");
  const [notice, setNotice] = useState("");
  const [showCapture, setShowCapture] = useState(false);
  const [replayTime, setReplayTime] = useState<number | null>(null);
  const [replayProgress, setReplayProgress] = useState(0);
  const [replayPlaying, setReplayPlaying] = useState(false);
  const replayTimeRef = useRef<number | null>(null);
  const replayProgressRef = useRef(0);
  const [captureText, setCaptureText] = useState("");
  const [captureFile, setCaptureFile] = useState<File | null>(null);
  const [dockVisible, setDockVisible] = useState(true);
  const dockPanel = useDraggablePanel();

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(""), 4_000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  const graph = useQuery({
    queryKey: ["full-graph"],
    queryFn: api.fullGraph,
    refetchInterval: 5_000,
  });
  const reports = useQuery({
    queryKey: ["reports"],
    queryFn: api.reports,
    refetchInterval: 4_000,
  });

  const evolutionMoments = useMemo(() => {
    const timestamps = [
      ...(graph.data?.nodes ?? []).map((node) => new Date(node.created_at).getTime()),
      ...(graph.data?.relations ?? []).map(
        (relation) => new Date(relation.created_at).getTime(),
      ),
    ].filter(Number.isFinite);
    return Array.from(new Set(timestamps)).sort((left, right) => left - right);
  }, [graph.data?.nodes, graph.data?.relations]);

  const evolutionRange = useMemo(() => {
    if (!evolutionMoments.length) return null;
    const start = evolutionMoments[0];
    const end = evolutionMoments[evolutionMoments.length - 1];
    return { end: Math.max(end, start + 1_000), start };
  }, [evolutionMoments]);

  const evolutionSignature = evolutionMoments.join(",");

  const evolutionDuration = useMemo(() => {
    return Math.min(
      18_000,
      Math.max(6_500, 3_500 + evolutionMoments.length * 850),
    );
  }, [evolutionMoments.length]);

  useEffect(() => {
    replayTimeRef.current = replayTime;
    replayProgressRef.current = replayProgress;
  }, [replayProgress, replayTime]);

  useEffect(() => {
    const moments = evolutionSignature
      ? evolutionSignature.split(",").map(Number)
      : [];
    if (!replayPlaying || !moments.length) return;
    const from =
      replayProgressRef.current >= 1 ? 0 : replayProgressRef.current;
    const startedAt = performance.now();

    const timeAtProgress = (progress: number) => {
      const scaled = progress * Math.max(moments.length - 1, 0);
      const lowerIndex = Math.floor(scaled);
      const upperIndex = Math.min(lowerIndex + 1, moments.length - 1);
      const fraction = scaled - lowerIndex;
      return (
        moments[lowerIndex] +
        (moments[upperIndex] - moments[lowerIndex]) * fraction
      );
    };

    const animate = () => {
      const elapsed = (performance.now() - startedAt) / evolutionDuration;
      const progress = Math.min(from + elapsed * (1 - from), 1);
      const nextTime = timeAtProgress(progress);
      replayProgressRef.current = progress;
      replayTimeRef.current = nextTime;
      setReplayProgress(progress);
      setReplayTime(nextTime);
      if (progress >= 1) {
        setReplayPlaying(false);
      }
    };

    const timer = window.setInterval(animate, 32);
    animate();
    return () => window.clearInterval(timer);
  }, [evolutionDuration, evolutionSignature, replayPlaying]);

  const visibleNodes = useMemo(() => {
    const nodes = graph.data?.nodes ?? [];
    if (replayTime === null) return nodes;
    return nodes.filter((node) => new Date(node.created_at).getTime() <= replayTime);
  }, [graph.data?.nodes, replayTime]);
  const visibleRelations = useMemo(() => {
    const relations = graph.data?.relations ?? [];
    if (replayTime === null) return relations;
    return relations.filter(
      (relation) => new Date(relation.created_at).getTime() <= replayTime,
    );
  }, [graph.data?.relations, replayTime]);
  const visibleIds = new Set(visibleNodes.map((node) => node.node_id));
  const shownRelations = visibleRelations.filter(
    (relation) =>
      visibleIds.has(relation.source_node_id) && visibleIds.has(relation.target_node_id),
  );
  const matchedIds = useMemo(
    () =>
      new Set(
        visibleNodes
          .filter((node) =>
            `${node.title} ${node.content} ${node.entity_tags.join(" ")}`
              .toLowerCase()
              .includes(search.toLowerCase()),
          )
          .map((node) => node.node_id),
      ),
    [visibleNodes, search],
  );
  const selectedNode = visibleNodes.find((node) => node.node_id === selectedNodeId);
  const selectedRelation = shownRelations.find(
    (relation) => relation.relation_id === selectedRelationId,
  );
  const latestReport = reports.data?.[0];
  const evolutionProgress = replayProgress;

  const startEvolution = () => {
    if (!evolutionRange) return;
    replayTimeRef.current = evolutionRange.start;
    replayProgressRef.current = 0;
    setReplayProgress(0);
    setReplayTime(evolutionRange.start);
    setReplayPlaying(true);
    setDockVisible(false);
    setSelectedNodeId(null);
    setSelectedRelationId(null);
  };

  const exitEvolution = () => {
    setReplayTime(null);
    replayTimeRef.current = null;
    replayProgressRef.current = 0;
    setReplayProgress(0);
    setReplayPlaying(false);
    setDockVisible(true);
  };

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["full-graph"] });
    void queryClient.invalidateQueries({ queryKey: ["overview"] });
    void queryClient.invalidateQueries({ queryKey: ["events"] });
    void queryClient.invalidateQueries({ queryKey: ["reports"] });
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
  };
  const startWorkflow = useMutation({
    mutationFn: (taskType: TaskType) =>
      api.createTask(
        taskType,
        selectedNodeId ?? visibleNodes[0]?.node_id ?? "",
        instruction,
      ),
    onSuccess: (task) => {
      setNotice(`已启动 ${task.type} 工作流，报告完成后会显示下载链接`);
      refresh();
    },
  });
  const capture = useMutation({
    mutationFn: () =>
      captureFile
        ? api.uploadSource(captureFile, captureText, "L1")
        : api.createSource(captureText, "L1"),
    onSuccess: () => {
      setCaptureText("");
      setCaptureFile(null);
      setShowCapture(false);
      setNotice("灵感已进入处理队列");
      refresh();
    },
  });
  const persistPosition = useMutation({
    mutationFn: ({ node, x, y }: { node: NodeRecord; x: number; y: number }) =>
      api.updateNode(node.node_id, {
        layout_x: x,
        layout_y: y,
        expected_version: node.version,
        change_reason: "图谱画布拖动布局",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["full-graph"] });
    },
  });

  return (
    <div className="unified-graph-page">
      <div className="unified-graph-topbar">
        <button className="unified-graph-brand" onClick={() => onNavigate("graph")} type="button">
          <Network size={17} />
          <span>WeaveMind</span>
        </button>
        <nav aria-label="主导航" className="unified-graph-nav">
          <button onClick={() => onNavigate("dashboard")} type="button">
            <LayoutDashboard size={14} /> 总览
          </button>
          <button onClick={() => onNavigate("tasks")} type="button">
            <SquareKanban size={14} /> 任务中心
          </button>
          <button onClick={() => onNavigate("topics")} type="button">
            <FolderTree size={14} /> 主题中心
          </button>
          <button onClick={() => onNavigate("materials")} type="button">
            <Library size={14} /> 素材库
          </button>
          <button onClick={() => onNavigate("settings")} type="button">
            <Settings2 size={14} /> 设置中心
          </button>
        </nav>
        <label className="unified-search">
          <Search size={14} />
          <input
            placeholder="搜索节点…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <button onClick={() => setShowCapture((value) => !value)} type="button">
          <FilePlus2 size={15} /> 新建灵感
        </button>
        <button
          onClick={() => {
            if (replayTime === null) startEvolution();
            else exitEvolution();
          }}
          type="button"
        >
          {replayTime === null ? <Play size={15} /> : <X size={15} />}
          {replayTime === null ? "展示演化过程" : "退出演化"}
        </button>
        {latestReport && (
          <a href={`/api/v1/reports/${latestReport.id}/download`} className="report-download">
            <Download size={14} /> 最新报告
          </a>
        )}
        <span className="unified-counts">
          {visibleNodes.length} 节点 · {shownRelations.length} 关系
        </span>
      </div>

      <GraphCanvas
        nodes={replayTime === null ? visibleNodes : (graph.data?.nodes ?? [])}
        relations={replayTime === null ? shownRelations : (graph.data?.relations ?? [])}
        selectedNodeId={selectedNodeId}
        selectedRelationId={selectedRelationId}
        evolutionDuration={evolutionDuration}
        evolutionPaused={!replayPlaying}
        isEvolution={replayTime !== null}
        onSelectNode={(nodeId) => {
          setSelectedNodeId(nodeId);
          setSelectedRelationId(null);
        }}
        onSelectRelation={(relationId) => {
          setSelectedRelationId(relationId);
          setSelectedNodeId(null);
        }}
        onPersistNodePosition={(node, x, y) => persistPosition.mutate({ node, x, y })}
      />

      {search && (
        <div className="graph-search-status">
          匹配 {matchedIds.size} 个节点
        </div>
      )}

      {replayTime !== null && (
        <div className="evolution-control">
          <div className="evolution-heading">
            <div>
              <Activity size={15} />
              <span>实时演化</span>
            </div>
            <time>{formatEvolutionTime(replayTime)}</time>
            <button
              aria-label={replayPlaying ? "暂停演化" : "继续演化"}
              onClick={() => {
                if (!replayPlaying && evolutionRange && replayTime >= evolutionRange.end) {
                  startEvolution();
                  return;
                }
                setReplayPlaying((playing) => !playing);
              }}
              type="button"
            >
              {replayPlaying ? <Pause size={13} /> : <Play size={13} />}
            </button>
          </div>
          <div
            aria-label="演化进度"
            aria-valuemax={100}
            aria-valuemin={0}
            aria-valuenow={Math.round(evolutionProgress * 100)}
            className="evolution-progress"
            role="progressbar"
          >
            <i style={{ width: `${Math.max(0, Math.min(evolutionProgress, 1)) * 100}%` }} />
          </div>
          <div className="evolution-caption">
            <span>图谱开始</span>
            <span>{formatEvolutionTime(replayTime)}</span>
          </div>
        </div>
      )}

      {dockVisible ? (
        <div
          className="graph-ai-dock"
          data-floating-panel
          style={dockPanel.style}
        >
          <div className="floating-bar-heading">
            <span className="floating-drag-handle" {...dockPanel.dragHandleProps}>
              <GripHorizontal size={14} />
              AI 工作流
            </span>
            <button
              aria-label="隐藏 AI 工作流"
              className="floating-hide-button"
              onClick={() => setDockVisible(false)}
              type="button"
            >
              <ChevronDown size={15} />
            </button>
          </div>
          <textarea
            rows={2}
            value={instruction}
            onChange={(event) => setInstruction(event.target.value)}
          />
          <div>
            {workflowActions.map(({ type, label, detail, icon: Icon }) => (
              <button
                disabled={!selectedNodeId || startWorkflow.isPending}
                key={type}
                onClick={() => startWorkflow.mutate(type)}
                title={detail}
                type="button"
              >
                <Icon size={15} />
                {label}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <button
          className="graph-dock-restore"
          onClick={() => setDockVisible(true)}
          type="button"
        >
          <Sparkles size={15} />
          AI 工作流
        </button>
      )}

      {selectedNode && (
        <FloatingNodePanel
          node={selectedNode}
          onClose={() => setSelectedNodeId(null)}
          onChanged={() => {
            setNotice("节点已更新");
            refresh();
          }}
          onDeleted={() => {
            setSelectedNodeId(null);
            setNotice("节点及连接关系已删除");
            refresh();
          }}
        />
      )}

      {selectedRelation && (
        <FloatingRelationPanel
          relation={selectedRelation}
          onClose={() => setSelectedRelationId(null)}
          onChanged={() => {
            setNotice("关系已更新");
            refresh();
          }}
        />
      )}

      {showCapture && (
        <div className="floating-capture">
          <div className="floating-panel-title">
            <strong>记录灵感</strong>
            <button onClick={() => setShowCapture(false)} type="button"><X size={15} /></button>
          </div>
          <textarea
            placeholder="输入文字，或上传文件并补充标签…"
            rows={5}
            value={captureText}
            onChange={(event) => setCaptureText(event.target.value)}
          />
          <label className="file-picker">
            <input
              accept="image/*,audio/*,video/*,.pdf,.doc,.docx,.txt,.md"
              className="file-picker-input"
              key={captureFile?.name ?? "empty-file"}
              type="file"
              onChange={(event) => setCaptureFile(event.target.files?.[0] ?? null)}
            />
            <span className="file-picker-icon"><Upload size={17} /></span>
            <span className="file-picker-copy">
              <strong>{captureFile?.name ?? "选择图片、音视频或文档"}</strong>
              <small>
                {captureFile
                  ? `${Math.max(captureFile.size / 1024, 0.1).toFixed(1)} KB`
                  : "文件会等待下一条文字或语音作为标签"}
              </small>
            </span>
            <span className="file-picker-action">
              {captureFile ? "更换" : "浏览"}
            </span>
          </label>
          {captureFile && (
            <button
              className="file-picker-clear"
              onClick={() => setCaptureFile(null)}
              type="button"
            >
              <X size={13} /> 移除附件
            </button>
          )}
          <button
            className="primary-button"
            disabled={capture.isPending || (!captureText.trim() && !captureFile)}
            onClick={() => capture.mutate()}
            type="button"
          >
            写入收件箱
          </button>
        </div>
      )}

      {notice && (
        <div aria-live="polite" className="graph-floating-notice" role="status">
          {notice}
          <button aria-label="关闭提示" onClick={() => setNotice("")} type="button">
            <X size={12} />
          </button>
        </div>
      )}
    </div>
  );
}

function FloatingNodePanel({
  node,
  onClose,
  onChanged,
  onDeleted,
}: {
  node: NodeRecord;
  onClose: () => void;
  onChanged: () => void;
  onDeleted: () => void;
}) {
  const [title, setTitle] = useState(node.title);
  const [content, setContent] = useState(node.content);
  const panelDrag = useDraggablePanel();
  useEffect(() => {
    setTitle(node.title);
    setContent(node.content);
  }, [node.node_id, node.title, node.content]);
  const update = useMutation({
    mutationFn: () =>
      api.updateNode(node.node_id, {
        title,
        content,
        expected_version: node.version,
        change_reason: "图谱画布内编辑",
      }),
    onSuccess: onChanged,
  });
  const remove = useMutation({
    mutationFn: () => api.deleteNode(node.node_id, node.version),
    onSuccess: onDeleted,
  });
  return (
    <section
      className="floating-inspector node-floating-inspector"
      data-floating-panel
      style={panelDrag.style}
    >
      <div className="floating-drag-handle" {...panelDrag.dragHandleProps}>
        <GripHorizontal size={14} />
        拖动面板
      </div>
      <div className="floating-panel-title">
        <div><span>{node.type}</span><strong>{node.status}</strong></div>
        <button aria-label="隐藏节点面板" onClick={onClose} type="button"><X size={16} /></button>
      </div>
      <input value={title} onChange={(event) => setTitle(event.target.value)} />
      <textarea rows={7} value={content} onChange={(event) => setContent(event.target.value)} />
      <div className="tag-row">{node.entity_tags.map((tag) => <span key={tag}>{tag}</span>)}</div>
      {node.material_refs.length > 0 && (
        <div className="node-material-list">
          <strong><Paperclip size={12} /> 关联素材</strong>
          {node.material_refs.map((material) => (
            <a
              href={material.url}
              key={material.material_id}
              rel="noreferrer"
              target="_blank"
            >
              <span>{material.filename}</span>
              <small>{material.media_type}</small>
            </a>
          ))}
        </div>
      )}
      <dl>
        <div><dt>版本</dt><dd>v{node.version}</dd></div>
        <div><dt>隐私</dt><dd>{node.privacy_level}</dd></div>
        <div><dt>指纹</dt><dd>{node.content_hash?.slice(0, 10) ?? "—"}</dd></div>
      </dl>
      <div className="floating-actions">
        <button className="primary-button" disabled={update.isPending} onClick={() => update.mutate()} type="button">
          <Check size={14} /> 保存
        </button>
        <button
          className="danger-button"
          disabled={node.type === "TopicRoot" || remove.isPending}
          onClick={() => remove.mutate()}
          type="button"
        >
          <Trash2 size={14} /> {node.type === "TopicRoot" ? "主题根节点受保护" : "删除"}
        </button>
      </div>
    </section>
  );
}

function FloatingRelationPanel({
  relation,
  onClose,
  onChanged,
}: {
  relation: RelationRecord;
  onClose: () => void;
  onChanged: () => void;
}) {
  const isTopicMembership = relation.relation_type === "topic_membership";
  const [relationType, setRelationType] = useState<string>(relation.relation_type);
  const [reason, setReason] = useState(relation.reason);
  const [confidence, setConfidence] = useState(relation.confidence);
  const panelDrag = useDraggablePanel();
  const update = useMutation({
    mutationFn: () =>
      api.updateRelation(relation.relation_id, {
        relation_type: relationType,
        reason,
        confidence,
        expected_version: relation.version,
        change_reason: "图谱画布内编辑关系",
      }),
    onSuccess: onChanged,
  });
  const archive = useMutation({
    mutationFn: () => api.archiveRelation(relation.relation_id, relation.version),
    onSuccess: onChanged,
  });
  return (
    <section
      className="floating-inspector relation-floating-inspector"
      data-floating-panel
      style={panelDrag.style}
    >
      <div className="floating-drag-handle" {...panelDrag.dragHandleProps}>
        <GripHorizontal size={14} />
        拖动面板
      </div>
      <div className="floating-panel-title">
        <strong>编辑关系</strong>
        <button aria-label="隐藏关系面板" onClick={onClose} type="button"><X size={16} /></button>
      </div>
      <label>
        类型
        <select
          disabled={isTopicMembership}
          value={relationType}
          onChange={(event) => setRelationType(event.target.value)}
        >
          {["similar", "complementary", "tension", "causal", "fusible", "supports", "contradicts"].map((item) => (
            <option key={item}>{item}</option>
          ))}
          {isTopicMembership && <option value="topic_membership">topic_membership</option>}
        </select>
      </label>
      <label>
        理由
        <textarea disabled={isTopicMembership} rows={4} value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      <label>
        置信度：{Math.round(confidence * 100)}%
        <input disabled={isTopicMembership} min="0" max="1" step="0.05" type="range" value={confidence} onChange={(event) => setConfidence(Number(event.target.value))} />
      </label>
      <dl>
        <div><dt>关联度</dt><dd>{(relation.association_score ?? 0).toFixed(2)}</dd></div>
        <div><dt>证据</dt><dd>{(relation.evidence_support ?? 0).toFixed(2)}</dd></div>
        <div><dt>状态</dt><dd>{relation.status}</dd></div>
      </dl>
      {!isTopicMembership && <div className="floating-actions">
        <button className="primary-button" disabled={update.isPending} onClick={() => update.mutate()} type="button">
          <Check size={14} /> 保存
        </button>
        <button className="danger-button" disabled={archive.isPending} onClick={() => archive.mutate()} type="button">
          归档关系
        </button>
      </div>}
      {isTopicMembership && <p className="settings-note">主题成员关系由主题归纳服务维护，请在主题中心调整主题归属。</p>}
    </section>
  );
}
