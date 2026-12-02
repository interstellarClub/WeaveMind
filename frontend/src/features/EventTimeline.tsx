import { useQuery } from "@tanstack/react-query";
import { Activity } from "lucide-react";

import { api } from "../api/client";

const labels: Record<string, string> = {
  "node.created": "新节点进入图谱",
  "node.updated": "节点发生更新",
  "relation.created": "发现候选关系",
  "relation.updated": "关系治理状态更新",
};

export default function EventTimeline({ compact = false }: { compact?: boolean }) {
  const events = useQuery({
    queryKey: ["events"],
    queryFn: () => api.events(),
    refetchInterval: 10_000,
  });
  const rows = (events.data ?? []).slice(-(compact ? 5 : 50)).reverse();

  return (
    <section className={compact ? "timeline compact" : "timeline"}>
      <div className="panel-heading">
        <div>
          <p className="section-kicker">LIVE EVIDENCE</p>
          <h2>真实演化事件</h2>
        </div>
        <Activity size={18} />
      </div>
      {rows.length === 0 ? (
        <p className="empty-state">尚无事件。创建或编辑节点后会出现在这里。</p>
      ) : (
        <ol>
          {rows.map((event) => (
            <li key={event.event_id}>
              <i />
              <div>
                <strong>{labels[event.type] ?? event.type}</strong>
                <span>
                  {new Date(event.timestamp).toLocaleString("zh-CN", {
                    month: "2-digit",
                    day: "2-digit",
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </span>
              </div>
              <code>#{event.sequence}</code>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

