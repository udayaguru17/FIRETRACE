import { useEffect, useRef, useState } from "react";
import { Bell, Flame, Maximize2, Minimize2 } from "lucide-react";

type Menu = "alerts" | "profile" | null;

interface TopBarProps {
  onOpenAlerts: () => void;
}

export default function TopBar({ onOpenAlerts }: TopBarProps) {
  const [menu, setMenu] = useState<Menu>(null);
  const [isFullscreen, setIsFullscreen] = useState(Boolean(document.fullscreenElement));
  const ref = useRef<HTMLDivElement>(null);
  const fullscreenSupported = Boolean(document.fullscreenEnabled);

  useEffect(() => {
    const onChange = () => setIsFullscreen(Boolean(document.fullscreenElement));
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setMenu(null);
    };
    document.addEventListener("fullscreenchange", onChange);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("fullscreenchange", onChange);
      document.removeEventListener("mousedown", onClick);
    };
  }, []);

  const toggleFullscreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void document.documentElement.requestFullscreen();
  };

  return (
    <header className="topbar" data-testid="topbar">
      <div className="topbar-brand">
        <div className="brand-mark" aria-hidden>
          <Flame size={17} />
        </div>
        <div className="brand-text">
          <span className="brand-name" data-testid="brand-name">FIRETRACE</span>
          <span className="brand-sub">Satellite Fire Intelligence</span>
        </div>
      </div>

      <div className="topbar-context" data-testid="topbar-study-context">
        <span className="context-label">Coverage</span>
        <span className="context-value">Global fire monitoring</span>
        <span className="context-sep" />
        <span className="context-value mono">NASA satellite observations</span>
      </div>

      <div className="topbar-actions" ref={ref}>
        <span className="env-tag" data-testid="environment-tag">GLOBAL DATA</span>

        <div className="menu-anchor">
          <button
            className="icon-btn"
            aria-label="Notifications"
            data-testid="topbar-notifications-button"
            onClick={() => setMenu(menu === "alerts" ? null : "alerts")}
          >
            <Bell size={17} />
          </button>
          {menu === "alerts" && (
            <div className="menu" data-testid="notifications-menu">
              <div className="menu-title">Notifications</div>
              <p className="menu-empty">No alerts. Alerts are generated from processed satellite observations.</p>
              <button
                className="menu-link"
                data-testid="notifications-open-alerts"
                onClick={() => {
                  setMenu(null);
                  onOpenAlerts();
                }}
              >
                Open alerts
              </button>
            </div>
          )}
        </div>

        {fullscreenSupported && (
          <button
            className="icon-btn"
            aria-label={isFullscreen ? "Exit fullscreen" : "Enter fullscreen"}
            data-testid="topbar-fullscreen-button"
            onClick={toggleFullscreen}
          >
            {isFullscreen ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
          </button>
        )}

        <div className="menu-anchor">
          <button
            className="avatar"
            aria-label="User profile"
            data-testid="topbar-profile-button"
            onClick={() => setMenu(menu === "profile" ? null : "profile")}
          >
            FT
          </button>
          {menu === "profile" && (
            <div className="menu" data-testid="profile-menu">
              <div className="menu-title">FIRETRACE workspace</div>
              <div className="menu-row"><span>Workspace</span><strong>01</strong></div>
              <div className="menu-row"><span>Environment</span><strong>Development build</strong></div>
              <div className="menu-row"><span>Version</span><strong className="mono">v0.1.0</strong></div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
