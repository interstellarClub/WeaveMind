import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "./api/client";
import Login from "./components/Login";
import Sidebar, { type View } from "./components/Sidebar";
import Dashboard from "./features/Dashboard";
import EventTimeline from "./features/EventTimeline";
import Governance from "./features/Governance";
import GraphWorkspace from "./features/GraphWorkspace";
import Placeholder from "./features/Placeholder";
import { useEventStream } from "./hooks/useEventStream";

const validViews: View[] = [
  "dashboard",
  "graph",
  "inbox",
  "workbench",
  "tasks",
  "governance",
  "reports",
  "timeline",
  "settings",
];

function initialView(): View {
  const hash = window.location.hash.replace("#/", "") as View;
  return validViews.includes(hash) ? hash : "dashboard";
}

export default function App() {
  const queryClient = useQueryClient();
  const [view, setView] = useState<View>(initialView);
  const me = useQuery({
    queryKey: ["me"],
    queryFn: api.me,
    retry: false,
  });

  const handleEvent = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["events"] });
    void queryClient.invalidateQueries({ queryKey: ["overview"] });
    void queryClient.invalidateQueries({ queryKey: ["pending"] });
    void queryClient.invalidateQueries({ queryKey: ["nodes"] });
    void queryClient.invalidateQueries({ queryKey: ["subgraph"] });
  }, [queryClient]);
  const connected = useEventStream(handleEvent);

  useEffect(() => {
    const onHash = () => setView(initialView());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const navigate = (next: View) => {
    window.location.hash = `/${next}`;
    setView(next);
  };

  if (me.isPending) {
    return <div className="app-loading">正在连接本地知识空间…</div>;
  }
  if (me.isError) {
    if (me.error instanceof ApiError && me.error.status === 401) {
      return (
        <Login
          onLogin={() => {
            void queryClient.invalidateQueries();
          }}
        />
      );
    }
    return <div className="app-loading">无法连接后端：{me.error.message}</div>;
  }
  if (!me.data) return null;

  return (
    <div className="app-shell">
      <Sidebar
        connected={connected}
        onLogout={async () => {
          await api.logout();
          queryClient.clear();
          void me.refetch();
        }}
        onNavigate={navigate}
        user={me.data}
        view={view}
      />
      <main className="main-content">
        {view === "dashboard" && (
          <Dashboard
            onOpenGovernance={() => navigate("governance")}
            onOpenGraph={() => navigate("graph")}
          />
        )}
        {view === "graph" && <GraphWorkspace />}
        {view === "governance" && <Governance />}
        {view === "timeline" && (
          <div className="page">
            <header className="page-header">
              <div>
                <p className="section-kicker">EVIDENCE LOG</p>
                <h1>演化时间线</h1>
                <p>每一次图谱变化都来自持久化后端事件。</p>
              </div>
            </header>
            <EventTimeline />
          </div>
        )}
        {view === "inbox" && (
          <Placeholder
            title="灵感收件箱"
            description="文字、语音、图片和文档的统一摄入入口将在下一阶段接入。"
          />
        )}
        {view === "workbench" && (
          <Placeholder
            title="AI 工作台"
            description="发散、融合、深化、批判与深度研究会进入可恢复的 Agent DAG。"
          />
        )}
        {view === "tasks" && (
          <Placeholder
            title="任务中心"
            description="持久任务、阶段事件、重试与取消能力将在后续阶段接入。"
          />
        )}
        {view === "reports" && (
          <Placeholder
            title="报告中心"
            description="带真实引用和证据快照的研究报告将在这里管理。"
          />
        )}
        {view === "settings" && (
          <Placeholder
            title="设置"
            description="模型 Provider、隐私策略、QQ 绑定与备份将在后续阶段配置。"
          />
        )}
      </main>
    </div>
  );
}

