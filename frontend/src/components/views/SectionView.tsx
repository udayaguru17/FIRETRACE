import type { ReactNode } from "react";
import { AlertTriangle, ArrowLeft, BarChart3, BellRing, Download, FileJson, FileSpreadsheet, ShieldAlert, Wind } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { MONTHS, PLAYBACK_SPEEDS, SENSOR_LABELS, SENSOR_META } from "../../config/study";
import type { RouteId } from "../../hooks/useHashRoute";
import { formatNumber, toCSV, toFeatureCollection } from "../../lib/fireFilters";
import { API_HOST_LABEL } from "../../services/api";
import type { ApiStatus, FireObservation, FireStats, MapSettings, SensorFilter } from "../../types/fire";
import type { HistoricalDatasetSummary } from "../../types/dataset";
import type { HistoricalAnalytics } from "../../services/analytics";
import { cancelBackgroundJob, fetchRecentMatchingJobs, submitTerraAquaJob, type BackgroundJob } from "../../services/jobs";
import { useEffect, useState } from "react";

interface SectionViewProps {
  route: RouteId;
  year: number;
  sensor: SensorFilter;
  periodLabel: string;
  filtered: FireObservation[];
  yearObservations: FireObservation[];
  monthCounts: number[];
  summary: HistoricalDatasetSummary | null;
  analytics: HistoricalAnalytics | null;
  analyticsStatus: "idle" | "loading" | "ready" | "error";
  analyticsError: string | null;
  stats: FireStats;
  hasData: boolean;
  apiStatus: ApiStatus;
  settings: MapSettings;
  onSettingsChange: (patch: Partial<MapSettings>) => void;
  onBack: () => void;
}

const TITLES: Partial<Record<RouteId, { eyebrow: string; title: string; text: string }>> = {
  calendar: { eyebrow: "Daily observations", title: "Fire calendar", text: "Daily and hourly availability requires date-filtered observation records from the backend." },
  historical: { eyebrow: "Historical patterns", title: "Historical analysis", text: "Verified annual counts and radiative-power analysis from the connected archive." },
  sensors: { eyebrow: "Sensor harmonisation", title: "Sensor comparison", text: "MODIS and VIIRS observations are kept separate and compared side by side." },
  regional: { eyebrow: "Spatial analysis", title: "Regional analysis", text: "Regional fire summaries based on available satellite observations." },
  clusters: { eyebrow: "Spatial patterns", title: "Fire clusters", text: "Clusters require a server-side spatial aggregation endpoint." },
  quality: { eyebrow: "Dataset validation", title: "Data quality", text: "Integrity indicators from the validated historical dataset summary." },
  matching: { eyebrow: "Candidate screening", title: "Terra–Aqua matching", text: "Exploratory spatial-temporal candidate pairs are not confirmed fire matches." },
  risk: { eyebrow: "Anomaly analysis", title: "Risk assessment", text: "Risk indicators derived from fire episodes and historical anomalies." },
  alerts: { eyebrow: "Monitoring", title: "Alerts", text: "Notifications generated from processed satellite observations." },
  export: { eyebrow: "Data access", title: "Export data", text: "Download the observations currently selected on the globe." },
  settings: { eyebrow: "Workspace", title: "Settings", text: "Map display and playback preferences for this session." },
};

function Empty({ icon, title, text, testId }: { icon: ReactNode; title: string; text: string; testId: string }) {
  return (
    <div className="empty-block" data-testid={testId}>
      {icon}
      <strong>{title}</strong>
      <span>{text}</span>
    </div>
  );
}

