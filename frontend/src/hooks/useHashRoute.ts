import { useCallback, useSyncExternalStore } from "react";

export type RouteId =
  | "overview"
  | "explorer"
  | "calendar"
  | "historical"
  | "sensors"
  | "regional"
  | "clusters"
  | "quality"
  | "matching"
  | "risk"
  | "layers"
  | "heatmap"
  | "alerts"
  | "export"
  | "settings";

const ROUTES: RouteId[] = ["overview", "explorer", "calendar", "historical", "sensors", "regional", "clusters", "quality", "matching", "layers", "heatmap", "alerts", "export", "settings"];

// Routes rendered on the globe workspace; the rest open as a section view.
export const MAP_ROUTES: RouteId[] = ["overview", "explorer", "layers", "heatmap"];

// Previous UI anchors (#map, #history) keep working.
const LEGACY: Record<string, RouteId> = { map: "explorer", history: "historical" };

function readRoute(): RouteId {
  const raw = window.location.hash.replace(/^#\/?/, "");
  if (LEGACY[raw]) return LEGACY[raw];
  return (ROUTES as string[]).includes(raw) ? (raw as RouteId) : "overview";
}

function subscribe(callback: () => void) {
  window.addEventListener("hashchange", callback);
  return () => window.removeEventListener("hashchange", callback);
}

export function useHashRoute(): [RouteId, (id: RouteId) => void] {
  const route = useSyncExternalStore(subscribe, readRoute, () => "overview" as RouteId);
  const navigate = useCallback((id: RouteId) => {
    window.location.hash = id;
  }, []);
  return [route, navigate];
}
