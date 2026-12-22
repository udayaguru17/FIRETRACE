import { MONTHS } from "../config/study";
import type {
  FireFeatureCollection,
  FireFilter,
  FireObservation,
  FireStats,
  SensorFilter,
  TimeInterval,
} from "../types/fire";

function parseDate(o: FireObservation): { year: number; month: number } | null {
  const year = Number(o.acq_date.slice(0, 4));
  const month = Number(o.acq_date.slice(5, 7)) - 1;
  if (!Number.isFinite(year) || month < 0 || month > 11) return null;
  return { year, month };
}

export function matchesSensor(o: FireObservation, sensor: SensorFilter): boolean {
  if (sensor === "both") return true;
  if (sensor === "modis") return o.source === "MODIS";
  if (sensor === "viirs") return o.source === "VIIRS";
  return o.platform === sensor;
}

export function monthsInWindow(month: number, interval: TimeInterval): number[] {
  if (interval === "year") return MONTHS.map((_, i) => i);
  if (interval === "quarter") {
    const start = Math.floor(month / 3) * 3;
    return [start, start + 1, start + 2];
  }
  return [month];
}

export function filterObservations(obs: FireObservation[], f: FireFilter): FireObservation[] {
  const months = monthsInWindow(f.month, f.interval);
  return obs.filter((o) => {
    const d = parseDate(o);
    return d !== null && d.year === f.year && months.includes(d.month) && matchesSensor(o, f.sensor);
  });
}

/** Detection count per month (0-11) for the selected year and sensor. */
export function monthlyCounts(obs: FireObservation[], year: number, sensor: SensorFilter): number[] {
  const counts = new Array<number>(12).fill(0);
  for (const o of obs) {
    const d = parseDate(o);
    if (d && d.year === year && matchesSensor(o, sensor)) counts[d.month] += o.observation_count ?? 1;
  }
  return counts;
}

/** Years present in loaded observations; never invents years when the dataset is empty. */
export function availableYears(obs: FireObservation[]): number[] {
  const set = new Set<number>();
  for (const o of obs) {
    const d = parseDate(o);
    if (d) set.add(d.year);
  }
  return [...set].sort((a, b) => a - b);
}

export function computeStats(obs: FireObservation[]): FireStats {
  let modis = 0;
  let viirs = 0;
  let total = 0;
  let peak: number | null = null;
  for (const o of obs) {
    total += o.observation_count ?? 1;
    if (o.is_aggregate) {
      modis += o.modis_count ?? 0;
      viirs += o.viirs_count ?? 0;
    } else if (o.source === "MODIS") {
      modis += 1;
    } else {
      viirs += 1;
    }
    if (typeof o.frp === "number") peak = peak === null ? o.frp : Math.max(peak, o.frp);
  }
  return { total, modis, viirs, peakFrp: peak };
}

/** Next month for playback: the next month with data, or simply the next step when none exist. */
export function nextMonth(current: number, counts: number[], interval: TimeInterval): number {
  const step = interval === "quarter" ? 3 : 1;
  const hasData = counts.some((c) => c > 0);
  for (let i = 1; i <= 12; i++) {
    const candidate = (current + i * step) % 12;
    if (!hasData) return candidate;
    if (monthsInWindow(candidate, interval).some((m) => counts[m] > 0)) return candidate;
  }
  return current;
}

export function windowLabel(year: number, month: number, interval: TimeInterval): string {
  if (interval === "year") return `${year}`;
  if (interval === "quarter") {
    const q = Math.floor(month / 3);
    return `Q${q + 1} ${year} (${MONTHS[q * 3]}–${MONTHS[q * 3 + 2]})`;
  }
  return `${MONTHS[month]} ${year}`;
}

export function toFeatureCollection(obs: FireObservation[]): FireFeatureCollection {
  return {
    type: "FeatureCollection",
    features: obs.map((o) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [o.longitude, o.latitude] },
      properties: {
        source: o.source,
        satellite: o.satellite,
        acq_date: o.acq_date,
        acq_time: o.acq_time,
        confidence: o.confidence,
        frp: o.frp,
        brightness: o.brightness,
        grid_id: o.grid_id ?? null,
        observation_count: o.observation_count ?? 1,
        modis_count: o.modis_count ?? null,
        viirs_count: o.viirs_count ?? null,
      },
    })),
  };
}

const CSV_FIELDS: (keyof FireObservation)[] = [
  "latitude",
  "longitude",
  "acq_date",
  "acq_time",
  "satellite",
  "confidence",
  "frp",
  "brightness",
  "source",
  "grid_id",
  "observation_count",
  "modis_count",
  "viirs_count",
];

export function toCSV(obs: FireObservation[]): string {
  const rows = obs.map((o) => CSV_FIELDS.map((k) => JSON.stringify(o[k] ?? "")).join(","));
  return [CSV_FIELDS.join(","), ...rows].join("\n");
}

export function formatNumber(n: number | null | undefined, digits = 0): string {
  if (n === null || n === undefined) return "—";
  return n.toLocaleString("en-US", { maximumFractionDigits: digits });
}
