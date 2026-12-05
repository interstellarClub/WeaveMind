import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderTree, Plus, Search } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import { useI18n } from "../lib/i18n";

export default function Topics() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [topic, setTopic] = useState("");
  const [description, setDescription] = useState("");
  const [mergeSource, setMergeSource] = useState("");
  const [mergeTarget, setMergeTarget] = useState("");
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
  const merge = useMutation({
    mutationFn: () => api.mergeTopics(mergeSource, mergeTarget),
    onSuccess: () => {
      setMergeSource("");
      setMergeTarget("");
      void queryClient.invalidateQueries({ queryKey: ["topics"] });
      void queryClient.invalidateQueries({ queryKey: ["full-graph"] });
    },
  });

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="section-kicker">TOPIC ROOTS</p>
          <h1>{t("主题中心")}</h1>
          <p>{t("先匹配已有主题；不存在时创建根节点，并链接已有相关知识。")}</p>
        </div>
        <span className="count-badge">{t("{count} 个主题", { count: topics.data?.length ?? 0 })}</span>
      </header>

      <section className="panel settings-card">
        <div className="panel-heading">
          <div>
            <p className="section-kicker">RESOLVE TOPIC</p>
            <h2>{t("解析或创建主题")}</h2>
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
            {t("主题名称")}
            <input value={topic} onChange={(event) => setTopic(event.target.value)} />
          </label>
          <label>
            {t("主题说明")}
            <textarea
              rows={3}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </label>
          <button className="primary-button" disabled={!topic.trim() || resolve.isPending}>
            <Plus size={16} />
            {resolve.isPending ? t("正在匹配…") : t("解析主题")}
          </button>
          {resolve.data && (
            <p className="success-note">
              {t("{action}主题「{title}」，链接 {count} 个节点。", {
                action: t(resolve.data.reused ? "已复用" : "已创建"),
                title: resolve.data.topic.title,
                count: resolve.data.linked_node_ids.length,
              })}
            </p>
          )}
          {resolve.error && <p className="form-error">{resolve.error.message}</p>}
        </form>
      </section>

      <section className="panel settings-card">
        <div className="panel-heading"><div><p className="section-kicker">MERGE TOPICS</p><h2>{t("合并相似主题")}</h2></div><FolderTree size={18} /></div>
        <div className="settings-body form-grid">
          <label>
            {t("被合并主题")}
            <select value={mergeSource} onChange={(event) => setMergeSource(event.target.value)}>
              <option value="">{t("请选择")}</option>
              {(topics.data ?? []).map((item) => <option key={item.node_id} value={item.node_id}>{item.title}</option>)}
            </select>
          </label>
          <label>
            {t("目标主题")}
            <select value={mergeTarget} onChange={(event) => setMergeTarget(event.target.value)}>
              <option value="">{t("请选择")}</option>
              {(topics.data ?? []).filter((item) => item.node_id !== mergeSource).map((item) => (
                <option key={item.node_id} value={item.node_id}>{item.title}</option>
              ))}
            </select>
          </label>
          <button
            className="primary-button"
            disabled={!mergeSource || !mergeTarget || merge.isPending}
            onClick={() => merge.mutate()}
            type="button"
          >
            {t("合并主题")}
          </button>
        </div>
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
              <small>
                {t("质量分参考：{score}", {
                  score: item.quality_score.toFixed(2),
                })}
              </small>
              <small>
                {t("成员：{count} · 稳定性：{stability}", {
                  count: item.member_count,
                  stability: item.topic_stability.toFixed(2),
                })}
              </small>
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
