import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderTree, Plus, Search } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";

export default function Topics() {
  const queryClient = useQueryClient();
  const [topic, setTopic] = useState("");
  const [description, setDescription] = useState("");
  const topics = useQuery({ queryKey: ["topics"], queryFn: api.topics });
  const resolve = useMutation({
    mutationFn: () => api.resolveTopic(topic, description),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["topics"] });
      void queryClient.invalidateQueries({ queryKey: ["nodes"] });
      setTopic("");
      setDescription("");
    },
  });

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="section-kicker">TOPIC ROOTS</p>
          <h1>主题中心</h1>
          <p>先匹配已有主题；不存在时创建根节点，并链接已有相关知识。</p>
        </div>
        <span className="count-badge">{topics.data?.length ?? 0} 个主题</span>
      </header>

      <section className="panel settings-card">
        <div className="panel-heading">
          <div>
            <p className="section-kicker">RESOLVE TOPIC</p>
            <h2>解析或创建主题</h2>
          </div>
          <Search size={18} />
        </div>
        <form
          className="settings-body form-stack"
          onSubmit={(event) => {
            event.preventDefault();
            if (topic.trim()) resolve.mutate();
          }}
        >
          <label>
            主题名称
            <input value={topic} onChange={(event) => setTopic(event.target.value)} />
          </label>
          <label>
            主题说明
            <textarea
              rows={3}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </label>
          <button className="primary-button" disabled={!topic.trim() || resolve.isPending}>
            <Plus size={16} />
            {resolve.isPending ? "正在匹配…" : "解析主题"}
          </button>
          {resolve.data && (
            <p className="success-note">
              {resolve.data.reused ? "已复用" : "已创建"}主题「
              {resolve.data.topic.title}」，链接 {resolve.data.linked_node_ids.length} 个节点。
            </p>
          )}
          {resolve.error && <p className="form-error">{resolve.error.message}</p>}
        </form>
      </section>

      <div className="card-grid">
        {(topics.data ?? []).map((item) => (
          <section className="panel settings-card" key={item.node_id}>
            <div className="panel-heading">
              <div>
                <p className="section-kicker">TOPIC ROOT</p>
                <h2>{item.title}</h2>
              </div>
              <FolderTree size={18} />
            </div>
            <div className="settings-body">
              <p>{item.content_summary || item.content}</p>
              <div className="tag-row">
                {item.entity_tags.map((tag) => (
                  <span key={tag}>{tag}</span>
                ))}
              </div>
              <small>质量分参考：{(item as { quality_score?: number }).quality_score ?? "—"}</small>
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
