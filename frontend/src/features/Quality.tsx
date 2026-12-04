import { useQuery } from "@tanstack/react-query";
import { ShieldCheck, Sparkles } from "lucide-react";

import { api } from "../api/client";

export default function Quality() {
  const summary = useQuery({ queryKey: ["quality-summary"], queryFn: api.qualitySummary });
  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="section-kicker">AUTOMATIC ADMISSION</p>
          <h1>质量控制</h1>
          <p>检查自动建边、生长抑制、重复和主题归纳的实际结果。</p>
        </div>
        <ShieldCheck size={28} />
      </header>
      <div className="stat-grid">
        <div className="panel stat-card"><span>正式节点</span><strong>{summary.data?.overview.node_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>正式关系</span><strong>{summary.data?.overview.relation_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>待处理节点</span><strong>{summary.data?.overview.pending_nodes ?? "—"}</strong></div>
        <div className="panel stat-card"><span>待处理关系</span><strong>{summary.data?.overview.pending_relations ?? "—"}</strong></div>
      </div>
      <section className="panel settings-card">
        <div className="panel-heading"><div><p className="section-kicker">RECENT RELATIONS</p><h2>自动关系评分</h2></div><Sparkles size={18} /></div>
        <div className="settings-body">
          {(summary.data?.recent_relations ?? []).map((item) => (
            <div className="binding-row quality-row" key={item.relation_id}>
              <div>
                <strong>{item.relation_type} · {item.status}</strong>
                <small>{item.reason || "无附加理由"}</small>
              </div>
              <div className="score-stack">
                <span>A {item.association_score.toFixed(2)}</span>
                <span>C {item.confidence.toFixed(2)}</span>
              </div>
            </div>
          ))}
          {!summary.data?.recent_relations.length && <p>暂无评分关系。</p>}
        </div>
      </section>
      <section className="panel settings-card">
        <div className="panel-heading"><div><p className="section-kicker">EVENT LOG</p><h2>准入与抑制记录</h2></div></div>
        <div className="settings-body">
          {(summary.data?.recent_events ?? []).map((event) => (
            <div className="binding-row" key={event.event_id}>
              <div>
                <strong>{event.type}</strong>
                <small>{new Date(event.timestamp).toLocaleString("zh-CN")}</small>
              </div>
              <code>{String(event.payload.reason ?? event.payload.title ?? "")}</code>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
