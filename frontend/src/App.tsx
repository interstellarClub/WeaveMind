import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "./api/client";
import Login from "./components/Login";
import PageTopbar from "./components/PageTopbar";
import type { View } from "./components/Sidebar";
import Dashboard from "./features/Dashboard";
import EventTimeline from "./features/EventTimeline";
import Inbox from "./features/Inbox";
import Materials from "./features/Materials";
import Reports from "./features/Reports";
import Settings from "./features/Settings";
import Tasks from "./features/Tasks";
import Topics from "./features/Topics";
import UnifiedGraphWorkspace from "./features/UnifiedGraphWorkspace";
import Workbench from "./features/Workbench";
import { useEventStream } from "./hooks/useEventStream";
import { useI18n } from "./lib/i18n";

const validViews: View[] = [
  "dashboard",
  "graph",
  "inbox",
  "workbench",
  "tasks",
  "quality",
  "topics",
  "materials",
  "growth",
  "reports",
  "timeline",
  "settings",
];

function initialView(): View {
  const hash = window.location.hash.replace("#/", "") as View;
  return validViews.includes(hash) ? hash : "graph";
}

export default function App() {
  const queryClient = useQueryClient();
  const { t } = useI18n();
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
    return <div className="app-loading">{t("正在连接本地知识空间…")}</div>;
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
    return (
      <div className="app-loading">
        {t("无法连接后端：{message}", { message: me.error.message })}
      </div>
    );
  }
  if (!me.data) return null;

  const shellView = view === "quality" || view === "growth" ? "settings" : view;

  return (
    <div className="app-shell graph-app-shell">
      <main className={view === "graph" ? "main-content" : "main-content with-page-topbar"}>
        {view !== "graph" && (
          <PageTopbar
            connected={connected}
            onLogout={async () => {
              await api.logout();
              queryClient.clear();
              void me.refetch();
            }}
            onNavigate={navigate}
            user={me.data}
            view={shellView}
          />
        )}
        {view === "dashboard" && (
          <Dashboard
            onOpenQuality={() => navigate("quality")}
            onOpenGraph={() => navigate("graph")}
          />
        )}
        {view === "graph" && <UnifiedGraphWorkspace onNavigate={navigate} />}
        {view === "quality" && <Settings initialSection="quality" user={me.data} />}
        {view === "topics" && <Topics />}
        {view === "materials" && <Materials />}
        {view === "growth" && <Settings initialSection="growth" user={me.data} />}
        {view === "timeline" && (
          <div className="page">
            <header className="page-header">
              <div>
                <p className="section-kicker">EVIDENCE LOG</p>
                <h1>{t("演化时间线")}</h1>
                <p>{t("每一次图谱变化都来自持久化后端事件。")}</p>
              </div>
            </header>
            <EventTimeline />
          </div>
        )}
        {view === "inbox" && <Inbox />}
        {view === "workbench" && <Workbench />}
        {view === "tasks" && <Tasks />}
        {view === "reports" && <Reports />}
        {view === "settings" && <Settings user={me.data} />}
      </main>
    </div>
  );
}

