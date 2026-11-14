
import { useEffect, useRef, useState } from "react";
import { Map as MapLibreMap, NavigationControl } from "maplibre-gl";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  CalendarDays,
  ChevronDown,
  Cloud,
  Flame,
  Layers3,
  Map as MapIcon,
  Radio,
  Satellite,
  ShieldCheck,
  SlidersHorizontal,
  Wind,
} from "lucide-react";
import "maplibre-gl/dist/maplibre-gl.css";
import "./App.css";

const API_URL = "http://127.0.0.1:8000";

function FireMap() {
  const mapContainer = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!mapContainer.current) return;

    const map = new MapLibreMap({
      container: mapContainer.current,
      center: [104.7, -3.0],
      zoom: 7,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "© OpenStreetMap contributors",
          },
        },
        layers: [
          {
            id: "osm",
            type: "raster",
            source: "osm",
          },
        ],
      },
    });

    map.addControl(new NavigationControl(), "top-right");

    return () => map.remove();
  }, []);

  return <div ref={mapContainer} className="map-canvas" />;
}

function App() {
  const [sensor, setSensor] = useState("Both sensors");
  const [apiStatus, setApiStatus] = useState("Checking");

  useEffect(() => {
    fetch(`${API_URL}/api/health`)
      .then((response) => {
        if (!response.ok) throw new Error("API unavailable");
        return response.json();
      })
      .then(() => setApiStatus("Connected"))
      .catch(() => setApiStatus("Offline"));
  }, []);

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-symbol"><Flame size={22} /></div>
          <div>
            <h1>FIRETRACE</h1>
            <span>Satellite fire intelligence</span>
          </div>
        </div>

        <div className="workspace-label">WORKSPACE</div>
        <nav className="navigation">
          <a className="nav-item active" href="#overview">
            <Activity size={18} /> Overview
          </a>
          <a className="nav-item" href="#map">
            <MapIcon size={18} /> Fire explorer
          </a>
          <a className="nav-item" href="#history">
            <CalendarDays size={18} /> Historical analysis
          </a>
          <a className="nav-item" href="#sensors">
            <Satellite size={18} /> Sensor comparison
          </a>
        </nav>

        <div className="sidebar-bottom">
          <div className="api-card">
            <div className="api-card-heading">
              <span className={`status-dot ${apiStatus === "Connected" ? "online" : ""}`} />
              Backend API
            </div>
            <strong>{apiStatus}</strong>
            <span>localhost:8000</span>
          </div>
          <div className="sidebar-footer">FIRETRACE · DEVELOPMENT BUILD</div>
        </div>
      </aside>

      <section className="main-content" id="overview">
        <header className="topbar">
          <div>
            <div className="eyebrow">SATELLITE MONITORING / WORKSPACE 01</div>
            <h2>Fire intelligence overview</h2>
          </div>
          <div className="topbar-right">
            <span className="environment-tag">PILOT STUDY</span>
            <div className="user-avatar">FT</div>
          </div>
        </header>

        <section className="study-banner">
          <div>
            <span className="eyebrow light">CURRENT STUDY REGION</span>
            <h3>South Sumatra, Indonesia</h3>
            <p>Historical satellite fire observation analysis · 2012–2020</p>
          </div>
          <div className="study-coordinates">
            <span>REGION</span>
            <strong>ASIA PACIFIC</strong>
            <span>ANALYSIS GRID</span>
            <strong>1 KM</strong>
          </div>
        </section>

        <section className="metrics-grid">
          <article className="metric-card">
            <div className="metric-top"><span>MODIS OBSERVATIONS</span><Satellite size={18} /></div>
            <strong>—</strong>
            <p>Awaiting dataset import</p>
          </article>
          <article className="metric-card">
            <div className="metric-top"><span>VIIRS OBSERVATIONS</span><Radio size={18} /></div>
            <strong>—</strong>
            <p>Awaiting dataset import</p>
          </article>
          <article className="metric-card">
            <div className="metric-top"><span>PROBABLE FIRE EPISODES</span><Flame size={18} /></div>
            <strong>—</strong>
            <p>DBSCAN not yet processed</p>
          </article>
          <article className="metric-card">
            <div className="metric-top"><span>DATA RELIABILITY</span><ShieldCheck size={18} /></div>
            <strong>—</strong>
            <p>Requires quality assessment</p>
          </article>
        </section>

        <section className="section-heading" id="map">
          <div>
            <span className="eyebrow">GEOSPATIAL INTELLIGENCE</span>
            <h3>Regional fire explorer</h3>
          </div>
          <button className="filter-button"><SlidersHorizontal size={16} /> Filters <ChevronDown size={15} /></button>
        </section>

        <section className="explorer-layout">
          <div className="map-panel">
            <div className="map-toolbar">
              <div className="map-title"><MapIcon size={17} /> South Sumatra</div>
              <div className="map-label">BASE MAP</div>
            </div>
            <FireMap />
            <div className="map-empty-state">
              <div className="empty-icon"><Satellite size={20} /></div>
              <strong>Satellite observations not loaded</strong>
              <span>Import MODIS and VIIRS CSV files to display fire detections.</span>
            </div>
            <div className="map-legend">
              <span><i className="legend-dot modis-dot" /> MODIS</span>
              <span><i className="legend-dot viirs-dot" /> VIIRS</span>
              <span className="legend-note">Layers appear after data import</span>
            </div>
          </div>

          <aside className="control-panel" id="sensors">
            <div className="panel-heading"><Layers3 size={17} /> Data layers</div>
            <label className="field-label" htmlFor="sensor">SATELLITE SENSOR</label>
            <select id="sensor" value={sensor} onChange={(event) => setSensor(event.target.value)}>
              <option>Both sensors</option>
              <option>MODIS only</option>
              <option>VIIRS only</option>
            </select>
            <div className="sensor-list">
              <div className="sensor-row">
                <span className="sensor-mark modis-mark" />
                <div><strong>MODIS</strong><small>Terra / Aqua · ~1 km</small></div>
                <span className="layer-state">READY</span>
              </div>
              <div className="sensor-row">
                <span className="sensor-mark viirs-mark" />
                <div><strong>VIIRS</strong><small>Suomi-NPP · 375 m</small></div>
                <span className="layer-state">READY</span>
              </div>
            </div>
            <div className="panel-divider" />
            <div className="panel-heading"><CalendarDays size={17} /> Analysis period</div>
            <div className="date-range">
              <div><small>START</small><strong>01 Jan 2012</strong></div>
              <div><small>END</small><strong>31 Dec 2020</strong></div>
            </div>
            <p className="control-note">The selected sensor filter is a dashboard control. Satellite data will be connected in the next milestone.</p>
          </aside>
        </section>

        <section className="analysis-grid" id="history">
          <article className="analysis-card">
            <div className="analysis-card-heading">
              <div><span className="eyebrow">HISTORICAL PATTERNS</span><h3>Fire activity timeline</h3></div>
              <BarChart3 size={19} />
            </div>
            <div className="chart-empty">
              <CalendarDays size={25} />
              <strong>No historical series yet</strong>
              <span>Monthly activity will appear after satellite data processing.</span>
            </div>
          </article>
          <article className="analysis-card">
            <div className="analysis-card-heading">
              <div><span className="eyebrow">FIRE INTENSITY</span><h3>Radiative power</h3></div>
              <Wind size={19} />
            </div>
            <div className="chart-empty">
              <Activity size={25} />
              <strong>No FRP measurements yet</strong>
              <span>FRP will be analysed separately from hotspot counts.</span>
            </div>
          </article>
        </section>

        <section className="notice-strip">
          <AlertTriangle size={18} />
          <p><strong>Data integrity:</strong> No satellite observations have been imported. An empty map does not mean there is no fire activity.</p>
          <Cloud size={19} />
        </section>

        <footer className="page-footer">
          <span>FIRETRACE · Sensor-aware satellite fire intelligence</span>
          <span>Prototype v0.1.0</span>
        </footer>
      </section>
    </main>
  );
}

export default App;
