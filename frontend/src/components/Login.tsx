import { FormEvent, useState } from "react";
import { ArrowRight, Network } from "lucide-react";

import { ApiError, api } from "../api/client";
import { LanguageToggle, useI18n } from "../lib/i18n";
import type { User } from "../types";

interface Props {
  onLogin: (user: User) => void;
}

export default function Login({ onLogin }: Props) {
  const { t } = useI18n();
  const [username, setUsername] = useState("demo.owner");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api.login(username, password);
      onLogin(result.user);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : t("登录失败，请稍后重试"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-page">
      <div className="login-orbit orbit-a" />
      <div className="login-orbit orbit-b" />
      <section className="login-copy">
        <div className="brand-mark">
          <Network size={22} />
          WeaveMind
        </div>
        <p className="overline">PERSONAL COGNITIVE ATLAS</p>
        <h1>
          {t("让想法之间")}
          <span>{t("真正发生连接")}</span>
        </h1>
        <p className="lede">
          {t("捕获灵感、发现关系、审查证据，并观察知识如何持续演化。")}
        </p>
      </section>
      <form className="login-card" onSubmit={submit}>
        <LanguageToggle compact />
        <div>
          <p className="section-kicker">{t("欢迎回来")}</p>
          <h2>{t("进入图谱工作台")}</h2>
        </div>
        <label>
          {t("用户名")}
          <input
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
        </label>
        <label>
          {t("密码")}
          <input
            autoComplete="current-password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder={t("输入本地账号密码")}
          />
        </label>
        {error && <p className="form-error">{error}</p>}
        <button className="primary-button" disabled={busy} type="submit">
          {busy ? t("正在验证…") : t("登录")}
          <ArrowRight size={17} />
        </button>
        <p className="login-note">{t("数据保存在你的本地工作区")}</p>
      </form>
    </main>
  );
}

