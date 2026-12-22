import { useCallback, useEffect, useMemo, useState } from "react";
import { PanelRightOpen, SatelliteDish } from "lucide-react";
import "./App.css";
import TopBar from "./components/TopBar";
import Sidebar from "./components/Sidebar";
import GlobeMap from "./components/GlobeMap";
import ControlPanel from "./components/ControlPanel";
import Timeline from "./components/Timeline";
import IntelligenceExplorer from "./components/IntelligenceExplorer";
import SectionView from "./components/views/SectionView";
import { DEFAULT_REGION, SENSOR_LABELS } from "./config/study";
import { MAP_ROUTES, useHashRoute, type RouteId } from "./hooks/useHashRoute";
import { useApiStatus, useHistoricalAnalytics, useHistoricalDatasetSummary } from "./hooks/useAppData";
import {
  computeStats,
  filterObservations,
  matchesSensor,
  monthlyCounts,
} from "./lib/fireFilters";
import type { FocusRequest, MapSettings, RegionKey, SensorFilter, TimeInterval } from "./types/fire";
import type { GeographicBounds } from "./services/observations";
import type { GeographicPlace } from "./services/geography";
import type { ObservationLoadState } from "./components/GlobeMap";

const DEFAULT_SETTINGS: MapSettings = {
  projection: "globe",
  playbackMs: 1200,
};

function formatObservationCount(observations: ReturnType<typeof filterObservations>): string {
  const total = observations.reduce(
    (count, observation) => count + (observation.observation_count ?? 1),
    0,
  );
  return total.toLocaleString("en-US");
}

