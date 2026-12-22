import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Crosshair, MapPin, Search } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "../lib/recharts";
import { formatNumber } from "../lib/fireFilters";
import {
  fetchRegionalAnalytics,
  type HistoricalAnalytics,
} from "../services/analytics";
import {
  loadGeographicSearchPlaces,
  type GeographicPlace,
} from "../services/geography";
import type { GeographicBounds } from "../services/observations";
import type { HistoricalDatasetSummary } from "../types/dataset";
import type { SensorFilter } from "../types/fire";

interface IntelligenceExplorerProps {
  date: string;
  sensor: SensorFilter;
  summary: HistoricalDatasetSummary | null;
  bounds: GeographicBounds | null;
  onSensorChange: (sensor: SensorFilter) => void;
  onLocationSelected: (location: { longitude: number; latitude: number; altitude: number }) => void;
  onClose: () => void;
}

interface SearchResult {
  name: string;
  kind: "country" | "region" | "city" | "coordinates";
  longitude: number;
  latitude: number;
  altitude: number;
  priority: number;
}

const SENSOR_OPTIONS: { value: SensorFilter; label: string }[] = [
  { value: "both", label: "MODIS + VIIRS" },
  { value: "modis", label: "MODIS" },
  { value: "viirs", label: "VIIRS" },
];

function parseCoordinates(text: string): SearchResult | null {
  const parts = text.trim().split(/\s*,\s*/);
  if (parts.length !== 2) return null;
  const latitude = Number(parts[0]);
  const longitude = Number(parts[1]);
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)
    || latitude < -90 || latitude > 90
    || longitude < -180 || longitude > 180) {
    return null;
  }
  return {
    name: `${latitude.toFixed(4)}, ${longitude.toFixed(4)}`,
    kind: "coordinates",
    longitude,
    latitude,
    altitude: 250_000,
    priority: -1,
  };
}

function toSearchResult(place: GeographicPlace): SearchResult {
  const altitude = place.kind === "country"
    ? 3_500_000
    : place.kind === "region"
      ? 1_800_000
      : 180_000;
  return { ...place, altitude };
}

function previousPeriod(from: string, to: string): [string, string] {
  const fromTime = Date.parse(`${from}T00:00:00Z`);
  const toTime = Date.parse(`${to}T00:00:00Z`);
  const dayMs = 86_400_000;
  const duration = Math.round((toTime - fromTime) / dayMs) + 1;
  const previousTo = new Date(fromTime - dayMs).toISOString().slice(0, 10);
  const previousFrom = new Date(fromTime - duration * dayMs).toISOString().slice(0, 10);
  return [previousFrom, previousTo];
}

function boundsKey(bounds: GeographicBounds | null): string {
  if (!bounds) return "no-bounds";
  return [bounds.west, bounds.south, bounds.east, bounds.north].join(",");
}

function sameBounds(a: GeographicBounds | null, b: GeographicBounds | null): boolean {
  return !!a && !!b
    && a.west === b.west
    && a.south === b.south
    && a.east === b.east
    && a.north === b.north;
}

function sensorCounts(analytics: HistoricalAnalytics | undefined, prefix: "MODIS" | "VIIRS"): number {
  return analytics?.platform_counts
    .filter((item) => item.platform.startsWith(prefix))
    .reduce((sum, item) => sum + item.observation_count, 0) ?? 0;
}

function sensorFrpMetrics(analytics: HistoricalAnalytics | undefined, prefix: "MODIS" | "VIIRS") {
  const platforms = analytics?.platform_counts.filter((item) => item.platform.startsWith(prefix)) ?? [];
  const validCount = platforms.reduce((sum, item) => sum + item.frp_valid_observations, 0);
  const frpSum = platforms.reduce(
    (sum, item) => sum + (item.average_frp_mw ?? 0) * item.frp_valid_observations,
    0,
  );
  const maxima = platforms.flatMap((item) => item.maximum_frp_mw === null ? [] : [item.maximum_frp_mw]);
  return {
    average: validCount > 0 ? frpSum / validCount : null,
    maximum: maxima.length > 0 ? Math.max(...maxima) : null,
  };
}

