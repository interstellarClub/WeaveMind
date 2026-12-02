import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Network, ShieldCheck, Sparkles } from "lucide-react";

import { api } from "../api/client";
import EventTimeline from "./EventTimeline";

interface Props {
  onOpenGraph: () => void;
  onOpenGovernance: () => void;
}

export default function Dashboard({ onOpenGraph, onOpenGovernance }: Props) {
  const overview = useQuery({ queryKey: ["overview"], queryFn: api.overview });
  const pending = useQuery({ queryKey: ["pending"], queryFn: api.pending });
  const data = overview.data;

  return (
    <div className="page dashboard-page">
      <header className="page-header">
        <div>
          <p className="section-kicker">THURSDAY · LOCAL WORKSPACE</p>
          <h1>今天，灵感继续生长。</h1>
          <p>观察知识网络的变化，处理待审核关系，或从一个节点开始新的探索。</p>
        </div>
        <button className="primary-button" onClick={onOpenGraph} type="button">
          打开图谱
          <ArrowUpRight size={17} />
        </button>
      </header>

      <section className="metric-grid">
        <article className="metric-card accent">
          <Network size={20} />
          <span>知识节点</span>
          <strong>{data?.node_count ?? "—"}</strong>
          <small>长期知识资产</small>
        </article>
        <article className="metric-card">
          <ArrowUpRight size={20} />
          <span>已建关系</span>
          <strong>{data?.relation_count ?? "—"}</strong>
          <small>跨想法的真实连接</small>
        </article>
        <article className="metric-card">
          <ShieldCheck size={20} />
          <span>等待审核</span>
          <strong>
            {(data?.pending_nodes ?? 0) + (data?.pending_relations ?? 0)}
          </strong>
          <small>候选节点与关系</small>
        </article>
        <article className="metric-card">
          <Sparkles size={20} />
          <span>工作流</span>
          <strong>V1</strong>
          <small>治理优先的 AI 协作</small>
        </article>
      </section>

      <section className="dashboard-grid">
        <article className="panel focus-panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">NEXT ACTION</p>
              <h2>从一个想法继续探索</h2>
            </div>
            <Sparkles size={18} />
          </div>
          <p>
            选中任意节点，查看它的来源、关系和历史。所有 AI 产出先成为候选，
            再由你和治理规则决定是否进入长期知识。
          </p>
          <div className="next-step-list">
            <button onClick={onOpenGraph} type="button">
              <span>01</span>
              选择一个中心节点
            </button>
            <button onClick={onOpenGovernance} type="button">
              <span>02</span>
              审核 {pending.data?.relations.length ?? 0} 条候选关系
            </button>
            <button onClick={onOpenGraph} type="button">
              <span>03</span>
              创建一条新的灵感
            </button>
          </div>
        </article>
        <EventTimeline compact />
      </section>
    </div>
  );
}

