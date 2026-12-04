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
}: {
  initialSection?: SettingsSection;
}) {
  const queryClient = useQueryClient();
  const [section, setSection] = useState<SettingsSection>(initialSection);
  const [pairing, setPairing] = useState<{ code: string; expires_at: string } | null>(
    null,
  );
  const status = useQuery({ queryKey: ["qq-status"], queryFn: api.qqStatus });
  const models = useQuery({ queryKey: ["model-status"], queryFn: api.modelStatus });
  const createCode = useMutation({
    mutationFn: api.createPairingCode,
    onSuccess: setPairing,
  });
  const revoke = useMutation({
    mutationFn: api.revokeQQBinding,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["qq-status"] }),
  });

  useEffect(() => {
    setSection(initialSection);
  }, [initialSection]);

  return (
    <div className="page settings-page">
      <header className="page-header">
        <div>
          <p className="section-kicker">LOCAL CONTROL PLANE</p>
          <h1>设置中心</h1>
          <p>统一管理连接、模型、质量门控与自动生长边界。</p>
        </div>
      </header>

      <nav aria-label="设置分类" className="settings-section-tabs" role="tablist">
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
              <strong>{label}</strong>
              <small>{description}</small>
            </span>
          </button>
        ))}
      </nav>

      {section === "general" && <div className="settings-grid">
        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">QQ + OPENCLAW</p>
              <h2>随身捕获入口</h2>
            </div>
            <Smartphone size={18} />
          </div>
          <div className="settings-body">
            <div className={status.data?.bound ? "bind-status active" : "bind-status"}>
              <i />
              {status.data?.bound ? "QQ 已绑定" : "尚未绑定 QQ"}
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
                  撤销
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
              生成一次性绑定码
            </button>
            {pairing && (
              <div className="pairing-code">
                <span>在 QQ 私聊中发送</span>
                <strong>{pairing.code}</strong>
                <small>
                  10 分钟内有效 ·{" "}
                  {new Date(pairing.expires_at).toLocaleTimeString("zh-CN")}
                </small>
              </div>
            )}
            <p className="settings-note">
              OpenClaw 只作为消息通道，不持有 LadybugDB、SQLite 或任意 Cypher 权限。
            </p>
          </div>
        </section>

        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">PRIVACY POLICY</p>
              <h2>数据边界</h2>
            </div>
            <ShieldCheck size={18} />
          </div>
          <div className="settings-body policy-list">
            <div>
              <Link2 size={16} />
              <div>
                <strong>浏览器与 QQ 共用知识核心</strong>
                <span>同一用户、节点、任务与治理队列。</span>
              </div>
            </div>
            <div>
              <ShieldCheck size={16} />
              <div>
                <strong>L3 默认禁止外发</strong>
                <span>模型路由无法绕过任务隐私策略。</span>
              </div>
            </div>
            <div>
              <KeyRound size={16} />
              <div>
                <strong>内部服务凭据隔离</strong>
                <span>Worker 与 Bridge 不读取用户会话 Cookie。</span>
              </div>
            </div>
          </div>
        </section>

        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">MODEL ENSEMBLE</p>
              <h2>多模型交叉验证</h2>
            </div>
            <ShieldCheck size={18} />
          </div>
          <div className="settings-body policy-list">
            <div>
              <strong>{models.data?.model_count ?? "—"} 个模型</strong>
              <span>
                {models.data?.cross_validation_enabled
                  ? "交叉验证已启用"
                  : "当前仅单模型本地降级"}
              </span>
            </div>
            {(models.data?.models ?? []).map((model) => (
              <div key={`${model.name}-${model.provider}`}>
                <span>{model.name}</span>
                <small>
                  {model.provider} · {model.has_api_key ? "Key 已配置" : "Key 未配置"}
                </small>
              </div>
            ))}
            <p className="settings-note">
              未配置 API Key 时不会调用外部模型，也不会产生外部模型费用。
            </p>
          </div>
        </section>
      </div>
      }

      {section === "quality" && <QualityContent />}
      {section === "growth" && <GrowthContent />}
    </div>
  );
}

