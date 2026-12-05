import { useQuery } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";

import { api } from "../api/client";
import { useI18n } from "../lib/i18n";

export function QualityContent() {
  const { t } = useI18n();
  const summary = useQuery({ queryKey: ["quality-summary"], queryFn: api.qualitySummary });
  const suppressed = useQuery({
    queryKey: ["quality-suppressed"],
    queryFn: api.qualitySuppressed,
  });

  return (
    <>
      <div className="stat-grid">
        <div className="panel stat-card"><span>{t("正式节点")}</span><strong>{summary.data?.overview.node_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>{t("正式关系")}</span><strong>{summary.data?.overview.relation_count ?? "—"}</strong></div>
        <div className="panel stat-card"><span>{t("自动隔离节点")}</span><strong>{summary.data?.overview.pending_nodes ?? "—"}</strong></div>
        <div className="panel stat-card"><span>{t("自动隔离关系")}</span><strong>{summary.data?.overview.pending_relations ?? "—"}</strong></div>
      </div>
      <section className="panel settings-card">
        <div className="panel-heading"><div><p className="section-kicker">RECENT RELATIONS</p><h2>{t("自动关系评分")}</h2></div><Sparkles size={18} /></div>
        <div className="settings-body">
          {(summary.data?.recent_relations ?? []).map((item) => (
            <div className="binding-row quality-row" key={item.relation_id}>
              <div>
                <strong>{item.relation_type} · {item.status}</strong>
                <small>{item.reason || t("无附加理由")}</small>
              </div>
              <div className="score-stack">
                <span>A {item.association_score.toFixed(2)}</span>
                <span>C {item.confidence.toFixed(2)}</span>
              </div>
            </div>
          ))}
          {!summary.data?.recent_relations.length && <p>{t("暂无评分关系。")}</p>}
        </div>
      </section>
      <section className="panel settings-card">
        <div className="panel-heading"><div><p className="section-kicker">EVENT LOG</p><h2>{t("准入与抑制记录")}</h2></div></div>
        <div className="settings-body">
          {(summary.data?.recent_events ?? []).map((event) => (
            <div className="binding-row" key={event.event_id}>
              <div>
                <strong>{event.type}</strong>
                <small>{new Date(event.timestamp).toLocaleString()}</small>
              </div>
              <code>{String(event.payload.reason ?? event.payload.title ?? "")}</code>
            </div>
          ))}
        </div>
      </section>
      <section className="panel settings-card">
        <div className="panel-heading"><div><p className="section-kicker">ADMISSION SUPPRESSIONS</p><h2>{t("抑制候选与算法版本")}</h2></div></div>
        <div className="settings-body">
          {(suppressed.data ?? []).slice(0, 30).map((item) => (
            <div className="binding-row" key={item.id}>
              <div>
                <strong>{item.title}</strong>
                <small>
                  {item.reason} · {t("置信度 {score}", { score: item.confidence.toFixed(2) })} ·
                  {" "}{item.score_version} / {item.calibration_version}
                </small>
              </div>
              <code>{new Date(item.created_at).toLocaleString()}</code>
            </div>
          ))}
          {!suppressed.data?.length && <p>{t("暂无抑制候选。")}</p>}
        </div>
      </section>
    </>
  );
}
