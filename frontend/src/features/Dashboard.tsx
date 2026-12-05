import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Network, ShieldCheck, Sparkles } from "lucide-react";

import { api } from "../api/client";
import { useI18n } from "../lib/i18n";
import EventTimeline from "./EventTimeline";

interface Props {
  onOpenGraph: () => void;
  onOpenQuality: () => void;
}

export default function Dashboard({ onOpenGraph, onOpenQuality }: Props) {
  const { t } = useI18n();
  const overview = useQuery({ queryKey: ["overview"], queryFn: api.overview });
  const pending = useQuery({ queryKey: ["pending"], queryFn: api.pending });
  const data = overview.data;

  return (
    <div className="page dashboard-page">
      <header className="page-header">
        <div>
          <p className="section-kicker">THURSDAY · LOCAL WORKSPACE</p>
          <h1>{t("今天，灵感继续生长。")}</h1>
          <p>{t("观察知识网络的变化，检查自动准入质量，或从一个节点开始新的探索。")}</p>
        </div>
        <button className="primary-button" onClick={onOpenGraph} type="button">
          {t("打开图谱")}
          <ArrowUpRight size={17} />
        </button>
      </header>

      <section className="metric-grid">
        <article className="metric-card accent">
          <Network size={20} />
          <span>{t("知识节点")}</span>
          <strong>{data?.node_count ?? "—"}</strong>
          <small>{t("长期知识资产")}</small>
        </article>
        <article className="metric-card">
          <ArrowUpRight size={20} />
          <span>{t("已建关系")}</span>
          <strong>{data?.relation_count ?? "—"}</strong>
          <small>{t("跨想法的真实连接")}</small>
        </article>
        <article className="metric-card">
          <ShieldCheck size={20} />
          <span>{t("自动隔离异常")}</span>
          <strong>
            {(data?.pending_nodes ?? 0) + (data?.pending_relations ?? 0)}
          </strong>
          <small>{t("历史候选或异常状态")}</small>
        </article>
        <article className="metric-card">
          <Sparkles size={20} />
          <span>{t("工作流")}</span>
          <strong>V1</strong>
          <small>{t("自动准入与人工修正")}</small>
        </article>
      </section>

      <section className="dashboard-grid">
        <article className="panel focus-panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">NEXT ACTION</p>
              <h2>{t("从一个想法继续探索")}</h2>
            </div>
            <Sparkles size={18} />
          </div>
          <p>
            {t("选中任意节点，查看它的来源、指纹、关系评分和主题归属。自动结果通过质量门控后进入长期知识，并允许随时人工修正。")}
          </p>
          <div className="next-step-list">
            <button onClick={onOpenGraph} type="button">
              <span>01</span>
              {t("选择一个中心节点")}
            </button>
            <button onClick={onOpenQuality} type="button">
              <span>02</span>
              {t("查看 {count} 条隔离关系", { count: pending.data?.relations.length ?? 0 })}
            </button>
            <button onClick={onOpenGraph} type="button">
              <span>03</span>
              {t("创建一条新的灵感")}
            </button>
          </div>
        </article>
        <EventTimeline compact />
      </section>
    </div>
  );
}

