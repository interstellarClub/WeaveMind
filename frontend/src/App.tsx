import { Activity, BrainCircuit, Database, Network } from "lucide-react";

const pillars = [
  {
    icon: Database,
    title: "LadybugDB",
    detail: "长期知识图谱，单一读写进程",
  },
  {
    icon: BrainCircuit,
    title: "AI 工作流",
    detail: "候选先行，治理决定正式写入",
  },
  {
    icon: Activity,
    title: "实时演化",
    detail: "每个视觉变化来自真实事件",
  },
];

export default function App() {
  return (
    <main className="shell">
      <div className="aurora aurora-one" />
      <div className="aurora aurora-two" />
      <section className="hero">
        <div className="eyebrow">
          <Network size={16} />
          PERSONAL KNOWLEDGE SYSTEM
        </div>
        <h1>
          让灵感持续
          <span>生长、连接、演化</span>
        </h1>
        <p>
          WeaveMind 以可观察、可解释、可治理的方式，把分散的灵感转化为
          可追溯的知识关系与下一步行动。
        </p>
        <div className="status">
          <i />
          工程基线已就绪 · v0.1.0
        </div>
      </section>

      <section className="grid">
        {pillars.map(({ icon: Icon, title, detail }) => (
          <article className="card" key={title}>
            <Icon size={24} />
            <h2>{title}</h2>
            <p>{detail}</p>
          </article>
        ))}
      </section>
    </main>
  );
}

