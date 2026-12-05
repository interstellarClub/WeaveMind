import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, GitPullRequest, ShieldCheck, X } from "lucide-react";

import { api } from "../api/client";
import { useI18n } from "../lib/i18n";

export default function Governance() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const pending = useQuery({ queryKey: ["pending"], queryFn: api.pending });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["pending"] });
    void queryClient.invalidateQueries({ queryKey: ["overview"] });
    void queryClient.invalidateQueries({ queryKey: ["events"] });
  };
  const nodeDecision = useMutation({
    mutationFn: ({
      id,
      version,
      decision,
    }: {
      id: string;
      version: number;
      decision: "confirm" | "reject";
    }) => api.decideNode(id, decision, version),
    onSuccess: refresh,
  });
  const relationDecision = useMutation({
    mutationFn: ({
      id,
      version,
      decision,
    }: {
      id: string;
      version: number;
      decision: "confirm" | "reject";
    }) => api.decideRelation(id, decision, version),
    onSuccess: refresh,
  });

  const decisions = (type: "node" | "relation", id: string, version: number, action: "confirm" | "reject") =>
    type === "node"
      ? nodeDecision.mutate({ id, version, decision: action })
      : relationDecision.mutate({ id, version, decision: action });

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="section-kicker">HUMAN IN THE LOOP</p>
          <h1>{t("知识治理中心")}</h1>
          <p>{t("候选内容只有经过确认或规则校验后，才会进入长期知识图谱。")}</p>
        </div>
        <span className="count-badge">
          {(pending.data?.nodes.length ?? 0) + (pending.data?.relations.length ?? 0)}
          {t("待处理")}
        </span>
      </header>

      <div className="governance-columns">
        <section className="panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">CANDIDATE NODES</p>
              <h2>{t("候选节点")}</h2>
            </div>
            <ShieldCheck size={18} />
          </div>
          {(pending.data?.nodes.length ?? 0) === 0 ? (
            <p className="empty-state">{t("没有待审核节点。")}</p>
          ) : (
            <div className="review-list">
              {pending.data?.nodes.map((node) => (
                <article key={node.node_id}>
                  <div>
                    <span>{node.type}</span>
                    <h3>{node.title}</h3>
                    <p>{node.content}</p>
                  </div>
                  <DecisionButtons
                    onConfirm={() =>
                      decisions("node", node.node_id, node.version, "confirm")
                    }
                    onReject={() =>
                      decisions("node", node.node_id, node.version, "reject")
                    }
                  />
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">CANDIDATE RELATIONS</p>
              <h2>{t("候选关系")}</h2>
            </div>
            <GitPullRequest size={18} />
          </div>
          {(pending.data?.relations.length ?? 0) === 0 ? (
            <p className="empty-state">{t("没有待审核关系。")}</p>
          ) : (
            <div className="review-list">
              {pending.data?.relations.map((relation) => (
                <article key={relation.relation_id}>
                  <div>
                    <span>{relation.relation_type}</span>
                    <h3>{t("关系置信度 {score}", { score: `${Math.round(relation.confidence * 100)}%` })}</h3>
                    <p>{relation.reason || t("尚无人工说明")}</p>
                    <small>
                      {relation.source_node_id.slice(-8)} →{" "}
                      {relation.target_node_id.slice(-8)}
                    </small>
                  </div>
                  <DecisionButtons
                    onConfirm={() =>
                      decisions(
                        "relation",
                        relation.relation_id,
                        relation.version,
                        "confirm",
                      )
                    }
                    onReject={() =>
                      decisions(
                        "relation",
                        relation.relation_id,
                        relation.version,
                        "reject",
                      )
                    }
                  />
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function DecisionButtons({
  onConfirm,
  onReject,
}: {
  onConfirm: () => void;
  onReject: () => void;
}) {
  const { t } = useI18n();
  return (
    <div className="decision-buttons">
      <button className="confirm" onClick={onConfirm} type="button">
        <Check size={15} />
        {t("确认")}
      </button>
      <button className="reject" onClick={onReject} type="button">
        <X size={15} />
        {t("拒绝")}
      </button>
    </div>
  );
}

