import {
  Activity,
  FolderTree,
  Gauge,
  Inbox,
  LayoutDashboard,
  Library,
  LogOut,
  Network,
  Settings2,
  Sparkles,
  SquareKanban,
} from "lucide-react";

import type { User } from "../types";

export type View =
  | "dashboard"
  | "graph"
  | "inbox"
  | "workbench"
  | "tasks"
  | "quality"
  | "topics"
  | "growth"
  | "reports"
  | "timeline"
  | "settings";

const navigation: { id: View; label: string; icon: typeof Network }[] = [
  { id: "dashboard", label: "总览", icon: LayoutDashboard },
  { id: "graph", label: "灵感图谱", icon: Network },
  { id: "inbox", label: "灵感收件箱", icon: Inbox },
  { id: "workbench", label: "AI 工作台", icon: Sparkles },
  { id: "tasks", label: "任务中心", icon: SquareKanban },
  { id: "quality", label: "质量控制", icon: Activity },
  { id: "topics", label: "主题中心", icon: FolderTree },
  { id: "growth", label: "自动生长", icon: Gauge },
  { id: "reports", label: "报告中心", icon: Library },
  { id: "timeline", label: "演化时间线", icon: Activity },
  { id: "settings", label: "设置", icon: Settings2 },
];

interface Props {
  view: View;
  user: User;
  connected: boolean;
  onNavigate: (view: View) => void;
  onLogout: () => void;
}

export default function Sidebar({
  view,
  user,
  connected,
  onNavigate,
  onLogout,
}: Props) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-icon">
          <Network size={18} />
        </span>
        <div>
          <strong>WeaveMind</strong>
          <small>灵感图谱</small>
        </div>
      </div>
      <nav>
        {navigation.map(({ id, label, icon: Icon }) => (
          <button
            className={view === id ? "nav-item active" : "nav-item"}
            key={id}
            onClick={() => onNavigate(id)}
            type="button"
          >
            <Icon size={17} />
            {label}
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <div className="connection">
          <i className={connected ? "live" : ""} />
          {connected ? "实时事件已连接" : "正在连接事件流"}
        </div>
        <div className="profile">
          <span>{user.display_name.slice(0, 1).toUpperCase()}</span>
          <div>
            <strong>{user.display_name}</strong>
            <small>@{user.username}</small>
          </div>
          <button aria-label="退出登录" onClick={onLogout} type="button">
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </aside>
  );
}

