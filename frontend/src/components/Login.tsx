import { FormEvent, useState } from "react";
import { ArrowRight, Network } from "lucide-react";

import { ApiError, api } from "../api/client";
import type { User } from "../types";

interface Props {
  onLogin: (user: User) => void;
}

export default function Login({ onLogin }: Props) {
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
      setError(caught instanceof ApiError ? caught.message : "登录失败，请稍后重试");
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
          让想法之间
          <span>真正发生连接</span>
        </h1>
        <p className="lede">
          捕获灵感、发现关系、审查证据，并观察知识如何持续演化。
        </p>
      </section>
      <form className="login-card" onSubmit={submit}>
        <div>
          <p className="section-kicker">欢迎回来</p>
          <h2>进入图谱工作台</h2>
        </div>
        <label>
          用户名
          <input
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
        </label>
        <label>
          密码
          <input
            autoComplete="current-password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="输入本地账号密码"
          />
        </label>
        {error && <p className="form-error">{error}</p>}
        <button className="primary-button" disabled={busy} type="submit">
          {busy ? "正在验证…" : "登录"}
          <ArrowRight size={17} />
        </button>
        <p className="login-note">数据保存在你的本地工作区</p>
      </form>
    </main>
  );
}

