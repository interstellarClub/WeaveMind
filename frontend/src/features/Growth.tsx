import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Gauge, Save } from "lucide-react";
import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { GrowthPolicy } from "../types";

const fields: Array<{ key: keyof GrowthPolicy; label: string; step?: string }> = [
  { key: "max_nodes_per_run", label: "单次最多节点" },
  { key: "max_relations_per_run", label: "单次最多关系" },
  { key: "max_autonomous_depth", label: "AI 自主深度" },
  { key: "max_user_depth", label: "用户请求深度" },
  { key: "min_association_score", label: "最低关联度", step: "0.01" },
  { key: "min_value_score", label: "最低价值分", step: "0.01" },
  { key: "max_redundancy", label: "最大重复度", step: "0.01" },
];

export default function Growth() {
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: ["growth-status"], queryFn: api.growthStatus });
  const [policy, setPolicy] = useState<GrowthPolicy | null>(null);
  useEffect(() => {
    if (status.data) setPolicy(status.data.policy);
  }, [status.data]);
  const update = useMutation({
    mutationFn: () => api.updateGrowthPolicy(policy ?? {}),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["growth-status"] }),
  });

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="section-kicker">GROWTH CONTROLLER</p>
          <h1>自动生长中心</h1>
          <p>限制深度、数量、重复度和主题范围，避免相关性弱的数据持续扩散。</p>
        </div>
        <Gauge size={28} />
      </header>
      <div className="stat-grid">
        <div className="panel stat-card"><span>节点</span><strong>{status.data?.node_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>主题</span><strong>{status.data?.topic_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>关系</span><strong>{status.data?.relation_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>排队任务</span><strong>{status.data?.queued_tasks ?? "—"}</strong></div>
      </div>
      <section className="panel settings-card">
        <div className="panel-heading"><div><p className="section-kicker">BOUNDARIES</p><h2>生长边界</h2></div></div>
        <form
          className="settings-body form-grid"
          onSubmit={(event) => {
            event.preventDefault();
            update.mutate();
          }}
        >
          {policy && fields.map((field) => (
            <label key={field.key}>
              {field.label}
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
            保存边界
          </button>
          {update.error && <p className="form-error">{update.error.message}</p>}
        </form>
      </section>
    </div>
  );
}
