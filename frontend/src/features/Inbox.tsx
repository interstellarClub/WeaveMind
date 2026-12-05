import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Clock3,
  FileText,
  Inbox as InboxIcon,
  Library,
  Paperclip,
  Send,
  TriangleAlert,
} from "lucide-react";
import { FormEvent, useRef, useState } from "react";

import { api } from "../api/client";
import { useI18n } from "../lib/i18n";

export default function Inbox() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [note, setNote] = useState("");
  const [privacy, setPrivacy] = useState("L1");
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState("");
  const sources = useQuery({
    queryKey: ["sources"],
    queryFn: api.sources,
    refetchInterval: 5_000,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["sources"] });
    void queryClient.invalidateQueries({ queryKey: ["nodes"] });
    void queryClient.invalidateQueries({ queryKey: ["pending"] });
    void queryClient.invalidateQueries({ queryKey: ["overview"] });
    void queryClient.invalidateQueries({ queryKey: ["events"] });
    void queryClient.invalidateQueries({ queryKey: ["materials"] });
  };
  const textMutation = useMutation({
    mutationFn: () => api.createSource(text, privacy),
    onSuccess: (result) => {
      setText("");
      setMessage(t("来源 {id} 已接收并开始整理", { id: result.source.id.slice(-8) }));
      refresh();
    },
  });
  const uploadMutation = useMutation({
    mutationFn: () => api.uploadSource(file!, note, privacy),
    onSuccess: (result) => {
      setFile(null);
      setNote("");
      if (fileInput.current) fileInput.current.value = "";
      setMessage(
        t("文件 {name} 已收录到素材库", {
          name: result.source.media_refs[0]?.filename ?? "",
        }),
      );
      refresh();
    },
  });

  function submitText(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) textMutation.mutate();
  }

  function submitFile(event: FormEvent) {
    event.preventDefault();
    if (file) uploadMutation.mutate();
  }

  return (
    <div className="page inbox-page">
      <header className="page-header">
        <div>
          <p className="section-kicker">CAPTURE → NORMALIZE → CONNECT</p>
          <h1>{t("灵感收件箱")}</h1>
          <p>{t("输入文字和文件中提取的文字生成知识节点；原始图片、音视频和文档统一收录到素材库。")}</p>
        </div>
        <span className="count-badge">{t("{count} 条来源", { count: sources.data?.length ?? 0 })}</span>
      </header>

      <div className="inbox-grid">
        <div className="capture-stack">
          <section className="panel capture-panel">
            <div className="panel-heading">
              <div>
                <p className="section-kicker">QUICK CAPTURE</p>
                <h2>{t("记录一个新想法")}</h2>
              </div>
              <Send size={18} />
            </div>
            <form className="capture-form" onSubmit={submitText}>
              <textarea
                placeholder={t("现在想到什么？可以是一段观察、问题、矛盾或方案…")}
                rows={8}
                value={text}
                onChange={(event) => setText(event.target.value)}
              />
              <div className="capture-footer">
                <label>
                  {t("隐私等级")}
                  <select value={privacy} onChange={(event) => setPrivacy(event.target.value)}>
                    <option>L0</option>
                    <option>L1</option>
                    <option>L2</option>
                    <option>L3</option>
                  </select>
                </label>
                <button
                  className="primary-button"
                  disabled={!text.trim() || textMutation.isPending}
                  type="submit"
                >
                  {textMutation.isPending ? t("正在接收…") : t("提交灵感")}
                </button>
              </div>
              {textMutation.error && (
                <p className="form-error">{textMutation.error.message}</p>
              )}
            </form>
          </section>

          <section className="panel capture-panel">
            <div className="panel-heading">
              <div>
                <p className="section-kicker">MEDIA DROP</p>
                <h2>{t("上传文件或媒体")}</h2>
              </div>
              <Paperclip size={18} />
            </div>
            <form className="capture-form" onSubmit={submitFile}>
              <label className="file-drop">
                <FileText size={22} />
                <strong>{file?.name ?? t("选择一个文件")}</strong>
                <span>{t("Markdown、文本、图片、语音或文档，最大 20 MB")}</span>
                <input
                  ref={fileInput}
                  type="file"
                  onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                />
              </label>
              <label>
                {t("补充说明（可选）")}
                <input value={note} onChange={(event) => setNote(event.target.value)} />
              </label>
              <button
                className="secondary-button"
                disabled={!file || uploadMutation.isPending}
                type="submit"
              >
                {uploadMutation.isPending
                  ? t("正在安全保存…")
                  : t("上传并建立来源")}
              </button>
              {uploadMutation.error && (
                <p className="form-error">{uploadMutation.error.message}</p>
              )}
            </form>
          </section>
        </div>

        <section className="panel source-panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">RECENT INGESTION</p>
              <h2>{t("最近摄入")}</h2>
            </div>
            <InboxIcon size={18} />
          </div>
          {message && <p className="success-note">{message}</p>}
          <div className="source-list">
            {(sources.data ?? []).map((source) => (
              <article key={source.id}>
                <SourceStatus status={source.latest_run?.status} />
                <div>
                  <h3>
                    {source.media_refs[0]?.filename ||
                      source.raw_text.split("\n")[0].slice(0, 60) ||
                      t("未命名来源")}
                  </h3>
                  <p>
                    {source.raw_text.slice(0, 150) ||
                      t("{count} 个媒体对象已保存", { count: source.media_refs.length })}
                  </p>
                  <small>
                    {source.channel} ·{" "}
                    {new Date(source.received_at).toLocaleString()}
                  </small>
                  {source.media_refs.some((ref) => ref.url) && (
                    <div className="source-media-links">
                      {source.media_refs.map((ref, index) =>
                        ref.url ? (
                          <a href={ref.url} key={ref.material_id ?? index} rel="noreferrer" target="_blank">
                            {ref.filename}
                          </a>
                        ) : null,
                      )}
                    </div>
                  )}
                </div>
                <code>{source.id.slice(-8)}</code>
              </article>
            ))}
            {(sources.data?.length ?? 0) === 0 && (
              <p className="empty-state">{t("还没有来源记录，提交第一条灵感开始。")}</p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function SourceStatus({ status }: { status?: string }) {
  if (status === "completed") {
    return (
      <span className="source-status completed">
        <CheckCircle2 size={14} />
      </span>
    );
  }
  if (status === "material_only") {
    return (
      <span className="source-status completed">
        <Library size={14} />
      </span>
    );
  }
  if (status === "failed" || status === "awaiting_processor") {
    return (
      <span className="source-status warning">
        <TriangleAlert size={14} />
      </span>
    );
  }
  return (
    <span className="source-status processing">
      <Clock3 size={14} />
    </span>
  );
}

