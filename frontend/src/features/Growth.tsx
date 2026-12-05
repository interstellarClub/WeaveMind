import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { useEffect, useState } from "react";

import { api } from "../api/client";
import { useI18n } from "../lib/i18n";
import type { GrowthPolicy } from "../types";

const fields: Array<{ key: keyof GrowthPolicy; label: string; step?: string }> = [
  { key: "max_nodes_per_run", label: "单次最多节点" },
  { key: "max_relations_per_run", label: "单次最多关系" },
  { key: "max_autonomous_depth", label: "AI 自主深度" },
  { key: "max_user_depth", label: "用户请求深度" },
  { key: "min_association_score", label: "最低关联度", step: "0.01" },
  { key: "min_value_score", label: "最低价值分", step: "0.01" },
  { key: "max_redundancy", label: "最大重复度", step: "0.01" },
  { key: "daily_node_limit", label: "每日用户节点预算" },
  { key: "daily_topic_node_limit", label: "每日主题节点预算" },
  { key: "node_cooldown_hours", label: "节点冷却小时" },
  { key: "topic_cooldown_hours", label: "主题冷却小时" },
  { key: "max_direct_children", label: "每父节点子节点上限" },
  { key: "quality_pause_threshold", label: "主题质量暂停阈值", step: "0.01" },
  { key: "inactive_archive_days", label: "候选自动归档天数" },
];

export function GrowthContent() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: ["growth-status"], queryFn: api.growthStatus });
  const suppressed = useQuery({
    queryKey: ["growth-suppressed"],
    queryFn: api.suppressedGrowth,
  });
  const [policy, setPolicy] = useState<GrowthPolicy | null>(null);
  useEffect(() => {
    if (status.data) setPolicy(status.data.policy);
  }, [status.data]);
  const update = useMutation({
    mutationFn: () => api.updateGrowthPolicy(policy ?? {}),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["growth-status"] }),
  });
  const toggle = useMutation({
    mutationFn: () => status.data?.paused ? api.resumeGrowth() : api.pauseGrowth(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["growth-status"] });
    },
  });

  return (
    <>
      <section className="panel settings-card">
        <div className="settings-body">
          <p className="settings-note">
            {status.data?.paused
              ? t("自动生长当前已暂停。已有正式关系仍保留，可随时恢复受控扩展。")
              : t("自动模式已开启：AI 会直接建立正式关系，并在设定边界内继续生成和扩展节点，无需逐条人工确认。")}
          </p>
          <button className={status.data?.paused ? "primary-button" : "danger-button"} onClick={() => toggle.mutate()} type="button">
            {status.data?.paused ? t("恢复自动生长") : t("暂停自动生长")}
          </button>
        </div>
      </section>
      <div className="stat-grid">
        <div className="panel stat-card"><span>{t("节点")}</span><strong>{status.data?.node_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>{t("主题")}</span><strong>{status.data?.topic_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>{t("关系")}</span><strong>{status.data?.relation_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>{t("排队任务")}</span><strong>{status.data?.queued_tasks ?? "—"}</strong></div>
      </div>
      <section className="panel settings-card">
        <div className="panel-heading"><div><p className="section-kicker">BOUNDARIES</p><h2>{t("生长边界")}</h2></div></div>
        <form
          className="settings-body form-grid"
          onSubmit={(event) => {
            event.preventDefault();
            update.mutate();
          }}
        >
          {policy && fields.map((field) => (
            <label key={field.key}>
              {t(field.label)}
              <input
                type="number"
                step={field.step ?? "1"}
                value={policy[field.key]}
                onChange={(event) =>
                  setPolicy({ ...policy, [field.key]: Number(event.target.value) })
                }
              />
            </label>
          ))}
          <button className="primary-button" disabled={!policy || update.isPending}>
            <Save size={16} />
            {t("保存边界")}
          </button>
          {update.error && <p className="form-error">{update.error.message}</p>}
        </form>
      </section>
      <section className="panel settings-card">
        <div className="panel-heading"><div><p className="section-kicker">SUPPRESSED</p><h2>{t("被边界阻止的候选")}</h2></div></div>
        <div className="settings-body">
          {(suppressed.data ?? []).slice(0, 20).map((item) => (
            <div className="binding-row" key={item.id}>
              <div>
                <strong>{item.title}</strong>
                <small>
                  {t("关联度 {association} · 价值 {value}", {
                    association: item.association_score.toFixed(2),
                    value: item.value_score.toFixed(2),
                  })}
                </small>
              </div>
              <code>{item.calibration_version}</code>
            </div>
          ))}
          {!suppressed.data?.length && <p>{t("暂无被抑制候选。")}</p>}
        </div>
      </section>
    </>
  );
}
