import {
  FolderTree,
  LayoutDashboard,
  Library,
  LogOut,
  Network,
  Settings2,
  SquareKanban,
} from "lucide-react";

import type { User } from "../types";
import { LanguageToggle, useI18n } from "../lib/i18n";
import type { View } from "./Sidebar";

const navigation: Array<{
  id: View;
  label: string;
  icon: typeof Network;
}> = [
  { id: "dashboard", label: "总览", icon: LayoutDashboard },
  { id: "tasks", label: "任务中心", icon: SquareKanban },
  { id: "topics", label: "主题中心", icon: FolderTree },
  { id: "materials", label: "素材库", icon: Library },
  { id: "reports", label: "报告中心", icon: Library },
  { id: "settings", label: "设置中心", icon: Settings2 },
];

export default function PageTopbar({
  view,
  user,
  connected,
  onNavigate,
  onLogout,
}: {
  view: View;
  user: User;
  connected: boolean;
  onNavigate: (view: View) => void;
  onLogout: () => void;
}) {
  const { t } = useI18n();
  return (
    <header className="page-topbar">
      <button className="page-topbar-brand" onClick={() => onNavigate("graph")} type="button">
        <Network size={17} />
        <span>WeaveMind</span>
      </button>
      <nav aria-label={t("主导航")}>
        {navigation.map(({ id, label, icon: Icon }) => (
          <button
            className={view === id ? "active" : ""}
            key={id}
            onClick={() => onNavigate(id)}
            type="button"
          >
            <Icon size={14} />
            {t(label)}
          </button>
        ))}
      </nav>
      <div className="page-topbar-account">
        <LanguageToggle compact />
        <span className={connected ? "connection-dot live" : "connection-dot"} />
        <span>{user.display_name}</span>
        <button aria-label={t("退出登录")} onClick={onLogout} type="button">
          <LogOut size={15} />
        </button>
      </div>
    </header>
  );
}
