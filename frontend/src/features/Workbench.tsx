import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BrainCircuit,
  CircleDot,
  GitMerge,
  Search,
  Sparkles,
  Zap,
} from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import { useI18n } from "../lib/i18n";
import type { TaskType } from "../types";
import EventTimeline from "./EventTimeline";

const actions: {
  type: TaskType;
  label: string;
  detail: string;
  icon: typeof Sparkles;
}[] = [
  { type: "expand", label: "发散", detail: "产生新的探索方向", icon: Sparkles },
  { type: "deepen", label: "深化", detail: "拆解机制与条件", icon: BrainCircuit },
  { type: "critique", label: "批判", detail: "寻找漏洞与反例", icon: Search },
  { type: "fusion", label: "融合", detail: "组合多个观点", icon: GitMerge },
  { type: "research", label: "研究", detail: "生成结构化研究报告", icon: Search },
];

export default function Workbench() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [selectedNode, setSelectedNode] = useState("");
  const [instruction, setInstruction] = useState("围绕当前节点寻找值得验证的方向");
  const [createdTask, setCreatedTask] = useState("");
  const nodes = useQuery({ queryKey: ["nodes"], queryFn: () => api.nodes(false) });
  const tasks = useQuery({
    queryKey: ["tasks"],
    queryFn: api.tasks,
    refetchInterval: 3_000,
  });
  const create = useMutation({
    mutationFn: (taskType: TaskType) =>
      api.createTask(taskType, selectedNode || nodes.data?.[0]?.node_id || "", instruction),
    onSuccess: (task) => {
      setCreatedTask(task.id);
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
  });
  const activeNode =
    nodes.data?.find((node) => node.node_id === selectedNode) ?? nodes.data?.[0];

  return (
    <div className="page workbench-page">
      <header className="page-header">
        <div>
          <p className="section-kicker">AGENT DAG WORKBENCH</p>
          <h1>{t("AI 工作台")}</h1>
          <p>{t("以当前节点为上下文启动持久任务。所有产出先成为候选，不会直接污染正式知识。")}</p>
        </div>
        <span className="count-badge">
          {t("{count} 排队", {
            count: tasks.data?.filter((task) => task.status === "queued").length ?? 0,
          })}
        </span>
      </header>

      <div className="workbench-grid">
        <section className="panel workbench-config">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">CONTEXT</p>
              <h2>{t("选择中心灵感")}</h2>
            </div>
            <CircleDot size={18} />
          </div>
          <label>
            {t("中心节点")}
            <select
              value={selectedNode || activeNode?.node_id || ""}
              onChange={(event) => setSelectedNode(event.target.value)}
            >
              {(nodes.data ?? []).map((node) => (
                <option key={node.node_id} value={node.node_id}>
                  {node.title}
                </option>
              ))}
            </select>
          </label>
          {activeNode && (
            <div className="context-preview">
              <span>{activeNode.type}</span>
              <p>{activeNode.content}</p>
            </div>
          )}
          <label>
            {t("研究目标")}
            <textarea
              rows={4}
              value={instruction}
              onChange={(event) => setInstruction(event.target.value)}
            />
          </label>
          {create.error && <p className="form-error">{create.error.message}</p>}
          {createdTask && (
            <p className="success-note">
              {t("任务已创建：{id}", { id: createdTask.slice(-10) })}
            </p>
          )}
        </section>

        <section className="panel action-panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">CHOOSE A DAG</p>
              <h2>{t("启动工作流")}</h2>
            </div>
            <Zap size={18} />
          </div>
          <div className="agent-action-grid">
            {actions.map(({ type, label, detail, icon: Icon }) => (
              <button
                disabled={!activeNode || create.isPending}
                key={type}
                onClick={() => create.mutate(type)}
                type="button"
              >
                <Icon size={20} />
                <strong>{t(label)}</strong>
                <span>{t(detail)}</span>
              </button>
            ))}
          </div>
          <div className="dag-chain">
            <span>Planner</span>
            <i>→</i>
            <span>Retriever</span>
            <i>→</i>
            <span>Thinkers</span>
            <i>→</i>
            <span>Synthesizer</span>
          </div>
        </section>

        <EventTimeline compact />
      </div>
    </div>
  );
}

