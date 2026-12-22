import type { RegionKey, SensorFilter, SensorSource } from "../types/fire";

// Existing FIRETRACE study configuration (values carried over from the previous UI).
export const STUDY_REGION = {
  name: "South Sumatra",
  country: "Indonesia",
  macroRegion: "Asia Pacific",
  center: [104.7, -3.0] as [number, number],
  analysisGrid: "1 km",
  periodStart: "01 Jan 2012",
  periodEnd: "31 Dec 2020",
  startYear: 2012,
  endYear: 2020,
  tag: "Pilot study",
};

export interface RegionView {
  key: RegionKey;
  label: string;
  center: [number, number];
  zoom: number;
}

export const REGION_VIEWS: Record<RegionKey, RegionView> = {
  global: { key: "global", label: "Global", center: [0, 0], zoom: 0.62 },
  asia: { key: "asia", label: "Asia & Southeast Asia", center: [106, 6], zoom: 2.1 },
  "southeast-asia": { key: "southeast-asia", label: "Southeast Asia", center: [112, 3], zoom: 3.3 },
  indonesia: { key: "indonesia", label: "Indonesia", center: [117, -2.5], zoom: 4 },
  study: { key: "study", label: "South Sumatra (study region)", center: STUDY_REGION.center, zoom: 6.6 },
};

export const REGION_ORDER: RegionKey[] = ["global", "asia", "southeast-asia", "indonesia", "study"];
export const DEFAULT_REGION: RegionKey = "global";

export const SENSOR_META: Record<SensorSource, { platform: string; resolution: string }> = {
  MODIS: { platform: "Terra / Aqua", resolution: "~1 km" },
  VIIRS: { platform: "Suomi-NPP / NOAA-20", resolution: "375 m" },
  MIXED: { platform: "MODIS + VIIRS", resolution: "Aggregated grid" },
};

export const SENSOR_LABELS: Record<SensorFilter, string> = {
  modis: "MODIS",
  viirs: "VIIRS",
  both: "MODIS + VIIRS",
  MODIS_TERRA: "MODIS Terra",
  MODIS_AQUA: "MODIS Aqua",
  VIIRS_SUOMI_NPP: "VIIRS Suomi-NPP",
  VIIRS_NOAA_20: "VIIRS NOAA-20",
};

export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const PLAYBACK_SPEEDS = [
  { ms: 2000, label: "Slow" },
  { ms: 1200, label: "Normal" },
  { ms: 600, label: "Fast" },
];
