import {
  CalendarDays,
  CheckCircle2,
  Flame,
  Focus,
  History,
  Globe2,
  PanelLeftClose,
  PanelLeftOpen,
  ScanSearch,
  Satellite,
  GitCompareArrows,
  type LucideIcon,
} from "lucide-react";
import type { RouteId } from "../hooks/useHashRoute";
import { API_HOST_LABEL } from "../services/api";
import type { ApiStatus } from "../types/fire";

const NAV_ITEMS: { id: RouteId; label: string; icon: LucideIcon }[] = [
  { id: "overview", label: "Global Overview", icon: Globe2 },
  { id: "explorer", label: "Fire Explorer", icon: Flame },
  { id: "calendar", label: "Fire Calendar", icon: CalendarDays },
  { id: "historical", label: "Historical Analysis", icon: History },
  { id: "sensors", label: "Sensor Comparison", icon: Satellite },
  { id: "regional", label: "Regional Analysis", icon: Focus },
  { id: "clusters", label: "Fire Clusters", icon: ScanSearch },
  { id: "quality", label: "Data Quality", icon: CheckCircle2 },
  { id: "matching", label: "Terra–Aqua Matching", icon: GitCompareArrows },
];

interface SidebarProps {
  route: RouteId;
  collapsed: boolean;
  apiStatus: ApiStatus;
  onToggle: () => void;
  onNavigate: (id: RouteId) => void;
}

export default function Sidebar({ route, collapsed, apiStatus, onToggle, onNavigate }: SidebarProps) {
  return (
    <aside className={`sidebar ${collapsed ? "collapsed" : ""}`} data-testid="sidebar">
      <div className="sidebar-head">
        {!collapsed && <span className="sidebar-label">Workspace</span>}
        <button
          className="sidebar-toggle"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          data-testid="sidebar-toggle-button"
          onClick={onToggle}
        >
          {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
        </button>
      </div>

      <nav className="nav" aria-label="Main navigation">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
          <a
            key={id}
            href={`#${id}`}
            className={`nav-item ${route === id ? "active" : ""}`}
            title={collapsed ? label : undefined}
            aria-current={route === id ? "page" : undefined}
            data-testid={`sidebar-item-${id}`}
            onClick={(e) => {
              e.preventDefault();
              onNavigate(id);
            }}
          >
            <Icon size={16} strokeWidth={1.8} />
            <span className="nav-text">{label}</span>
          </a>
        ))}
      </nav>

      <div className="sidebar-foot" data-testid="sidebar-api-status" title={`Backend API · ${apiStatus}`}>
        <span className={`status-dot ${apiStatus === "Connected" ? "online" : apiStatus === "Offline" ? "offline" : ""}`} />
        {!collapsed && (
          <div className="api-text">
            <span>Backend API</span>
            <strong data-testid="api-status-value">{apiStatus}</strong>
            <small className="mono">{API_HOST_LABEL}</small>
          </div>
        )}
      </div>
    </aside>
  );
}