function download(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export default function SectionView(p: SectionViewProps) {
  const [jobs, setJobs] = useState<BackgroundJob[]>([]);
  const [jobError, setJobError] = useState<string | null>(null);
  const [jobBusy, setJobBusy] = useState(false);

  useEffect(() => {
    if (p.route !== "matching") return;
    const controller = new AbortController();
    fetchRecentMatchingJobs(controller.signal)
      .then(setJobs)
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setJobError(error instanceof Error ? error.message : "Job query failed");
      });
    return () => controller.abort();
  }, [p.route]);
  const meta = TITLES[p.route];
  if (!meta) return null;

  const refreshJobs = async () => {
    const controller = new AbortController();
    try {
      setJobs(await fetchRecentMatchingJobs(controller.signal));
      setJobError(null);
    } catch (error) {
      setJobError(error instanceof Error ? error.message : "Job query failed");
    }
  };

  const submitSmallJob = async () => {
    setJobBusy(true);
    setJobError(null);
    try {
      await submitTerraAquaJob("2019-01-01", "2019-01-01");
      await refreshJobs();
    } catch (error) {
      setJobError(error instanceof Error ? error.message : "Job submission failed");
    } finally {
      setJobBusy(false);
    }
  };

  const yearlyData = p.summary?.yearly_counts.map((item) => ({
    year: String(item.year),
    detections: item.observation_count,
  })) ?? [];
  const frpData = MONTHS.map((m, i) => {
    const values = p.yearObservations.filter((o) => Number(o.acq_date.slice(5, 7)) - 1 === i && typeof o.frp === "number").map((o) => o.frp as number);
    return { month: m, frp: values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0 };
  });
  const hasFrp = frpData.some((d) => d.frp > 0);
  return (
    <section className="section-view" data-testid={`section-view-${p.route}`}>
      <div className="section-inner">
        <button className="back-link" data-testid="section-back-to-globe" onClick={p.onBack}>
          <ArrowLeft size={14} /> Back to globe
        </button>
        <span className="eyebrow">{meta.eyebrow}</span>
        <h1 className="section-title">{meta.title}</h1>
        <p className="section-text">{meta.text}</p>

        {p.route === "historical" && (
          <>
            <div className="metric-strip" data-testid="historical-metrics">
              <div><span>MODIS archive observations</span><strong className="mono">{p.summary ? formatNumber(p.summary.sensor_counts.MODIS) : "—"}</strong><small>Full archive total</small></div>
              <div><span>VIIRS archive observations</span><strong className="mono">{p.summary ? formatNumber(p.summary.sensor_counts.VIIRS) : "—"}</strong><small>Full archive total</small></div>
              <div><span>Probable fire episodes</span><strong className="mono">—</strong><small>DBSCAN not yet processed</small></div>
              <div><span>Data reliability</span><strong className="mono">—</strong><small>Requires quality assessment</small></div>
            </div>
            <div className="chart-row">
              <div className="chart-block">
                <div className="block-head"><span>Verified annual observation totals</span><BarChart3 size={16} /></div>
                {yearlyData.length > 0 ? (
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart data={yearlyData}>
                      <CartesianGrid stroke="#1A3826" vertical={false} />
                      <XAxis dataKey="year" stroke="#809A89" fontSize={11} />
                      <YAxis stroke="#809A89" fontSize={11} />
                      <Tooltip contentStyle={{ background: "#0E1C14", border: "1px solid #1A3826", color: "#ECF2ED" }} />
                      <Bar dataKey="detections" name="Observations" fill="#F07A2A" radius={[2, 2, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <Empty icon={<BarChart3 size={22} />} title="Annual summary unavailable" text="No validated yearly dataset summary is available from the backend." testId="historical-timeline-empty" />
                )}
              </div>
              <div className="chart-block">
                <div className="block-head"><span>Radiative power · mean FRP (MW)</span><Wind size={16} /></div>
                {hasFrp ? (
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart data={frpData}>
                      <CartesianGrid stroke="#1A3826" vertical={false} />
                      <XAxis dataKey="month" stroke="#809A89" fontSize={11} />
                      <YAxis stroke="#809A89" fontSize={11} />
                      <Tooltip contentStyle={{ background: "#0E1C14", border: "1px solid #1A3826", color: "#ECF2ED" }} />
                      <Bar dataKey="frp" fill="#5BD48A" radius={[2, 2, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <Empty icon={<Wind size={22} />} title="No FRP measurements yet" text="FRP will be analysed separately from hotspot counts." testId="historical-frp-empty" />
                )}
              </div>
            </div>
            <div className="notice" data-testid="data-integrity-notice">
              <AlertTriangle size={16} />
              <p><strong>Data integrity:</strong> {p.hasData ? "Missing detections are not proof of no fire activity." : "No satellite observations have been imported. An empty map does not mean there is no fire activity."}</p>
            </div>
          </>
        )}

        {p.route === "sensors" && (
          <table className="data-table" data-testid="sensor-comparison-table">
            <thead>
              <tr><th>Sensor</th><th>Platform</th><th>Resolution</th><th>Archive observations</th><th>Status</th></tr>
            </thead>
            <tbody>
              {[
                ["MODIS_TERRA", "MODIS", "MODIS Terra", "~1 km"],
                ["MODIS_AQUA", "MODIS", "MODIS Aqua", "~1 km"],
                ["VIIRS_SUOMI_NPP", "VIIRS", "VIIRS Suomi-NPP", "375 m"],
                ["VIIRS_NOAA_20", "VIIRS", "VIIRS NOAA-20", "375 m"],
              ].map(([platform, sensor, label, resolution]) => (
                <tr key={platform}>
                  <td><i className={`sensor-glyph ${sensor.toLowerCase()}`} /> {sensor}</td>
                  <td>{label}</td>
                  <td className="mono">{resolution}</td>
                  <td className="mono">{p.analytics
                    ? formatNumber(p.analytics.platform_counts.find((item) => item.platform === platform)?.observation_count)
                    : p.summary?.platforms.find((item) => item.platform === platform)
                      ? formatNumber(p.summary.platforms.find((item) => item.platform === platform)?.observation_count)
                      : "—"}</td>
                  <td>{p.analyticsStatus === "ready" ? "Selected date" : p.summary ? "Archive total" : "Unavailable"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {p.route === "matching" && (
          <div className="matching-panel" data-testid="matching-panel">
            <div className="notice">
              <AlertTriangle size={16} />
              <p><strong>Scientific status:</strong> Results are exploratory Terra–Aqua candidate observation pairs, not confirmed fire matches. Large runs require bounded dates and remain limited to 31 days and 500,000 input rows.</p>
            </div>
            <div className="export-actions" style={{ marginTop: 16 }}>
              <button className="btn" disabled={jobBusy} onClick={submitSmallJob}>
                {jobBusy ? "Submitting…" : "Run one-day 2019-01-01 job"}
              </button>
              <button className="btn" disabled={jobBusy} onClick={() => void refreshJobs()}>
                Refresh job list
              </button>
            </div>
            {jobError && <p className="panel-note" role="alert">{jobError}</p>}
            <div className="metric-strip" style={{ marginTop: 20 }}>
              {jobs.slice(0, 4).map((job) => (
                <div key={job.job_id}>
                  <span>{job.status}</span>
                  <strong className="mono">{typeof job.result?.candidate_pair_count === "number" ? formatNumber(job.result.candidate_pair_count) : "—"}</strong>
                  <small>{String(job.parameters.date_from ?? "—")}–{String(job.parameters.date_to ?? "—")} · candidate pairs</small>
                  {job.status === "running" || job.status === "queued" ? (
                    <button
                      className="btn"
                      style={{ marginTop: 8 }}
                      onClick={async () => {
                        try {
                          await cancelBackgroundJob(job.job_id);
                          await refreshJobs();
                        } catch (error) {
                          setJobError(error instanceof Error ? error.message : "Cancellation failed");
                        }
                      }}
                    >
                      Cancel
                    </button>
                  ) : null}
                </div>
              ))}
            </div>
            {jobs.length === 0 && <Empty icon={<Wind size={22} />} title="No matching jobs" text="No Terra–Aqua matching jobs have been recorded." testId="matching-empty" />}
          </div>
        )}

        {p.route === "risk" && (
          <Empty icon={<ShieldAlert size={22} />} title="Risk assessment not yet processed" text="Requires fire episode clustering and historical anomaly analysis of imported observations." testId="risk-empty" />
        )}

        {p.route === "calendar" && (
          <Empty icon={<BarChart3 size={22} />} title="Daily availability is not exposed" text="The current backend provides a historical aggregate summary only; it does not expose daily or hourly observation records." testId="calendar-empty" />
        )}

        {p.route === "regional" && (
          <Empty icon={<Wind size={22} />} title="Regional statistics are unavailable" text="No region-filtered observation or aggregation endpoint is currently available." testId="regional-empty" />
        )}

        {p.route === "clusters" && (
          <Empty icon={<Wind size={22} />} title="Fire clusters are not processed" text="No server-side clustering results are exposed. FIRETRACE does not derive clusters from a browser-side sample." testId="clusters-empty" />
        )}

        {p.route === "quality" && (
          p.summary ? (
            <>
              <div className="metric-strip">
                <div><span>Invalid coordinates</span><strong className="mono">{formatNumber(p.summary.integrity.invalid_coordinates)}</strong></div>
                <div><span>Invalid dates</span><strong className="mono">{formatNumber(p.summary.integrity.invalid_dates)}</strong></div>
                <div><span>Timestamp mismatches</span><strong className="mono">{formatNumber(p.summary.integrity.timestamp_mismatches)}</strong></div>
                <div><span>Negative FRP</span><strong className="mono">{formatNumber(p.summary.integrity.negative_frp)}</strong></div>
              </div>
              <div className="notice"><AlertTriangle size={16} /><p>{p.summary.coverage_note} {p.summary.provenance_note}</p></div>
            </>
          ) : (
            <Empty icon={<AlertTriangle size={22} />} title="Dataset quality summary unavailable" text="The backend's validated historical dataset report is unavailable in this environment." testId="quality-empty" />
          )
        )}

        {p.route === "alerts" && (
          <Empty icon={<BellRing size={22} />} title="No alerts" text="Alerts will appear here once satellite observations are processed for the study region." testId="alerts-empty" />
        )}

        {p.route === "export" && (
          <div className="export-block" data-testid="export-panel">
            <dl className="region-info wide">
              <div><dt>Selection</dt><dd>{p.periodLabel}</dd></div>
              <div><dt>Sensor</dt><dd>{SENSOR_LABELS[p.sensor]}</dd></div>
              <div><dt>Observations</dt><dd className="mono" data-testid="export-count">{formatNumber(p.stats.total)}</dd></div>
            </dl>
            <div className="export-actions">
              <button className="btn" disabled={p.filtered.length === 0} data-testid="export-csv-button" onClick={() => download(`firetrace_${p.year}.csv`, toCSV(p.filtered), "text/csv")}>
                <FileSpreadsheet size={15} /> Export CSV
              </button>
              <button className="btn" disabled={p.filtered.length === 0} data-testid="export-geojson-button" onClick={() => download(`firetrace_${p.year}.geojson`, JSON.stringify(toFeatureCollection(p.filtered)), "application/geo+json")}>
                <FileJson size={15} /> Export GeoJSON
              </button>
            </div>
            {p.filtered.length === 0 && <p className="panel-note" data-testid="export-empty-note"><Download size={13} /> Nothing to export — no observations in the current selection.</p>}
          </div>
        )}

        {p.route === "settings" && (
          <div className="settings-list" data-testid="settings-panel">
            <div className="setting">
              <div><strong>Map projection</strong><span>3D globe or flat 2D map</span></div>
              <div className="segmented two">
                <button className={`segment ${p.settings.projection === "globe" ? "selected" : ""}`} data-testid="settings-projection-globe" onClick={() => p.onSettingsChange({ projection: "globe" })}>3D globe</button>
                <button className={`segment ${p.settings.projection === "mercator" ? "selected" : ""}`} data-testid="settings-projection-mercator" onClick={() => p.onSettingsChange({ projection: "mercator" })}>2D map</button>
              </div>
            </div>
            <div className="setting">
              <div><strong>Timeline playback speed</strong><span>Time per hour step</span></div>
              <div className="segmented three">
                {PLAYBACK_SPEEDS.map((s) => (
                  <button key={s.ms} className={`segment ${p.settings.playbackMs === s.ms ? "selected" : ""}`} data-testid={`settings-speed-${s.label.toLowerCase()}`} onClick={() => p.onSettingsChange({ playbackMs: s.ms })}>{s.label}</button>
                ))}
              </div>
            </div>
            <div className="setting">
              <div><strong>Backend API</strong><span className="mono">{API_HOST_LABEL}</span></div>
              <span className={`status-chip ${p.apiStatus === "Connected" ? "online" : ""}`} data-testid="settings-api-status">{p.apiStatus}</span>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
