import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, ListChecks, Sparkles } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import { useI18n } from "../lib/i18n";

export default function Reports() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState("");
  const [commitment, setCommitment] = useState("");
  const reports = useQuery({ queryKey: ["reports"], queryFn: api.reports });
  const detail = useQuery({
    queryKey: ["report", selected],
    queryFn: () => api.report(selected),
    enabled: Boolean(selected),
  });
  const commitments = useQuery({
    queryKey: ["commitments"],
    queryFn: api.commitments,
  });
  const createCommitment = useMutation({
    mutationFn: () => api.createCommitment(commitment),
    onSuccess: () => {
      setCommitment("");
      void queryClient.invalidateQueries({ queryKey: ["commitments"] });
    },
  });

  return (
    <div className="page reports-page">
      <header className="page-header">
        <div>
          <p className="section-kicker">EVIDENCE-BOUND OUTPUT</p>
          <h1>{t("报告中心")}</h1>
          <p>{t("报告关联触发节点、任务、证据快照和候选方向，可下载为 Markdown。")}</p>
        </div>
        <span className="count-badge">{t("{count} 份报告", { count: reports.data?.length ?? 0 })}</span>
      </header>

      <div className="report-layout">
        <section className="panel report-list-panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">LIBRARY</p>
              <h2>{t("研究报告")}</h2>
            </div>
            <FileText size={18} />
          </div>
          <div className="report-list">
            {(reports.data ?? []).map((report) => (
              <button
                className={selected === report.id ? "report-row selected" : "report-row"}
                key={report.id}
                onClick={() => setSelected(report.id)}
                type="button"
              >
                <Sparkles size={16} />
                <div>
                  <strong>{report.title}</strong>
                  <span>{new Date(report.created_at).toLocaleString()}</span>
                </div>
              </button>
            ))}
            {(reports.data?.length ?? 0) === 0 && (
              <p className="empty-state">{t("完成一次 AI 工作流后会自动生成报告。")}</p>
            )}
          </div>
          <div className="commitment-box">
            <div>
              <ListChecks size={16} />
              <strong>{t("下一步行动")}</strong>
            </div>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                if (commitment.trim()) createCommitment.mutate();
              }}
            >
              <input
                placeholder={t("添加一个最小行动承诺")}
                value={commitment}
                onChange={(event) => setCommitment(event.target.value)}
              />
              <button className="secondary-button" type="submit">
                {t("添加")}
              </button>
            </form>
            {(commitments.data ?? []).slice(0, 5).map((item) => (
              <p key={item.id}>
                <i className={item.status} />
                {item.description}
              </p>
            ))}
          </div>
        </section>

        <section className="panel report-preview">
          {selected && detail.data ? (
            <>
              <div className="report-preview-header">
                <div>
                  <p className="section-kicker">{detail.data.task_id}</p>
                  <h2>{detail.data.title}</h2>
                </div>
                <a
                  className="secondary-button"
                  href={`/api/v1/reports/${detail.data.id}/download`}
                >
                  <Download size={15} />
                  {t("下载 Markdown")}
                </a>
              </div>
              <pre>{detail.data.content}</pre>
              <div className="citation-strip">
                <strong>{t("真实引用")}</strong>
                {detail.data.citations.map((citation) => (
                  <code key={citation.id}>{citation.source_id}</code>
                ))}
                {detail.data.citations.length === 0 && (
                  <span>{t("用户手动节点，无外部来源")}</span>
                )}
              </div>
            </>
          ) : (
            <div className="empty-detail">
              <FileText size={24} />
              <h2>{t("选择一份报告")}</h2>
              <p>{t("报告正文、引用与下载入口会显示在这里。")}</p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

