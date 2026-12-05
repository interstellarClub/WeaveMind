import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  BrainCircuit,
  Check,
  ChevronDown,
  Download,
  FilePlus2,
  Filter,
  FolderTree,
  GitMerge,
  GripHorizontal,
  LayoutDashboard,
  Link2,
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
import { filterGraph } from "../lib/graphView";
import { LanguageToggle, useI18n, workflowLabelKey } from "../lib/i18n";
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
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedNodeIds, setSelectedNodeIds] = useState<string[]>([]);
  const [selectedRelationId, setSelectedRelationId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [instruction, setInstruction] = useState("");
  const [notice, setNotice] = useState("");
  const [showCapture, setShowCapture] = useState(false);
  const [replayTime, setReplayTime] = useState<number | null>(null);
  const [replayFrameIndex, setReplayFrameIndex] = useState<number | null>(null);
  const [replayProgress, setReplayProgress] = useState(0);
  const [replayPlaying, setReplayPlaying] = useState(false);
  const replayTimeRef = useRef<number | null>(null);
  const replayProgressRef = useRef(0);
  const [captureText, setCaptureText] = useState("");
  const [captureFile, setCaptureFile] = useState<File | null>(null);
  const [dockVisible, setDockVisible] = useState(true);
  const [showFilters, setShowFilters] = useState(false);
  const [relationFilter, setRelationFilter] = useState("all");
  const [privacyFilter, setPrivacyFilter] = useState("all");
  const [minScore, setMinScore] = useState(0);
  const [topicFilter, setTopicFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [sinceHours, setSinceHours] = useState(0);
  const [contextMenu, setContextMenu] = useState<{
    node: NodeRecord;
    x: number;
    y: number;
  } | null>(null);
  const [connectSourceId, setConnectSourceId] = useState<string | null>(null);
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
  const evolution = useQuery({
    queryKey: ["graph-evolution"],
    queryFn: api.graphEvolution,
    enabled: replayTime !== null,
  });

  const evolutionDuration = useMemo(() => {
    return Math.min(
      18_000,
      Math.max(6_500, 3_500 + (evolution.data?.length ?? 0) * 650),
    );
  }, [evolution.data?.length]);

  useEffect(() => {
    replayTimeRef.current = replayTime;
    replayProgressRef.current = replayProgress;
  }, [replayProgress, replayTime]);

  useEffect(() => {
    const frames = evolution.data ?? [];
    if (!replayPlaying || !frames.length) return;
    const from =
      replayProgressRef.current >= 1 ? 0 : replayProgressRef.current;
    const startedAt = performance.now();

    const animate = () => {
      const elapsed = (performance.now() - startedAt) / evolutionDuration;
      const progress = Math.min(from + elapsed * (1 - from), 1);
      const frameIndex = Math.min(
        frames.length - 1,
        Math.round(progress * (frames.length - 1)),
      );
      const nextTime = new Date(frames[frameIndex].timestamp).getTime();
      replayProgressRef.current = progress;
      replayTimeRef.current = nextTime;
      setReplayProgress(progress);
      setReplayTime(nextTime);
      setReplayFrameIndex(frameIndex);
      if (progress >= 1) {
        setReplayPlaying(false);
      }
    };

    const timer = window.setInterval(animate, 32);
    animate();
    return () => window.clearInterval(timer);
  }, [evolution.data, evolutionDuration, replayPlaying]);

  const visibleNodes = useMemo(() => {
    if (replayFrameIndex !== null) {
      return evolution.data?.[replayFrameIndex]?.nodes ?? [];
    }
    const nodes = graph.data?.nodes ?? [];
    return nodes;
  }, [evolution.data, graph.data?.nodes, replayFrameIndex]);
  const visibleRelations = useMemo(() => {
    if (replayFrameIndex !== null) {
      return evolution.data?.[replayFrameIndex]?.relations ?? [];
    }
    const relations = graph.data?.relations ?? [];
    return relations;
  }, [evolution.data, graph.data?.relations, replayFrameIndex]);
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
  const displayedGraph = useMemo(
    () =>
      filterGraph(visibleNodes, shownRelations, {
        relationType: relationFilter,
        privacyLevel: privacyFilter,
        minimumScore: minScore,
        topicId: topicFilter,
        sourceId: sourceFilter,
        search,
        sinceHours,
      }),
    [
      minScore,
      privacyFilter,
      relationFilter,
      search,
      sinceHours,
      shownRelations,
      sourceFilter,
      topicFilter,
      visibleNodes,
    ],
  );
  const displayedNodes = displayedGraph.nodes;
  const displayedRelations = displayedGraph.relations;
  const topicIdsByNode = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const relation of shownRelations) {
      if (relation.relation_type !== "topic_membership") continue;
      map.set(relation.source_node_id, [
        ...(map.get(relation.source_node_id) ?? []),
        relation.target_node_id,
      ]);
    }
    return map;
  }, [shownRelations]);
  const latestReport = reports.data?.[0];
  const currentEvolutionFrame =
    replayFrameIndex === null
      ? null
      : evolution.data?.[replayFrameIndex] ?? null;
  const evolutionProgress = replayProgress;

  const startEvolution = () => {
    const begin = (frames: typeof evolution.data) => {
      if (!frames?.length) {
        setNotice(t("暂无可回放的持久化演化事件"));
        return;
      }
      const timestamp = new Date(frames[0].timestamp).getTime();
      replayTimeRef.current = timestamp;
      replayProgressRef.current = 0;
      setReplayProgress(0);
      setReplayTime(timestamp);
      setReplayFrameIndex(0);
      setReplayPlaying(true);
      setDockVisible(false);
      setSelectedNodeId(null);
      setSelectedNodeIds([]);
      setSelectedRelationId(null);
    };
    if (evolution.data) begin(evolution.data);
    else void evolution.refetch().then((result) => begin(result.data));
  };

  const exitEvolution = () => {
    setReplayTime(null);
    setReplayFrameIndex(null);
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
        instruction || t("围绕当前节点生成一份结构化研究报告"),
      ),
    onSuccess: (task) => {
      setNotice(
        t("已启动 {type} 工作流，报告完成后会显示下载链接", {
          type: t(workflowLabelKey(task.type)),
        }),
      );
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
      setNotice(t("灵感已进入处理队列"));
      refresh();
    },
  });
  const connectRelation = useMutation({
    mutationFn: (targetNodeId: string) =>
      api.createRelation({
        source_node_id: connectSourceId ?? "",
        target_node_id: targetNodeId,
        relation_type: "similar",
        reason: t("用户在星云画布上手动建立关系"),
        confidence: 0.7,
        origin: "manual",
        manual_override: true,
      }),
    onSuccess: () => {
      setConnectSourceId(null);
      setNotice(t("关系已建立，可点击边继续编辑"));
      refresh();
    },
  });
  const mergeSelected = useMutation({
    mutationFn: () =>
      api.mergeNodes(selectedNodeIds[0], selectedNodeIds.slice(1)),
    onSuccess: (node) => {
      setSelectedNodeIds([node.node_id]);
      setSelectedNodeId(node.node_id);
      setNotice(t("所选节点已合并"));
      refresh();
    },
  });
  const splitSelected = useMutation({
    mutationFn: (node: NodeRecord) => {
      const title = window.prompt(t("拆分后的新节点标题"), `${node.title} · ${t("分支")}`);
      if (!title) throw new Error(t("已取消拆分"));
      return api.splitNode(node.node_id, [
        {
          type: node.type,
          title,
          content: t("从“{title}”拆分出的独立方向。", { title: node.title }),
        },
        {
          type: "Thought",
          title: `${node.title} · ${t("另一方向")}`,
          content: t("请编辑这一拆分方向的具体内容。"),
        },
      ]);
    },
    onSuccess: () => {
      setNotice(t("节点已拆分并保留版本历史"));
      refresh();
    },
  });
  const persistPosition = useMutation({
    mutationFn: ({ node, x, y }: { node: NodeRecord; x: number; y: number }) =>
      api.updateNode(node.node_id, {
        layout_x: x,
        layout_y: y,
        expected_version: node.version,
        change_reason: t("图谱画布拖动布局"),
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
        <nav aria-label={t("主导航")} className="unified-graph-nav">
          <button onClick={() => onNavigate("dashboard")} type="button">
            <LayoutDashboard size={14} /> {t("总览")}
          </button>
          <button onClick={() => onNavigate("tasks")} type="button">
            <SquareKanban size={14} /> {t("任务中心")}
          </button>
          <button onClick={() => onNavigate("topics")} type="button">
            <FolderTree size={14} /> {t("主题中心")}
          </button>
          <button onClick={() => onNavigate("materials")} type="button">
            <Library size={14} /> {t("素材库")}
          </button>
          <button onClick={() => onNavigate("settings")} type="button">
            <Settings2 size={14} /> {t("设置中心")}
          </button>
        </nav>
        <label className="unified-search">
          <Search size={14} />
          <input
            placeholder={t("搜索节点…")}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <button onClick={() => setShowCapture((value) => !value)} type="button">
          <FilePlus2 size={15} /> {t("新建灵感")}
        </button>
        <button
          className={showFilters ? "active-filter-button" : ""}
          onClick={() => setShowFilters((value) => !value)}
          type="button"
        >
          <Filter size={15} /> {t("筛选")}
        </button>
        <button
          onClick={() => {
            if (replayTime === null) startEvolution();
            else exitEvolution();
          }}
          type="button"
        >
          {replayTime === null ? <Play size={15} /> : <X size={15} />}
          {replayTime === null ? t("展示演化过程") : t("退出演化")}
        </button>
        {latestReport && (
          <a href={`/api/v1/reports/${latestReport.id}/download`} className="report-download">
            <Download size={14} /> {t("最新报告")}
          </a>
        )}
        <LanguageToggle compact />
        <span className="unified-counts">
          {t("{nodes} 节点 · {relations} 关系", {
            nodes: displayedNodes.length,
            relations: displayedRelations.length,
          })}
        </span>
      </div>

      {showFilters && (
        <div className="graph-filter-popover" data-floating-panel>
          <label>
            {t("关系类型")}
            <select value={relationFilter} onChange={(event) => setRelationFilter(event.target.value)}>
              <option value="all">{t("全部")}</option>
              {Array.from(new Set(shownRelations.map((item) => item.relation_type))).map((type) => (
                <option key={type} value={type}>{type}</option>
              ))}
            </select>
          </label>
          <label>
            {t("隐私等级")}
            <select value={privacyFilter} onChange={(event) => setPrivacyFilter(event.target.value)}>
              <option value="all">{t("全部")}</option>
              {["L0", "L1", "L2", "L3"].map((level) => (
                <option key={level} value={level}>{level}</option>
              ))}
            </select>
          </label>
          <label>
            {t("最低关联度 {score}", { score: minScore.toFixed(2) })}
            <input
              max="1"
              min="0"
              onChange={(event) => setMinScore(Number(event.target.value))}
              step="0.05"
              type="range"
              value={minScore}
            />
          </label>
          <label>
            {t("主题")}
            <select value={topicFilter} onChange={(event) => setTopicFilter(event.target.value)}>
              <option value="">{t("全部主题")}</option>
              {visibleNodes.filter((node) => node.type === "TopicRoot").map((topic) => (
                <option key={topic.node_id} value={topic.node_id}>{topic.title}</option>
              ))}
            </select>
          </label>
          <label>
            {t("来源 ID")}
            <input
              onChange={(event) => setSourceFilter(event.target.value)}
              placeholder={t("输入来源 ID")}
              value={sourceFilter}
            />
          </label>
          <label>
            {t("更新时间")}
            <select value={sinceHours} onChange={(event) => setSinceHours(Number(event.target.value))}>
              <option value={0}>{t("全部时间")}</option>
              <option value={24}>{t("最近 24 小时")}</option>
              <option value={168}>{t("最近 7 天")}</option>
              <option value={720}>{t("最近 30 天")}</option>
            </select>
          </label>
        </div>
      )}

      <GraphCanvas
        nodes={
          replayFrameIndex === null ? displayedNodes : visibleNodes
        }
        relations={
          replayFrameIndex === null ? displayedRelations : visibleRelations
        }
        selectedNodeId={selectedNodeId}
        selectedNodeIds={selectedNodeIds}
        selectedRelationId={selectedRelationId}
        connectSourceId={connectSourceId}
        evolutionDuration={evolutionDuration}
        evolutionPaused={!replayPlaying}
        isEvolution={replayFrameIndex !== null}
        onSelectNode={(nodeId, additive = false) => {
          setSelectedNodeId(nodeId);
          setSelectedRelationId(null);
          setSelectedNodeIds((current) =>
            additive
              ? current.includes(nodeId)
                ? current.filter((item) => item !== nodeId)
                : [...current, nodeId]
              : [nodeId],
          );
        }}
        onSelectNodes={(nodeIds) => {
          setSelectedNodeIds(nodeIds);
          setSelectedNodeId(nodeIds[0] ?? null);
          setSelectedRelationId(null);
        }}
        onConnectTarget={(nodeId) => connectRelation.mutate(nodeId)}
        onOpenNodeMenu={(node, x, y) => setContextMenu({ node, x, y })}
        onSelectRelation={(relationId) => {
          setSelectedRelationId(relationId);
          setSelectedNodeId(null);
        }}
        onPersistNodePosition={(node, x, y) => persistPosition.mutate({ node, x, y })}
      />

      {connectSourceId && (
        <div className="graph-connect-mode">
          <Link2 size={15} />
          {t("请点击目标节点以建立关系")}
          <button onClick={() => setConnectSourceId(null)} type="button">{t("取消")}</button>
        </div>
      )}

      {contextMenu && (
        <div
          className="graph-context-menu"
          data-floating-panel
          style={{ left: contextMenu.x, top: contextMenu.y }}
        >
          <strong>{contextMenu.node.title}</strong>
          <button
            onClick={() => {
              setSelectedNodeId(contextMenu.node.node_id);
              setSelectedNodeIds([contextMenu.node.node_id]);
              setContextMenu(null);
            }}
            type="button"
          >
            {t("编辑节点")}
          </button>
          <button
            onClick={() => {
              setConnectSourceId(contextMenu.node.node_id);
              setNotice(t("已进入连线模式，请选择目标节点"));
              setContextMenu(null);
            }}
            type="button"
          >
            {t("从此节点建立关系")}
          </button>
          <button
            disabled={selectedNodeIds.length < 2}
            onClick={() => mergeSelected.mutate()}
            type="button"
          >
            {t("合并已选节点")}
          </button>
          <button
            disabled={splitSelected.isPending}
            onClick={() => splitSelected.mutate(contextMenu.node)}
            type="button"
          >
            {t("拆分节点")}
          </button>
          <button onClick={() => setContextMenu(null)} type="button">{t("关闭")}</button>
        </div>
      )}

      {search && (
        <div className="graph-search-status">
          {t("匹配 {count} 个节点", { count: matchedIds.size })}
        </div>
      )}

      {replayTime !== null && (
        <div className="evolution-control">
          <div className="evolution-heading">
            <div>
              <Activity size={15} />
              <span>{t("实时演化")}</span>
            </div>
            <time>{formatEvolutionTime(replayTime)}</time>
            <button
              aria-label={replayPlaying ? t("暂停演化") : t("继续演化")}
              onClick={() => {
                if (!replayPlaying && replayProgress >= 1) {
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
            aria-label={t("演化进度")}
            aria-valuemax={100}
            aria-valuemin={0}
            aria-valuenow={Math.round(evolutionProgress * 100)}
            className="evolution-progress"
            role="progressbar"
          >
            <i style={{ width: `${Math.max(0, Math.min(evolutionProgress, 1)) * 100}%` }} />
          </div>
          <div className="evolution-caption">
            <span>{currentEvolutionFrame ? t(currentEvolutionFrame.summary) : t("图谱开始")}</span>
            <span>
              {replayTime === null ? "" : formatEvolutionTime(replayTime)}
            </span>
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
              {t("AI 工作流")}
            </span>
            <button
              aria-label={t("隐藏 AI 工作流")}
              className="floating-hide-button"
              onClick={() => setDockVisible(false)}
              type="button"
            >
              <ChevronDown size={15} />
            </button>
          </div>
          <textarea
            placeholder={t("围绕当前节点生成一份结构化研究报告")}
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
                title={t(detail)}
                type="button"
              >
                <Icon size={15} />
                {t(label)}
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
          {t("AI 工作流")}
        </button>
      )}

      {selectedNode && (
        <FloatingNodePanel
          node={selectedNode}
          topicIds={topicIdsByNode.get(selectedNode.node_id) ?? []}
          onClose={() => {
            setSelectedNodeId(null);
            setSelectedNodeIds([]);
          }}
          onChanged={() => {
            setNotice(t("节点已更新"));
            refresh();
          }}
          onDeleted={() => {
            setSelectedNodeId(null);
            setSelectedNodeIds([]);
            setNotice(t("节点及连接关系已删除"));
            refresh();
          }}
        />
      )}

      {selectedRelation && (
        <FloatingRelationPanel
          relation={selectedRelation}
          onClose={() => setSelectedRelationId(null)}
          onChanged={() => {
            setNotice(t("关系已更新"));
            refresh();
          }}
        />
      )}

      {showCapture && (
        <div className="floating-capture">
          <div className="floating-panel-title">
            <strong>{t("记录灵感")}</strong>
            <button onClick={() => setShowCapture(false)} type="button"><X size={15} /></button>
          </div>
          <textarea
            placeholder={t("输入文字，或上传文件并补充标签…")}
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
              <strong>{captureFile?.name ?? t("选择图片、音视频或文档")}</strong>
              <small>
                {captureFile
                  ? `${Math.max(captureFile.size / 1024, 0.1).toFixed(1)} KB`
                  : t("文件会等待下一条文字或语音作为标签")}
              </small>
            </span>
            <span className="file-picker-action">
              {captureFile ? t("更换") : t("浏览")}
            </span>
          </label>
          {captureFile && (
            <button
              className="file-picker-clear"
              onClick={() => setCaptureFile(null)}
              type="button"
            >
              <X size={13} /> {t("移除附件")}
            </button>
          )}
          <button
            className="primary-button"
            disabled={capture.isPending || (!captureText.trim() && !captureFile)}
            onClick={() => capture.mutate()}
            type="button"
          >
            {t("写入收件箱")}
          </button>
        </div>
      )}

      {notice && (
        <div aria-live="polite" className="graph-floating-notice" role="status">
          {notice}
          <button aria-label={t("关闭提示")} onClick={() => setNotice("")} type="button">
            <X size={12} />
          </button>
        </div>
      )}
    </div>
  );
}

function FloatingNodePanel({
  node,
  topicIds,
  onClose,
  onChanged,
  onDeleted,
}: {
  node: NodeRecord;
  topicIds: string[];
  onClose: () => void;
  onChanged: () => void;
  onDeleted: () => void;
}) {
  const { t } = useI18n();
  const [title, setTitle] = useState(node.title);
  const [content, setContent] = useState(node.content);
  const [assignedTopicIds, setAssignedTopicIds] = useState(topicIds);
  const panelDrag = useDraggablePanel();
  useEffect(() => {
    setTitle(node.title);
    setContent(node.content);
  }, [node.node_id, node.title, node.content]);
  useEffect(() => {
    setAssignedTopicIds(topicIds);
  }, [topicIds]);
  const update = useMutation({
    mutationFn: () =>
      api.updateNode(node.node_id, {
        title,
        content,
        expected_version: node.version,
        change_reason: t("图谱画布内编辑"),
      }),
    onSuccess: onChanged,
  });
  const remove = useMutation({
    mutationFn: () => api.deleteNode(node.node_id, node.version),
    onSuccess: onDeleted,
  });
  const activity = useQuery({
    queryKey: ["node-activity", node.node_id],
    queryFn: () => api.nodeActivity(node.node_id),
  });
  const rollback = useMutation({
    mutationFn: (versionId: string) =>
      api.rollbackNode(node.node_id, versionId, node.version),
    onSuccess: onChanged,
  });
  const topics = useQuery({ queryKey: ["topics"], queryFn: api.topics });
  const assignTopics = useMutation({
    mutationFn: () =>
      api.assignNodeTopics(node.node_id, assignedTopicIds, node.version),
    onSuccess: onChanged,
  });
  return (
    <section
      className="floating-inspector node-floating-inspector"
      data-floating-panel
      style={panelDrag.style}
    >
      <div className="floating-drag-handle" {...panelDrag.dragHandleProps}>
        <GripHorizontal size={14} />
        {t("拖动面板")}
      </div>
      <div className="floating-panel-title">
        <div><span>{node.type}</span><strong>{node.status}</strong></div>
        <button aria-label={t("隐藏节点面板")} onClick={onClose} type="button"><X size={16} /></button>
      </div>
      <input value={title} onChange={(event) => setTitle(event.target.value)} />
      <textarea rows={7} value={content} onChange={(event) => setContent(event.target.value)} />
      <div className="tag-row">{node.entity_tags.map((tag) => <span key={tag}>{tag}</span>)}</div>
      {node.material_refs.length > 0 && (
        <div className="node-material-list">
          <strong><Paperclip size={12} /> {t("关联素材")}</strong>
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
      <div className="node-topic-editor">
        <strong>{t("主题归属（最多三个）")}</strong>
        {(topics.data ?? []).map((topic) => (
          <label key={topic.node_id}>
            <input
              checked={assignedTopicIds.includes(topic.node_id)}
              disabled={
                !assignedTopicIds.includes(topic.node_id) &&
                assignedTopicIds.length >= 3
              }
              onChange={(event) =>
                setAssignedTopicIds((current) =>
                  event.target.checked
                    ? [...current, topic.node_id]
                    : current.filter((item) => item !== topic.node_id),
                )
              }
              type="checkbox"
            />
            {topic.title}
          </label>
        ))}
        <button
          className="text-button"
          disabled={assignTopics.isPending}
          onClick={() => assignTopics.mutate()}
          type="button"
        >
          {t("保存主题归属")}
        </button>
      </div>
      <dl>
        <div><dt>{t("版本")}</dt><dd>v{node.version}</dd></div>
        <div><dt>{t("隐私")}</dt><dd>{node.privacy_level}</dd></div>
        <div><dt>{t("指纹")}</dt><dd>{node.content_hash?.slice(0, 10) ?? "—"}</dd></div>
        <div><dt>{t("来源")}</dt><dd>{node.source_count}</dd></div>
        <div><dt>{t("质量")}</dt><dd>{node.quality_score.toFixed(2)}</dd></div>
      </dl>
      <div className="node-history">
        <strong>{t("来源与执行历史")}</strong>
        {activity.data?.sources.map((source) => (
          <div key={source.id}>
            <span>{source.channel}</span>
            <small>{new Date(source.received_at).toLocaleString()}</small>
          </div>
        ))}
        {activity.data?.tasks.map((task) => (
          <div key={task.id}>
            <span>{task.type} · {task.status}</span>
            <small>{new Date(task.created_at).toLocaleString()}</small>
          </div>
        ))}
        {activity.data?.reports.map((report) => (
          <a href={`/api/v1/reports/${report.id}/download`} key={report.id}>
            {report.title}
          </a>
        ))}
        {activity.data?.versions.map((version, index) => (
          <div key={version.version_id}>
            <span>v{version.version} · {version.change_reason ?? t("版本快照")}</span>
            {index > 0 && (
              <button
                className="text-button"
                disabled={rollback.isPending}
                onClick={() => rollback.mutate(version.version_id)}
                type="button"
              >
                {t("回滚")}
              </button>
            )}
          </div>
        ))}
      </div>
      <div className="floating-actions">
        <button className="primary-button" disabled={update.isPending} onClick={() => update.mutate()} type="button">
          <Check size={14} /> {t("保存")}
        </button>
        <button
          className="danger-button"
          disabled={node.type === "TopicRoot" || remove.isPending}
          onClick={() => remove.mutate()}
          type="button"
        >
          <Trash2 size={14} /> {node.type === "TopicRoot" ? t("主题根节点受保护") : t("删除")}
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
  const { t } = useI18n();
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
        change_reason: t("图谱画布内编辑关系"),
      }),
    onSuccess: onChanged,
  });
  const archive = useMutation({
    mutationFn: () => api.archiveRelation(relation.relation_id, relation.version),
    onSuccess: onChanged,
  });
  const reverse = useMutation({
    mutationFn: () =>
      api.updateRelation(relation.relation_id, {
        source_node_id: relation.target_node_id,
        target_node_id: relation.source_node_id,
        expected_version: relation.version,
        change_reason: t("反转关系方向"),
      }),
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
        {t("拖动面板")}
      </div>
      <div className="floating-panel-title">
        <strong>{t("编辑关系")}</strong>
        <button aria-label={t("隐藏关系面板")} onClick={onClose} type="button"><X size={16} /></button>
      </div>
      <label>
        {t("类型")}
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
        {t("理由")}
        <textarea disabled={isTopicMembership} rows={4} value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      <label>
        {t("置信度：{score}%", { score: Math.round(confidence * 100) })}
        <input disabled={isTopicMembership} min="0" max="1" step="0.05" type="range" value={confidence} onChange={(event) => setConfidence(Number(event.target.value))} />
      </label>
      <dl>
        <div><dt>{t("关联度")}</dt><dd>{(relation.association_score ?? 0).toFixed(2)}</dd></div>
        <div><dt>{t("语义")}</dt><dd>{(relation.semantic_similarity ?? 0).toFixed(2)}</dd></div>
        <div><dt>{t("词法")}</dt><dd>{(relation.lexical_similarity ?? 0).toFixed(2)}</dd></div>
        <div><dt>{t("主题")}</dt><dd>{(relation.topic_cohesion ?? 0).toFixed(2)}</dd></div>
        <div><dt>{t("证据")}</dt><dd>{(relation.evidence_support ?? 0).toFixed(2)}</dd></div>
        <div><dt>{t("图结构")}</dt><dd>{(relation.graph_support ?? 0).toFixed(2)}</dd></div>
        <div><dt>{t("模型")}</dt><dd>{(relation.model_confidence ?? 0).toFixed(2)}</dd></div>
        <div><dt>{t("矛盾惩罚")}</dt><dd>{(relation.contradiction_penalty ?? 0).toFixed(2)}</dd></div>
        <div><dt>{t("校准")}</dt><dd>{relation.calibration_version ?? "—"}</dd></div>
        <div><dt>{t("状态")}</dt><dd>{relation.status}</dd></div>
      </dl>
      {!isTopicMembership && <div className="floating-actions">
        <button className="primary-button" disabled={update.isPending} onClick={() => update.mutate()} type="button">
          <Check size={14} /> {t("保存")}
        </button>
        <button className="danger-button" disabled={archive.isPending} onClick={() => archive.mutate()} type="button">
          {t("归档关系")}
        </button>
        <button disabled={reverse.isPending} onClick={() => reverse.mutate()} type="button">
          {t("反转方向")}
        </button>
      </div>}
      {isTopicMembership && <p className="settings-note">{t("主题成员关系由主题归纳服务维护，请在主题中心调整主题归属。")}</p>}
    </section>
  );
}
