import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleOff, Clock3, RotateCcw, SquareKanban } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import { useI18n, workflowLabelKey } from "../lib/i18n";

const statusLabels: Record<string, string> = {
  queued: "排队中",
  claimed: "已领取",
  running: "执行中",
  retry_waiting: "等待重试",
  awaiting_user: "等待用户补充",
  expired: "已过期",
  succeeded: "已完成",
  failed: "失败",
  cancelled: "已取消",
  dead_letter: "终止",
};

export default function Tasks() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState("");
  const tasks = useQuery({
    queryKey: ["tasks"],
    queryFn: api.tasks,
    refetchInterval: 2_000,
  });
  const detail = useQuery({
    queryKey: ["task", selected],
    queryFn: () => api.task(selected),
    enabled: Boolean(selected),
    refetchInterval: 2_000,
  });
  const cancel = useMutation({
    mutationFn: (id: string) => api.cancelTask(id),
    onSuccess: refresh,
  });
  const retry = useMutation({
    mutationFn: (id: string) => api.retryTask(id),
    onSuccess: refresh,
  });

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    void queryClient.invalidateQueries({ queryKey: ["task", selected] });
  }

  return (
    <div className="page tasks-page">
      <header className="page-header">
        <div>
          <p className="section-kicker">DURABLE JOBS</p>
          <h1>{t("任务中心")}</h1>
          <p>{t("任务由持久 Job 表驱动，刷新页面或重启 API 后仍可查询阶段与结果。")}</p>
        </div>
        <span className="count-badge">{t("{count} 个任务", { count: tasks.data?.length ?? 0 })}</span>
      </header>

      <div className="task-layout">
        <section className="panel task-list-panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">QUEUE</p>
              <h2>{t("全部任务")}</h2>
            </div>
            <SquareKanban size={18} />
          </div>
          <div className="task-list">
            {(tasks.data ?? []).map((task) => (
              <button
                className={selected === task.id ? "task-row selected" : "task-row"}
                key={task.id}
                onClick={() => setSelected(task.id)}
                type="button"
              >
                <TaskIcon status={task.status} />
                <div>
                  <strong>{t(workflowLabelKey(task.type))}</strong>
                  <span>{new Date(task.created_at).toLocaleString()}</span>
                </div>
                <StatusBadge status={task.status} />
              </button>
            ))}
            {(tasks.data?.length ?? 0) === 0 && (
              <p className="empty-state">{t("还没有任务。可从 AI 工作台启动一次探索。")}</p>
            )}
          </div>
        </section>

        <section className="panel task-detail-panel">
          {selected && detail.data ? (
            <TaskDetail
              task={detail.data}
              onCancel={() => cancel.mutate(selected)}
              onRetry={() => retry.mutate(selected)}
            />
          ) : (
            <div className="empty-detail">
              <Clock3 size={24} />
              <h2>{t("选择任务查看阶段")}</h2>
              <p>{t("这里会显示 DAG 步骤、重试记录和任务事件。")}</p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function TaskDetail({
  task,
  onCancel,
  onRetry,
}: {
  task: Awaited<ReturnType<typeof api.task>>;
  onCancel: () => void;
  onRetry: () => void;
}) {
  const { t } = useI18n();
  const terminal = ["succeeded", "failed", "cancelled", "dead_letter"].includes(
    task.status,
  );
  return (
    <div className="task-detail">
      <div className="panel-heading">
        <div>
          <p className="section-kicker">{task.id}</p>
          <h2>{t("{type} 工作流", { type: t(workflowLabelKey(task.type)) })}</h2>
        </div>
        <StatusBadge status={task.status} />
      </div>
      <div className="task-result">
        <span>{t("结果摘要")}</span>
        <p>
          {String(
            task.result_json.summary ||
              task.last_error_summary ||
              (terminal ? t("没有结果摘要") : t("任务正在推进…")),
          )}
        </p>
      </div>
      <ol className="dag-steps">
        {task.steps.map((step, index) => (
          <li key={step.id}>
            <i className={step.status} />
            <span>{String(index + 1).padStart(2, "0")}</span>
            <div>
              <strong>{step.agent_role}</strong>
              <small>{step.step_key}</small>
            </div>
            <em>{step.status}</em>
          </li>
        ))}
        {task.steps.length === 0 && (
          <li className="muted-step">{t("Worker 领取任务后会创建 DAG 步骤。")}</li>
        )}
      </ol>
      <div className="task-actions">
        {!terminal && (
          <button className="secondary-button" onClick={onCancel} type="button">
            <CircleOff size={15} />
            {t("取消任务")}
          </button>
        )}
        {["failed", "cancelled", "dead_letter"].includes(task.status) && (
          <button className="primary-button" onClick={onRetry} type="button">
            <RotateCcw size={15} />
            {t("重新排队")}
          </button>
        )}
      </div>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const { t } = useI18n();
  return (
    <span className={`task-status ${status}`}>
      {t(statusLabels[status] ?? status)}
    </span>
  );
}

function TaskIcon({ status }: { status: string }) {
  return (
    <span className={`task-icon ${status}`}>
      {status === "succeeded" ? "✓" : status === "failed" ? "!" : "•"}
    </span>
  );
}

