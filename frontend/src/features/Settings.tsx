import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Gauge,
  KeyRound,
  Link2,
  Settings2,
  ShieldCheck,
  Smartphone,
} from "lucide-react";
import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { ModelProviderConfig, User } from "../types";
import { useI18n } from "../lib/i18n";
import { GrowthContent } from "./Growth";
import { QualityContent } from "./Quality";

export type SettingsSection = "general" | "quality" | "growth";

const settingsSections: Array<{
  id: SettingsSection;
  label: string;
  description: string;
  icon: typeof Settings2;
}> = [
  {
    id: "general",
    label: "常规设置",
    description: "QQ 绑定、数据边界与模型",
    icon: Settings2,
  },
  {
    id: "quality",
    label: "质量控制",
    description: "自动准入与关系评分",
    icon: ShieldCheck,
  },
  {
    id: "growth",
    label: "自动生长",
    description: "深度、数量与扩散边界",
    icon: Gauge,
  },
];

export default function Settings({
  initialSection = "general",
  user,
}: {
  initialSection?: SettingsSection;
  user?: User;
}) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [section, setSection] = useState<SettingsSection>(initialSection);
  const [pairing, setPairing] = useState<{ code: string; expires_at: string } | null>(
    null,
  );
  const status = useQuery({ queryKey: ["qq-status"], queryFn: api.qqStatus });
  const models = useQuery({ queryKey: ["model-status"], queryFn: api.modelStatus });
  const modelConfigs = useQuery({
    queryKey: ["model-config"],
    queryFn: api.modelConfig,
  });
  const [modelDraft, setModelDraft] = useState<ModelProviderConfig[]>([]);
  const createCode = useMutation({
    mutationFn: api.createPairingCode,
    onSuccess: setPairing,
  });
  const revoke = useMutation({
    mutationFn: api.revokeQQBinding,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["qq-status"] }),
  });
  const saveModels = useMutation({
    mutationFn: () => api.saveModelConfig(modelDraft),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["model-status"] });
      void queryClient.invalidateQueries({ queryKey: ["model-config"] });
    },
  });
  const anonymize = useMutation({
    mutationFn: api.anonymizeData,
    onSuccess: () => queryClient.invalidateQueries(),
  });
  const removeData = useMutation({
    mutationFn: () => api.deleteData(user?.id ?? ""),
    onSuccess: () => {
      queryClient.clear();
      window.location.reload();
    },
  });

  useEffect(() => {
    setSection(initialSection);
  }, [initialSection]);
  useEffect(() => {
    if (modelConfigs.data) setModelDraft(modelConfigs.data);
  }, [modelConfigs.data]);

  return (
    <div className="page settings-page">
      <header className="page-header">
        <div>
          <p className="section-kicker">LOCAL CONTROL PLANE</p>
          <h1>{t("设置中心")}</h1>
          <p>{t("统一管理连接、模型、质量门控与自动生长边界。")}</p>
        </div>
      </header>

      <nav aria-label={t("设置分类")} className="settings-section-tabs" role="tablist">
        {settingsSections.map(({ id, label, description, icon: Icon }) => (
          <button
            aria-selected={section === id}
            className={section === id ? "active" : ""}
            key={id}
            onClick={() => setSection(id)}
            role="tab"
            type="button"
          >
            <Icon size={18} />
            <span>
              <strong>{t(label)}</strong>
              <small>{t(description)}</small>
            </span>
          </button>
        ))}
      </nav>

      {section === "general" && <div className="settings-grid">
        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">QQ + OPENCLAW</p>
              <h2>{t("随身捕获入口")}</h2>
            </div>
            <Smartphone size={18} />
          </div>
          <div className="settings-body">
            <div className={status.data?.bound ? "bind-status active" : "bind-status"}>
              <i />
              {status.data?.bound ? t("QQ 已绑定") : t("尚未绑定 QQ")}
            </div>
            {(status.data?.accounts ?? []).map((account) => (
              <div className="binding-row" key={account.binding_id}>
                <div>
                  <strong>{account.external_user_id}</strong>
                  <small>{account.account_id}</small>
                </div>
                <button
                  className="text-button"
                  onClick={() => revoke.mutate(account.binding_id)}
                  type="button"
                >
                  {t("撤销")}
                </button>
              </div>
            ))}
            <button
              className="primary-button full-width"
              disabled={createCode.isPending}
              onClick={() => createCode.mutate()}
              type="button"
            >
              <KeyRound size={16} />
              {t("生成一次性绑定码")}
            </button>
            {pairing && (
              <div className="pairing-code">
                <span>{t("在 QQ 私聊中发送")}</span>
                <strong>{pairing.code}</strong>
                <small>
                  {t("10 分钟内有效 · {time}", {
                    time: new Date(pairing.expires_at).toLocaleTimeString(),
                  })}
                </small>
              </div>
            )}
            <p className="settings-note">
              {t("OpenClaw 只作为消息通道，不持有 LadybugDB、SQLite 或任意 Cypher 权限。")}
            </p>
          </div>
        </section>

        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">PRIVACY POLICY</p>
              <h2>{t("数据边界")}</h2>
            </div>
            <ShieldCheck size={18} />
          </div>
          <div className="settings-body policy-list">
            <div>
              <Link2 size={16} />
              <div>
                <strong>{t("浏览器与 QQ 共用知识核心")}</strong>
                <span>{t("同一用户、节点、任务与治理队列。")}</span>
              </div>
            </div>
            <div>
              <ShieldCheck size={16} />
              <div>
                <strong>{t("L3 默认禁止外发")}</strong>
                <span>{t("模型路由无法绕过任务隐私策略。")}</span>
              </div>
            </div>
            <div>
              <KeyRound size={16} />
              <div>
                <strong>{t("内部服务凭据隔离")}</strong>
                <span>{t("Worker 与 Bridge 不读取用户会话 Cookie。")}</span>
              </div>
            </div>
          </div>
        </section>

        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">MODEL ENSEMBLE</p>
              <h2>{t("多模型交叉验证")}</h2>
            </div>
            <ShieldCheck size={18} />
          </div>
          <div className="settings-body policy-list">
            <div>
              <strong>{t("{count} 个模型", { count: models.data?.model_count ?? "—" })}</strong>
              <span>
                {models.data?.cross_validation_enabled
                  ? t("交叉验证已启用")
                  : t("当前仅单模型本地降级")}
              </span>
            </div>
            {(models.data?.models ?? []).map((model) => (
              <div key={`${model.name}-${model.provider}`}>
                <span>{model.name}</span>
                <small>
                  {model.provider} · {t(model.has_api_key ? "Key 已配置" : "Key 未配置")}
                </small>
              </div>
            ))}
            <p className="settings-note">
              {t("未配置 API Key 时不会调用外部模型，也不会产生外部模型费用。")}
            </p>
            <div className="model-config-list">
              {modelDraft.map((model, index) => (
                <div className="model-config-row" key={`${model.name}-${index}`}>
                  <input
                    placeholder={t("显示名称")}
                    value={model.name}
                    onChange={(event) => {
                      const next = [...modelDraft];
                      next[index] = { ...model, name: event.target.value };
                      setModelDraft(next);
                    }}
                  />
                  <select
                    value={model.provider}
                    onChange={(event) => {
                      const next = [...modelDraft];
                      next[index] = { ...model, provider: event.target.value };
                      setModelDraft(next);
                    }}
                  >
                    {["openai_compatible", "openai", "deepseek", "minimax", "local"].map((provider) => (
                      <option key={provider} value={provider}>{provider}</option>
                    ))}
                  </select>
                  <input
                    placeholder="Base URL"
                    value={model.base_url ?? ""}
                    onChange={(event) => {
                      const next = [...modelDraft];
                      next[index] = { ...model, base_url: event.target.value };
                      setModelDraft(next);
                    }}
                  />
                  <input
                    placeholder={t("模型名")}
                    value={model.model ?? ""}
                    onChange={(event) => {
                      const next = [...modelDraft];
                      next[index] = { ...model, model: event.target.value };
                      setModelDraft(next);
                    }}
                  />
                  <input
                    autoComplete="off"
                    placeholder={model.has_api_key ? t("Key 已配置，留空保留") : "API Key"}
                    type="password"
                    value={model.api_key ?? ""}
                    onChange={(event) => {
                      const next = [...modelDraft];
                      next[index] = { ...model, api_key: event.target.value };
                      setModelDraft(next);
                    }}
                  />
                  <button
                    className="text-button"
                    onClick={() => setModelDraft(modelDraft.filter((_item, itemIndex) => itemIndex !== index))}
                    type="button"
                  >
                    {t("移除")}
                  </button>
                </div>
              ))}
            </div>
            <div className="inline-actions">
              <button
                className="text-button"
                onClick={() =>
                  setModelDraft([
                    ...modelDraft,
                    {
                      name: `model-${modelDraft.length + 1}`,
                      provider: "openai_compatible",
                      base_url: "",
                      model: "",
                    },
                  ])
                }
                type="button"
              >
                {t("添加模型")}
              </button>
              <button
                className="primary-button"
                disabled={saveModels.isPending}
                onClick={() => saveModels.mutate()}
                type="button"
              >
                {t("保存 Provider 配置")}
              </button>
            </div>
            <p className="settings-note">
              {t("API Key 只写入本机 `data/model_providers.json`（权限 600），不会通过读取接口返回。")}
            </p>
          </div>
        </section>

        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">LOCAL DATA LIFECYCLE</p>
              <h2>{t("数据管理与备份")}</h2>
            </div>
            <ShieldCheck size={18} />
          </div>
          <div className="settings-body">
            <p className="settings-note">
              {t("所有业务数据保存在当前电脑。完整备份与恢复需先停止 API/Worker，然后运行 `scripts/backup.py` 与 `scripts/restore.py`。")}
            </p>
            <div className="inline-actions">
              <button className="text-button" onClick={() => void api.exportData()} type="button">
                {t("导出我的数据")}
              </button>
              <button className="text-button" disabled={anonymize.isPending} onClick={() => anonymize.mutate()} type="button">
                {t("匿名化来源文本")}
              </button>
              <button
                className="danger-button"
                disabled={!user || removeData.isPending}
                onClick={() => {
                  if (user && window.confirm(t("这会永久删除当前用户的全部本地数据，确定继续吗？"))) {
                    removeData.mutate();
                  }
                }}
                type="button"
              >
                {t("永久删除全部数据")}
              </button>
            </div>
          </div>
        </section>
      </div>
      }

      {section === "quality" && <QualityContent />}
      {section === "growth" && <GrowthContent />}
    </div>
  );
}