function percentChange(current: number, previous: number): string {
  if (previous === 0) return current === 0 ? "No change" : "New observations";
  const change = ((current - previous) / previous) * 100;
  return `${change > 0 ? "+" : ""}${change.toFixed(1)}%`;
}

export default function IntelligenceExplorer({
  date,
  sensor,
  summary,
  bounds,
  onSensorChange,
  onLocationSelected,
  onClose,
}: IntelligenceExplorerProps) {
  const [searchText, setSearchText] = useState("");
  const [places, setPlaces] = useState<GeographicPlace[]>([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [dateFrom, setDateFrom] = useState(date);
  const [dateTo, setDateTo] = useState(date);
  const [interval, setInterval] = useState<"day" | "week">("day");
  const [analysisBounds, setAnalysisBounds] = useState<GeographicBounds | null>(null);
  const [hasSubmitted, setHasSubmitted] = useState(false);
  const [comparePrevious, setComparePrevious] = useState(false);

  const availableFrom = summary?.date_from ?? "2006-01-01";
  const availableTo = summary?.date_to ?? "2025-12-31";
  useEffect(() => {
    if (dateFrom < availableFrom || dateFrom > availableTo) {
      setDateFrom(date);
      setDateTo(date);
    } else if (dateTo < availableFrom || dateTo > availableTo) {
      setDateTo(date);
    }
  }, [availableFrom, availableTo, date, dateFrom, dateTo]);
  const validDateRange = dateFrom >= availableFrom && dateTo <= availableTo && dateFrom <= dateTo;
  const [comparisonFrom, comparisonTo] = validDateRange ? previousPeriod(dateFrom, dateTo) : ["", ""];
  const comparisonAvailable = !!comparisonFrom && comparisonFrom >= availableFrom;
  const requestEnabled = hasSubmitted && analysisBounds !== null && validDateRange;
  const query = useQuery({
    queryKey: [
      "regional-investigation",
      boundsKey(analysisBounds),
      dateFrom,
      dateTo,
      sensor,
      interval,
    ],
    queryFn: ({ signal }) => fetchRegionalAnalytics(
      dateFrom,
      dateTo,
      analysisBounds!,
      sensor,
      interval,
      signal,
    ),
    enabled: requestEnabled,
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
  const comparisonQuery = useQuery({
    queryKey: [
      "regional-investigation",
      boundsKey(analysisBounds),
      comparisonFrom,
      comparisonTo,
      sensor,
      interval,
    ],
    queryFn: ({ signal }) => fetchRegionalAnalytics(
      comparisonFrom,
      comparisonTo,
      analysisBounds!,
      sensor,
      interval,
      signal,
    ),
    enabled: requestEnabled && comparePrevious && comparisonAvailable,
    staleTime: 5 * 60 * 1000,
    retry: false,
  });

  const coordinateResult = parseCoordinates(searchText);
  const searchResults = useMemo(() => {
    const text = searchText.trim().toLocaleLowerCase();
    if (text.length < 2) return [];
    return places
      .filter((place) => place.name.toLocaleLowerCase().includes(text))
      .sort((a, b) => {
        const aName = a.name.toLocaleLowerCase();
        const bName = b.name.toLocaleLowerCase();
        const aStarts = aName.startsWith(text) ? 0 : 1;
        const bStarts = bName.startsWith(text) ? 0 : 1;
        return aStarts - bStarts || a.priority - b.priority || a.name.localeCompare(b.name);
      })
      .slice(0, 8)
      .map(toSearchResult);
  }, [places, searchText]);
  const suggestions = coordinateResult ? [coordinateResult, ...searchResults].slice(0, 8) : searchResults;
  const currentAnalytics = query.data;
  const comparisonAnalytics = comparisonQuery.data;
  const modisFrp = useMemo(() => sensorFrpMetrics(currentAnalytics, "MODIS"), [currentAnalytics]);
  const viirsFrp = useMemo(() => sensorFrpMetrics(currentAnalytics, "VIIRS"), [currentAnalytics]);
  const peakPeriod = useMemo(() => currentAnalytics?.temporal_counts.reduce<
    HistoricalAnalytics["temporal_counts"][number] | null
  >((peak, item) => !peak || item.observation_count > peak.observation_count ? item : peak, null) ?? null, [currentAnalytics]);
  const temporalData = currentAnalytics?.temporal_counts.map((item, index) => ({
    period: interval === "day"
      ? item.period_start.slice(5)
      : `Week ${index + 1}`,
    MODIS: item.modis_observation_count,
    VIIRS: item.viirs_observation_count,
    previous: comparisonAnalytics?.temporal_counts[index]?.observation_count ?? null,
  })) ?? [];
  const previousTotal = comparisonAnalytics?.total_observations;
  const movedSinceAnalysis = !sameBounds(bounds, analysisBounds);

  const loadPlaces = () => {
    if (places.length > 0 || searchLoading) return;
    setSearchLoading(true);
    setSearchError(null);
    void loadGeographicSearchPlaces()
      .then(setPlaces)
      .catch((error: unknown) => {
        setSearchError(error instanceof Error ? error.message : "Location search could not be loaded.");
      })
      .finally(() => setSearchLoading(false));
  };

  const selectSearchResult = (result: SearchResult) => {
    setSearchText(result.name);
    setSearchOpen(false);
    onLocationSelected({
      longitude: result.longitude,
      latitude: result.latitude,
      altitude: result.altitude,
    });
  };

  const submitAnalysis = () => {
    if (!bounds || !validDateRange) return;
    setAnalysisBounds({ ...bounds });
    setHasSubmitted(true);
  };

  return (
    <aside className="intelligence-explorer-panel" aria-label="Intelligence Explorer" data-testid="intelligence-explorer">
      <header className="explorer-panel-head">
        <div>
          <span className="explorer-eyebrow">Regional investigation</span>
          <h1>Intelligence Explorer</h1>
        </div>
        <button className="icon-btn sm" type="button" aria-label="Return to globe" onClick={onClose}>
          <ArrowLeft size={15} />
        </button>
      </header>

      <section className="explorer-section">
        <label className="section-label" htmlFor="location-search">Location search</label>
        <div className="explorer-search-wrap">
          <Search size={14} aria-hidden />
          <input
            id="location-search"
            type="search"
            role="combobox"
            aria-autocomplete="list"
            aria-expanded={searchOpen && suggestions.length > 0}
            aria-controls="location-search-results"
            aria-label="Search countries, regions, cities, or latitude and longitude"
            placeholder="Country, region, city, or lat, lon"
            value={searchText}
            onFocus={() => {
              setSearchOpen(true);
              loadPlaces();
            }}
            onChange={(event) => {
              setSearchText(event.target.value);
              setSearchOpen(true);
            }}
            onKeyDown={(event) => {
              if (event.key === "Escape") setSearchOpen(false);
              if (event.key === "Enter") {
                event.preventDefault();
                if (coordinateResult) selectSearchResult(coordinateResult);
                else if (suggestions[0]) selectSearchResult(suggestions[0]);
              }
            }}
          />
          <MapPin size={14} aria-hidden />
        </div>
        {searchOpen && suggestions.length > 0 && (
          <ul className="explorer-search-results" id="location-search-results" role="listbox">
            {suggestions.map((result) => (
              <li key={`${result.kind}:${result.name}:${result.longitude}:${result.latitude}`}>
                <button
                  type="button"
                  role="option"
                  aria-selected="false"
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => selectSearchResult(result)}
                >
                  <span>{result.name}</span>
                  <small>{result.kind === "region" ? "State / province" : result.kind}</small>
                </button>
              </li>
            ))}
          </ul>
        )}
        {searchLoading && <p className="explorer-help" role="status">Loading Natural Earth place names…</p>}
        {searchOpen && !searchLoading && !searchError && searchText.trim().length >= 2 && suggestions.length === 0 && (
          <p className="explorer-help" role="status">No matching place. Coordinates must be within −90°–90° latitude and −180°–180° longitude.</p>
        )}
        {searchError && (
          <div className="explorer-inline-error" role="alert">
            <span>{searchError}</span>
            <button type="button" onClick={loadPlaces}>Retry</button>
          </div>
        )}
        <p className="explorer-help">Coordinates use latitude, longitude. Place search uses Natural Earth country, region, and populated-place data.</p>
      </section>

      <section className="explorer-section">
        <span className="section-label">Investigation filters</span>
        <div className="explorer-date-grid">
          <label>
            <span>Start date</span>
            <input
              aria-label="Investigation start date"
              type="date"
              min={availableFrom}
              max={availableTo}
              value={dateFrom}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </label>
          <label>
            <span>End date</span>
            <input
              aria-label="Investigation end date"
              type="date"
              min={availableFrom}
              max={availableTo}
              value={dateTo}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </label>
        </div>
        {!validDateRange && <p className="explorer-inline-error" role="alert">Choose a valid date range within {availableFrom}–{availableTo}.</p>}
        <div className="explorer-filter-row">
          <label>
            <span>Sensor</span>
            <select
              aria-label="Investigation sensor"
              value={sensor}
              onChange={(event) => onSensorChange(event.target.value as SensorFilter)}
            >
              {SENSOR_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </label>
          <label>
            <span>Trend interval</span>
            <select
              aria-label="Trend interval"
              value={interval}
              onChange={(event) => setInterval(event.target.value as "day" | "week")}
            >
              <option value="day">Daily</option>
              <option value="week">Weekly</option>
            </select>
          </label>
        </div>
        <label className="explorer-compare-toggle">
          <input
            type="checkbox"
            checked={comparePrevious}
            disabled={!comparisonAvailable}
            onChange={(event) => setComparePrevious(event.target.checked)}
          />
          <span>Compare with previous equal-length period</span>
        </label>
        {comparePrevious && !comparisonAvailable && (
          <p className="explorer-help">There is not enough archive coverage for a previous-period comparison.</p>
        )}
        <button
          className="explorer-primary-button"
          type="button"
          disabled={!bounds || !validDateRange}
          onClick={submitAnalysis}
        >
          {hasSubmitted ? "Update investigation to visible area" : "Investigate visible area"}
        </button>
        <div className="explorer-bounds">
          <span>Visible map extent · bounding rectangle</span>
          {bounds
            ? <code>{bounds.south.toFixed(2)}° to {bounds.north.toFixed(2)}° lat · {bounds.west.toFixed(2)}° to {bounds.east.toFixed(2)}° lon</code>
            : <small>Waiting for the globe view…</small>}
        </div>
      </section>

      <section className="explorer-section explorer-results" aria-live="polite">
        <div className="explorer-results-head">
          <span className="section-label">Investigation results</span>
          {analysisBounds && <small>{dateFrom} – {dateTo} · {sensor}</small>}
        </div>
        {!hasSubmitted && (
          <div className="explorer-empty">
            <Crosshair size={19} />
            <strong>Choose an area to investigate</strong>
            <span>Search for a place or navigate the globe, then analyze the visible bounding rectangle.</span>
          </div>
        )}
        {hasSubmitted && movedSinceAnalysis && (
          <p className="explorer-help">The globe extent has changed. Update the investigation to query the new area.</p>
        )}
        {query.isPending && requestEnabled && <p className="explorer-loading" role="status">Aggregating observations for this area…</p>}
        {query.isError && <p className="explorer-inline-error" role="alert">{query.error instanceof Error ? query.error.message : "Regional analytics request failed."}</p>}
        {currentAnalytics && (
          <>
            <div className="explorer-metrics">
              <div><span>Satellite observations</span><strong>{formatNumber(currentAnalytics.total_observations)}</strong></div>
              <div><span>Average FRP · valid only</span><strong>{formatNumber(currentAnalytics.average_frp_mw, 1)} <small>MW</small></strong></div>
              <div><span>Maximum FRP · valid only</span><strong>{formatNumber(currentAnalytics.maximum_frp_mw, 1)} <small>MW</small></strong></div>
            </div>
            <div className="explorer-sensor-summary">
              <span><i className="sensor-glyph modis" /> MODIS <b>{formatNumber(sensorCounts(currentAnalytics, "MODIS"))}</b></span>
              <span><i className="sensor-glyph viirs" /> VIIRS <b>{formatNumber(sensorCounts(currentAnalytics, "VIIRS"))}</b></span>
              <small>{formatNumber(currentAnalytics.frp_valid_observations)} FRP values included · {formatNumber(currentAnalytics.frp_invalid_observations)} excluded as invalid or missing</small>
            </div>
            <div className="explorer-platform-comparison">
              <span>Sensor characteristics · FRP from valid records</span>
              <div><b>Sensor</b><b>Observations</b><b>Mean FRP</b><b>Max FRP</b></div>
              <div><span>MODIS</span><strong>{formatNumber(sensorCounts(currentAnalytics, "MODIS"))}</strong><strong>{formatNumber(modisFrp.average, 1)}</strong><strong>{formatNumber(modisFrp.maximum, 1)}</strong></div>
              <div><span>VIIRS</span><strong>{formatNumber(sensorCounts(currentAnalytics, "VIIRS"))}</strong><strong>{formatNumber(viirsFrp.average, 1)}</strong><strong>{formatNumber(viirsFrp.maximum, 1)}</strong></div>
              <small>Counts vary with sensor resolution, overpass time, and coverage; raw totals are not fire-severity measures.</small>
            </div>
            {comparePrevious && (
              <div className="explorer-comparison" data-testid="period-comparison">
                <span>Previous period · {comparisonFrom} – {comparisonTo}</span>
                {comparisonQuery.isPending && <small role="status">Loading comparison…</small>}
                {comparisonQuery.isError && <small role="alert">Previous-period comparison unavailable.</small>}
                {comparisonAnalytics && (
                  <strong>
                    {formatNumber(previousTotal)} observations
                    <em>{percentChange(currentAnalytics.total_observations, previousTotal ?? 0)}</em>
                  </strong>
                )}
              </div>
            )}
            {currentAnalytics.temporal_counts.length > 0 ? (
              <div className="explorer-chart">
                <h2>{interval === "day" ? "Daily" : "Weekly"} observation distribution</h2>
                {peakPeriod && (
                  <p className="explorer-peak">
                    Peak period: {peakPeriod.period_start} · {formatNumber(peakPeriod.observation_count)} observations
                  </p>
                )}
                <ResponsiveContainer width="100%" height={190}>
                  <LineChart data={temporalData} margin={{ top: 4, right: 8, bottom: 0, left: -18 }}>
                    <CartesianGrid stroke="#25352b" vertical={false} />
                    <XAxis dataKey="period" stroke="#90a196" fontSize={9} minTickGap={18} />
                    <YAxis stroke="#90a196" fontSize={9} />
                    <Tooltip contentStyle={{ background: "#111a14", border: "1px solid #29382e", color: "#e7eee9" }} />
                    <Legend wrapperStyle={{ fontSize: 10 }} />
                    <Line type="monotone" dataKey="MODIS" stroke="#ffad4e" strokeWidth={1.7} dot={false} />
                    <Line type="monotone" dataKey="VIIRS" stroke="#56cfe1" strokeWidth={1.7} dot={false} />
                    {comparisonAnalytics && (
                      <Line type="monotone" dataKey="previous" name="Previous period · total" stroke="#aab5ae" strokeDasharray="4 3" strokeWidth={1.4} dot={false} />
                    )}
                  </LineChart>
                </ResponsiveContainer>
                {comparisonAnalytics && interval === "week" && (
                  <p className="explorer-help">Comparison bins are aligned by order; partial first or last weeks can cover different day counts.</p>
                )}
              </div>
            ) : (
              <p className="explorer-help">No satellite observations were returned for this area and period.</p>
            )}
            <div className="explorer-confidence">
              <h2>Confidence distribution</h2>
              {currentAnalytics.confidence_counts.length > 0 ? currentAnalytics.confidence_counts.map((item) => (
                <div key={`${item.scale}:${item.category}`}>
                  <span>{item.category}<small>{item.scale === "numeric_0_100" ? "Numeric 0–100" : "Categorical"}</small></span>
                  <b>{formatNumber(item.observation_count)}</b>
                </div>
              )) : <p className="explorer-help">No confidence values were reported.</p>}
            </div>
            <div className="explorer-science-note">
              Observation counts are satellite detections, not confirmed individual fires. Aggregated grid cells count their underlying observations. No episode or ground-truth confirmation data is available here. {summary?.coverage_note}
            </div>
          </>
        )}
      </section>
    </aside>
  );
}