function App() {
  const [route, navigate] = useHashRoute();
  const apiStatus = useApiStatus();
  const { summary, status: summaryStatus } = useHistoricalDatasetSummary();
  const [observationState, setObservationState] = useState<ObservationLoadState>({
    observations: [],
    status: "loading",
    mode: "grid",
    hasMore: false,
    error: null,
  });
  const observations = observationState.observations;
  const datasetStatus = observationState.status === "loading"
    ? "loading"
    : observationState.status === "error"
      ? "error"
      : "ready";

  const years = useMemo(() => summary?.yearly_counts.map((item) => item.year) ?? [], [summary]);
  const [selectedDate, setSelectedDate] = useState(() => {
    const today = new Date().toISOString().slice(0, 10);
    return today > "2025-12-31" ? "2025-12-31" : today;
  });
  const analyticsState = useHistoricalAnalytics(
    selectedDate,
    selectedDate,
    route === "historical" || route === "sensors",
  );
  const [selectedHour, setSelectedHour] = useState(() => new Date().getUTCHours());
  const year = Number(selectedDate.slice(0, 4));
  const month = Number(selectedDate.slice(5, 7)) - 1;
  const [sensor, setSensor] = useState<SensorFilter>("both");
  const timeInterval: TimeInterval = "month";
  const [playing, setPlaying] = useState(false);
  const [settings, setSettings] = useState<MapSettings>(DEFAULT_SETTINGS);
  const [region, setRegion] = useState<RegionKey>(DEFAULT_REGION);
  const [focus, setFocus] = useState<FocusRequest>({ region: DEFAULT_REGION, seq: 0 });
  const [visibleBounds, setVisibleBounds] = useState<GeographicBounds | null>(null);
  const [panelOpen, setPanelOpen] = useState(() => window.innerWidth >= 1024);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => window.innerWidth < 1280);

  const filter = { year, month, interval: timeInterval, sensor };
  const filtered = useMemo(() => filterObservations(observations, filter), [observations, year, month, timeInterval, sensor]); // eslint-disable-line react-hooks/exhaustive-deps
  const counts = useMemo(() => monthlyCounts(observations, year, sensor), [observations, year, sensor]);
  const yearObservations = useMemo(
    () => observations.filter((o) => o.acq_date.startsWith(String(year)) && matchesSensor(o, sensor)),
    [observations, year, sensor],
  );
  const stats = useMemo(() => computeStats(filtered), [filtered]);
  const hasData = observations.length > 0;
  const periodLabel = `${selectedDate} · ${String(selectedHour).padStart(2, "0")}:00 UTC`;
  const isMapRoute = MAP_ROUTES.includes(route);

  useEffect(() => {
    if (summaryStatus !== "ready" || !summary) return;
    if (selectedDate < summary.date_from || selectedDate > summary.date_to) {
      setSelectedDate(summary.date_to);
    }
  }, [selectedDate, summary, summaryStatus]);

  const flyTo = useCallback((r: RegionKey) => {
    setRegion(r);
    setFocus((f) => ({ region: r, seq: f.seq + 1 }));
  }, []);

  const focusLocation = useCallback((location: Pick<GeographicPlace, "longitude" | "latitude"> & { altitude: number }) => {
    setFocus((current) => ({
      region: current.region,
      seq: current.seq + 1,
      destination: {
        longitude: location.longitude,
        latitude: location.latitude,
        altitude: location.altitude,
      },
    }));
  }, []);

  const updateVisibleBounds = useCallback((bounds: GeographicBounds) => {
    if (route !== "explorer") return;
    setVisibleBounds((current) => (
      current
      && current.west === bounds.west
      && current.south === bounds.south
      && current.east === bounds.east
      && current.north === bounds.north
        ? current
        : bounds
    ));
  }, [route]);

  const patchSettings = useCallback((patch: Partial<MapSettings>) => setSettings((s) => ({ ...s, ...patch })), []);

  const handleNavigate = (id: RouteId) => {
    navigate(id);
    if (id === "overview") {
      setPanelOpen(true);
      flyTo("global");
    }
    if (id === "explorer") {
      setPanelOpen(false);
      flyTo("study");
    }
    if (id === "layers") {
      setPanelOpen(true);
      window.setTimeout(() => document.getElementById("layers-section")?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 50);
    }
  };

  const stepTime = useCallback((direction: -1 | 1) => {
    const current = new Date(`${selectedDate}T${String(selectedHour).padStart(2, "0")}:00:00Z`);
    current.setUTCHours(current.getUTCHours() + direction);
    let nextDate = current.toISOString().slice(0, 10);
    let nextHour = current.getUTCHours();
    if (summary && nextDate < summary.date_from) {
      nextDate = summary.date_from;
      nextHour = 0;
    } else if (summary && nextDate > summary.date_to) {
      nextDate = summary.date_to;
      nextHour = 23;
    }
    setSelectedDate(nextDate);
    setSelectedHour(nextHour);
  }, [selectedDate, selectedHour, summary]);

  const changeYear = useCallback((nextYear: number) => {
    const [, monthPart, dayPart] = selectedDate.split("-").map(Number);
    const monthIndex = monthPart - 1;
    const lastDay = new Date(Date.UTC(nextYear, monthIndex + 1, 0)).getUTCDate();
    setSelectedDate(`${nextYear}-${String(monthIndex + 1).padStart(2, "0")}-${String(Math.min(dayPart, lastDay)).padStart(2, "0")}`);
  }, [selectedDate]);

  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => stepTime(1), settings.playbackMs);
    return () => window.clearInterval(id);
  }, [playing, settings.playbackMs, stepTime]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (!isMapRoute || ["INPUT", "SELECT", "TEXTAREA", "BUTTON"].includes(tag)) return;
      if (e.code === "Space") {
        e.preventDefault();
        setPlaying((v) => !v);
      } else if (e.key === "ArrowRight") stepTime(1);
      else if (e.key === "ArrowLeft") stepTime(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isMapRoute, stepTime]);

  const emptyMessage = (() => {
    if (observationState.status === "loading") return { title: "Loading NASA fire observations", text: observationState.mode === "grid" ? "The visible map area is being aggregated from the historical archive." : "Querying a bounded page of source observations for the visible area." };
    if (observationState.status === "error") return { title: "Observation query failed", text: observationState.error ?? "The backend could not return observation data." };
    if (observationState.status === "empty") return { title: `No ${SENSOR_LABELS[sensor]} detections in this view`, text: `${selectedDate} · imagery lighting is set to ${String(selectedHour).padStart(2, "0")}:00 UTC.` };
    if (filtered.length === 0) return { title: `No ${SENSOR_LABELS[sensor]} detections recorded`, text: `${periodLabel} · try another date or sensor.` };
    return null;
  })();

  return (
    <div className="app-shell">
      <TopBar onOpenAlerts={() => handleNavigate("alerts")} />
      <div className="app-body">
        <Sidebar
          route={route}
          collapsed={sidebarCollapsed}
          apiStatus={apiStatus}
          onToggle={() => setSidebarCollapsed((v) => !v)}
          onNavigate={handleNavigate}
        />

        <main className={`workspace ${panelOpen ? "panel-open" : ""}`} data-testid="workspace">
          <GlobeMap
            settings={settings}
            focus={focus}
            panelOpen={panelOpen}
            date={selectedDate}
            hour={selectedHour}
            sensor={sensor}
            onObservationDataChange={setObservationState}
            onViewportBoundsChange={updateVisibleBounds}
            onProjectionChange={(projection) => patchSettings({ projection })}
            onResetView={() => flyTo(DEFAULT_REGION)}
            onFocusStudy={() => flyTo("study")}
          />

          <div className="map-legend" data-testid="map-legend">
            <span><i className="sensor-glyph modis" /> MODIS</span>
            <span><i className="sensor-glyph viirs" /> VIIRS</span>
            <span>
              <i className={`observation-status-dot ${observationState.status === "ready" ? "online" : ""}`} />
              {observationState.status === "loading"
                ? "Loading observations"
                : observationState.mode === "grid"
                  ? `Aggregated grid · ${formatObservationCount(observations)} detections`
                  : `Source points · ${formatObservationCount(observations)}${observationState.hasMore ? " shown (more available)" : ""}`}
            </span>
          </div>

          {route === "explorer" && (
            <IntelligenceExplorer
              date={selectedDate}
              sensor={sensor}
              summary={summary}
              bounds={visibleBounds}
              onSensorChange={setSensor}
              onLocationSelected={focusLocation}
              onClose={() => handleNavigate("overview")}
            />
          )}

          {emptyMessage && (
            <div className="map-empty" data-testid="map-empty-state">
              <SatelliteDish size={15} />
              <div>
                <strong>{emptyMessage.title}</strong>
                {emptyMessage.text && <span>{emptyMessage.text}</span>}
              </div>
            </div>
          )}

          {!panelOpen && route !== "explorer" && (
            <button className="panel-open-btn" data-testid="control-panel-open" onClick={() => setPanelOpen(true)}>
              <PanelRightOpen size={15} /> Controls
            </button>
          )}

          <ControlPanel
            open={panelOpen && route !== "explorer"}
            highlightLayers={route === "layers"}
            years={years.length ? years : [year]}
            year={year}
            sensor={sensor}
            stats={stats}
            hasData={hasData}
            datasetStatus={datasetStatus}
            periodLabel={periodLabel}
            region={region}
            summary={summary}
            onClose={() => setPanelOpen(false)}
            onYearChange={changeYear}
            onSensorChange={setSensor}
            onRegionChange={flyTo}
          />

          <div className="timeline-dock">
            <Timeline
              date={selectedDate}
              hour={selectedHour}
              years={years}
              playing={playing}
              dateFrom={summary?.date_from}
              dateTo={summary?.date_to}
              onDateChange={setSelectedDate}
              onYearChange={changeYear}
              onHourChange={setSelectedHour}
              onStep={stepTime}
              onPlay={() => setPlaying(true)}
              onPause={() => setPlaying(false)}
            />
          </div>

          {!isMapRoute && (
            <SectionView
              route={route}
              year={year}
              sensor={sensor}
              periodLabel={periodLabel}
              filtered={filtered}
              yearObservations={yearObservations}
              monthCounts={counts}
              summary={summary}
              stats={stats}
              analytics={analyticsState.analytics}
              analyticsStatus={analyticsState.status}
              analyticsError={analyticsState.error}
              hasData={hasData}
              apiStatus={apiStatus}
              settings={settings}
              onSettingsChange={patchSettings}
              onBack={() => handleNavigate("overview")}
            />
          )}
        </main>
      </div>
    </div>
  );
}

export default App;
