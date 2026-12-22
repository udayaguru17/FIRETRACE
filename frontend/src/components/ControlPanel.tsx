import { ChevronLeft, ChevronRight, PanelRightClose } from "lucide-react";
import { REGION_ORDER, REGION_VIEWS, SENSOR_LABELS } from "../config/study";
import { formatNumber } from "../lib/fireFilters";
import type { DatasetStatus, FireStats, RegionKey, SensorFilter } from "../types/fire";
import type { HistoricalDatasetSummary } from "../types/dataset";

interface ControlPanelProps {
  open: boolean;
  highlightLayers: boolean;
  years: number[];
  year: number;
  sensor: SensorFilter;
  stats: FireStats;
  hasData: boolean;
  datasetStatus: DatasetStatus;
  periodLabel: string;
  region: RegionKey;
  summary: HistoricalDatasetSummary | null;
  onClose: () => void;
  onYearChange: (y: number) => void;
  onSensorChange: (s: SensorFilter) => void;
  onRegionChange: (r: RegionKey) => void;
}

const SENSOR_OPTIONS: { id: SensorFilter; label: string }[] = [
  { id: "modis", label: "MODIS" },
  { id: "viirs", label: "VIIRS" },
  { id: "both", label: "Both" },
  { id: "MODIS_TERRA", label: "Terra" },
  { id: "MODIS_AQUA", label: "Aqua" },
  { id: "VIIRS_SUOMI_NPP", label: "Suomi-NPP" },
  { id: "VIIRS_NOAA_20", label: "NOAA-20" },
];

const DATASET_LABEL: Record<DatasetStatus, string> = {
  loading: "Loading…",
  ready: "Loaded",
  unavailable: "Unavailable",
  error: "Unavailable",
};

