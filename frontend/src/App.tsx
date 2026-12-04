import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "./api/client";
import Login from "./components/Login";
import Sidebar, { type View } from "./components/Sidebar";
import Dashboard from "./features/Dashboard";
import EventTimeline from "./features/EventTimeline";
import GraphWorkspace from "./features/GraphWorkspace";
import Growth from "./features/Growth";
import Inbox from "./features/Inbox";
import Quality from "./features/Quality";
import Reports from "./features/Reports";
import Settings from "./features/Settings";
import Tasks from "./features/Tasks";
import Topics from "./features/Topics";
import Workbench from "./features/Workbench";
import { useEventStream } from "./hooks/useEventStream";

const validViews: View[] = [
  "dashboard",
  "graph",
  "inbox",
  "workbench",
  "tasks",
  "quality",
  "topics",
  "growth",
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
    void queryClient.invalidateQueries({ queryKey: ["sources"] });
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    void queryClient.invalidateQueries({ queryKey: ["task"] });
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
            onOpenQuality={() => navigate("quality")}
            onOpenGraph={() => navigate("graph")}
          />
        )}
        {view === "graph" && <GraphWorkspace />}
        {view === "quality" && <Quality />}
        {view === "topics" && <Topics />}
        {view === "growth" && <Growth />}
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
        {view === "inbox" && <Inbox />}
        {view === "workbench" && <Workbench />}
        {view === "tasks" && <Tasks />}
        {view === "reports" && <Reports />}
        {view === "settings" && <Settings />}
      </main>
    </div>
  );
}

