import { Construction, Sparkles } from "lucide-react";

export default function Placeholder({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="page placeholder-page">
      <div className="placeholder-card">
        <Construction size={28} />
        <p className="section-kicker">NEXT ITERATION</p>
        <h1>{title}</h1>
        <p>{description}</p>
        <span>
          <Sparkles size={15} />
          后续阶段接入
        </span>
      </div>
    </div>
  );
}