export default function ControlPanel(p: ControlPanelProps) {
  const idx = p.years.indexOf(p.year);
  const regionView = REGION_VIEWS[p.region];
  const lon = regionView.center[0];
  const lat = regionView.center[1];

  return (
    <aside className={`control-panel ${p.open ? "open" : ""}`} data-testid="control-panel" aria-hidden={!p.open}>
      <div className="panel-head">
        <span className="panel-title">Data controls</span>
        <button className="icon-btn sm" aria-label="Hide controls" data-testid="control-panel-close" onClick={p.onClose}>
          <PanelRightClose size={15} />
        </button>
      </div>

      <section className="panel-section">
        <label className="section-label" htmlFor="year-select">Year</label>
        <div className="year-row">
          <button className="step-btn" aria-label="Previous year" data-testid="year-prev" disabled={idx <= 0} onClick={() => p.onYearChange(p.years[idx - 1])}>
            <ChevronLeft size={15} />
          </button>
          <select id="year-select" className="select mono" value={p.year} data-testid="year-select" onChange={(e) => p.onYearChange(Number(e.target.value))}>
            {p.years.map((y) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
          <button className="step-btn" aria-label="Next year" data-testid="year-next" disabled={idx >= p.years.length - 1} onClick={() => p.onYearChange(p.years[idx + 1])}>
            <ChevronRight size={15} />
          </button>
        </div>
      </section>

      <section className="panel-section">
        <span className="section-label">Satellite data source</span>
        <div className="segmented" role="radiogroup" aria-label="Satellite data source">
          {SENSOR_OPTIONS.map((o) => (
            <button
              key={o.id}
              role="radio"
              aria-checked={p.sensor === o.id}
              className={`segment ${p.sensor === o.id ? "selected" : ""}`}
              data-testid={`sensor-select-${o.id}`}
              onClick={() => p.onSensorChange(o.id)}
            >
              <span className={`sensor-glyph ${o.id}`} aria-hidden />
              {o.label}
            </button>
          ))}
        </div>
        <div className="sensor-legend">
          <span><i className="sensor-glyph modis" /> MODIS · Terra / Aqua · ~1 km</span>
          <span><i className="sensor-glyph viirs" /> VIIRS · Suomi-NPP · 375 m</span>
        </div>
      </section>

      <section className="panel-section">
        <span className="section-label">Fire statistics</span>
        <div className="stat-main">
          <span className="stat-value mono" data-testid="stat-total-hotspots">{p.hasData ? formatNumber(p.stats.total) : "—"}</span>
          <span className="stat-caption">Total fire hotspots</span>
        </div>
        <div className="stat-grid">
          <div>
            <span className="stat-small mono" data-testid="stat-modis-count">{p.hasData && ["both", "modis", "MODIS_TERRA", "MODIS_AQUA"].includes(p.sensor) ? formatNumber(p.stats.modis) : "—"}</span>
            <span className="stat-caption"><i className="sensor-glyph modis" /> MODIS</span>
          </div>
          <div>
            <span className="stat-small mono" data-testid="stat-viirs-count">{p.hasData && ["both", "viirs", "VIIRS_SUOMI_NPP", "VIIRS_NOAA_20"].includes(p.sensor) ? formatNumber(p.stats.viirs) : "—"}</span>
            <span className="stat-caption"><i className="sensor-glyph viirs" /> VIIRS</span>
          </div>
          <div>
            <span className="stat-small mono" data-testid="stat-peak-frp">{formatNumber(p.stats.peakFrp, 1)}</span>
            <span className="stat-caption">Peak FRP (MW)</span>
          </div>
          <div>
            <span className="stat-small mono" data-testid="stat-burned-area">—</span>
            <span className="stat-caption">Burned area</span>
          </div>
        </div>
        <p className="panel-note" data-testid="stats-note">
          {p.hasData
            ? `${p.periodLabel} · ${SENSOR_LABELS[p.sensor]}. Burned area is reported separately from hotspot counts.`
            : `No satellite observations loaded (dataset: ${DATASET_LABEL[p.datasetStatus].toLowerCase()}). Values appear once MODIS / VIIRS data is available.`}
        </p>
      </section>

      <section className="panel-section">
        <span className="section-label">Verified archive totals</span>
        {p.summary ? (
          <>
            <div className="stat-main">
              <span className="stat-value mono">{formatNumber(p.summary.total_observations)}</span>
              <span className="stat-caption">Original observations · full archive</span>
            </div>
            <dl className="region-info">
              <div><dt>Coverage</dt><dd className="mono">{p.summary.date_from} – {p.summary.date_to}</dd></div>
              <div><dt>MODIS</dt><dd className="mono">{formatNumber(p.summary.sensor_counts.MODIS)}</dd></div>
              <div><dt>VIIRS</dt><dd className="mono">{formatNumber(p.summary.sensor_counts.VIIRS)}</dd></div>
            </dl>
            <p className="panel-note" data-testid="archive-coverage-note">
              {p.summary.coverage_note} {p.summary.provenance_note}
            </p>
          </>
        ) : (
          <p className="panel-note">The validated archive summary is unavailable from the backend.</p>
        )}
      </section>

      <section className="panel-section">
        <label className="section-label" htmlFor="region-select">Region</label>
        <select id="region-select" className="select" value={p.region} data-testid="region-select" onChange={(e) => p.onRegionChange(e.target.value as RegionKey)}>
          {REGION_ORDER.map((k) => (
            <option key={k} value={k}>{REGION_VIEWS[k].label}</option>
          ))}
        </select>
        <dl className="region-info" data-testid="region-info">
          <div><dt>View</dt><dd>{regionView.label}</dd></div>
          <div><dt>Centre</dt><dd className="mono">{lon.toFixed(2)}°, {lat.toFixed(2)}°</dd></div>
          <div><dt>Use</dt><dd>Globe navigation only</dd></div>
        </dl>
      </section>

      <section className={`panel-section ${p.highlightLayers ? "highlight" : ""}`} id="layers-section" data-testid="layers-section">
        <span className="section-label">Basemap</span>
        <p className="panel-note">NASA GIBS Blue Marble with date-matched MODIS Terra true-color imagery. Public imagery tiles require no commercial API key.</p>
      </section>
    </aside>
  );
}
