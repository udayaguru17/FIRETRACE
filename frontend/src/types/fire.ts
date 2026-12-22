// Strongly typed FIRETRACE data structures (mirrors docs/DATA_SCHEMA.md common fields).

export type SensorSource = "MODIS" | "VIIRS" | "MIXED";
export const SATELLITE_PLATFORMS = [
  "MODIS_TERRA",
  "MODIS_AQUA",
  "VIIRS_SUOMI_NPP",
  "VIIRS_NOAA_20",
] as const;
export type SatellitePlatform = typeof SATELLITE_PLATFORMS[number];
export type SensorFilter =
  | "modis"
  | "viirs"
  | "both"
  | SatellitePlatform;
export type PlatformFilter = "all" | SatellitePlatform;
export type TimeInterval = "month" | "quarter" | "year";
export type ProjectionMode = "globe" | "mercator";
export type RegionKey = "global" | "asia" | "southeast-asia" | "indonesia" | "study";
export type ApiStatus = "Checking" | "Connected" | "Offline";
export type DatasetStatus = "loading" | "ready" | "unavailable" | "error";

/** One original MODIS / VIIRS observation. Original source fields are preserved. */
export interface FireObservation {
  latitude: number;
  longitude: number;
  acq_date: string; // YYYY-MM-DD
  acq_time: string;
  satellite: string;
  confidence: string | number | null;
  frp: number | null;
  brightness: number | null;
  source: SensorSource;
  platform?: SatellitePlatform | "MULTI_PLATFORM";
  platform_counts?: Record<SatellitePlatform, number>;
  date_from?: string;
  date_to?: string;
  grid_id?: string | null;
  observation_count?: number;
  modis_count?: number;
  viirs_count?: number;
  is_aggregate?: boolean;
  [attribute: string]: unknown;
}

export interface FireFilter {
  year: number;
  month: number; // 0-11
  interval: TimeInterval;
  sensor: SensorFilter;
}

export interface FireStats {
  total: number;
  modis: number;
  viirs: number;
  peakFrp: number | null;
}

export interface MapSettings {
  projection: ProjectionMode;
  playbackMs: number;
}

export interface FocusRequest {
  region: RegionKey;
  seq: number;
  destination?: {
    longitude: number;
    latitude: number;
    altitude: number;
  };
}

export interface FirePointFeature {
  type: "Feature";
  geometry: { type: "Point"; coordinates: [number, number] };
  properties: Record<string, string | number | null>;
}

export interface FireFeatureCollection {
  type: "FeatureCollection";
  features: FirePointFeature[];
}
