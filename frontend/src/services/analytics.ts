import { SATELLITE_PLATFORMS, type SatellitePlatform } from "../types/fire";
import type { SensorFilter } from "../types/fire";
import type { GeographicBounds } from "./observations";
import { requestJson } from "./api";

export interface AnalyticsPlatformCount {
  platform: SatellitePlatform;
  observation_count: number;
  frp_valid_observations: number;
  average_frp_mw: number | null;
  maximum_frp_mw: number | null;
}

export interface AnalyticsTemporalCount {
  period_start: string;
  observation_count: number;
  modis_observation_count: number;
  viirs_observation_count: number;
}

export interface AnalyticsConfidenceCount {
  scale: "numeric_0_100" | "categorical";
  category: string;
  observation_count: number;
}

export interface HistoricalAnalytics {
  date_from: string;
  date_to: string;
  temporal_interval: "day" | "week";
  total_observations: number;
  platform_counts: AnalyticsPlatformCount[];
  yearly_counts: { year: number; observation_count: number }[];
  frp_valid_observations: number;
  frp_invalid_observations: number;
  average_frp_mw: number | null;
  maximum_frp_mw: number | null;
  temporal_counts: AnalyticsTemporalCount[];
  confidence_counts: AnalyticsConfidenceCount[];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function count(value: unknown, name: string): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0) {
    throw new Error(`Analytics response field "${name}" is invalid`);
  }
  return value;
}

function optionalNonNegative(value: unknown, name: string): number | null {
  if (value === null) return null;
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) {
    throw new Error(`Analytics response field "${name}" is invalid`);
  }
  return value;
}

function isConfidenceScale(value: unknown): value is AnalyticsConfidenceCount["scale"] {
  return value === "numeric_0_100" || value === "categorical";
}

function parseAnalytics(value: unknown): HistoricalAnalytics {
  if (!isRecord(value)
    || typeof value.date_from !== "string"
    || typeof value.date_to !== "string"
    || (value.temporal_interval !== "day" && value.temporal_interval !== "week")
    || !Array.isArray(value.platform_counts)
    || !Array.isArray(value.yearly_counts)
    || !Array.isArray(value.temporal_counts)
    || !Array.isArray(value.confidence_counts)) {
    throw new Error("Historical analytics response has an invalid shape");
  }

  const platformCounts = value.platform_counts.map((item) => {
    if (!isRecord(item)
      || typeof item.platform !== "string"
      || !SATELLITE_PLATFORMS.includes(item.platform as SatellitePlatform)) {
      throw new Error("Historical analytics contains an invalid platform count");
    }
    return {
      platform: item.platform as SatellitePlatform,
      observation_count: count(item.observation_count, "platform observation_count"),
      frp_valid_observations: count(item.frp_valid_observations, "platform frp_valid_observations"),
      average_frp_mw: optionalNonNegative(item.average_frp_mw, "platform average_frp_mw"),
      maximum_frp_mw: optionalNonNegative(item.maximum_frp_mw, "platform maximum_frp_mw"),
    };
  });
  const yearlyCounts = value.yearly_counts.map((item) => {
    if (!isRecord(item) || typeof item.year !== "number" || !Number.isInteger(item.year)) {
      throw new Error("Historical analytics contains an invalid yearly count");
    }
    return {
      year: item.year,
      observation_count: count(item.observation_count, "yearly observation_count"),
    };
  });
  const temporalCounts = value.temporal_counts.map((item) => {
    if (!isRecord(item) || typeof item.period_start !== "string") {
      throw new Error("Historical analytics contains an invalid temporal count");
    }
    return {
      period_start: item.period_start,
      observation_count: count(item.observation_count, "temporal observation_count"),
      modis_observation_count: count(item.modis_observation_count, "temporal MODIS observation_count"),
      viirs_observation_count: count(item.viirs_observation_count, "temporal VIIRS observation_count"),
    };
  });
  const confidenceCounts = value.confidence_counts.map((item) => {
    if (!isRecord(item)) {
      throw new Error("Historical analytics contains an invalid confidence count");
    }
    if (!isConfidenceScale(item.scale) || typeof item.category !== "string") {
      throw new Error("Historical analytics contains an invalid confidence count");
    }
    return {
      scale: item.scale,
      category: item.category,
      observation_count: count(item.observation_count, "confidence observation_count"),
    };
  });

  return {
    date_from: value.date_from,
    date_to: value.date_to,
    temporal_interval: value.temporal_interval,
    total_observations: count(value.total_observations, "total_observations"),
    platform_counts: platformCounts,
    yearly_counts: yearlyCounts,
    frp_valid_observations: count(value.frp_valid_observations, "frp_valid_observations"),
    frp_invalid_observations: count(value.frp_invalid_observations, "frp_invalid_observations"),
    average_frp_mw: optionalNonNegative(value.average_frp_mw, "average_frp_mw"),
    maximum_frp_mw: optionalNonNegative(value.maximum_frp_mw, "maximum_frp_mw"),
    temporal_counts: temporalCounts,
    confidence_counts: confidenceCounts,
  };
}

interface AnalyticsRequestOptions {
  bounds?: GeographicBounds;
  platforms?: SatellitePlatform[];
  temporalInterval?: "day" | "week";
}

async function requestAnalytics(
  dateFrom: string,
  dateTo: string,
  signal: AbortSignal,
  options: AnalyticsRequestOptions = {},
): Promise<HistoricalAnalytics> {
  const params = new URLSearchParams({
    date_from: dateFrom,
    date_to: dateTo,
    temporal_interval: options.temporalInterval ?? "day",
  });
  if (options.bounds) {
    params.set("west", String(options.bounds.west));
    params.set("south", String(options.bounds.south));
    params.set("east", String(options.bounds.east));
    params.set("north", String(options.bounds.north));
  }
  options.platforms?.forEach((platform) => params.append("platforms", platform));
  return parseAnalytics(await requestJson(`/api/observations/analytics?${params.toString()}`, { signal }));
}

export async function fetchHistoricalAnalytics(
  dateFrom: string,
  dateTo: string,
  signal: AbortSignal,
): Promise<HistoricalAnalytics> {
  return requestAnalytics(dateFrom, dateTo, signal);
}

function platformsForSensor(sensor: SensorFilter): SatellitePlatform[] {
  if (sensor === "modis") return ["MODIS_TERRA", "MODIS_AQUA"];
  if (sensor === "viirs") return ["VIIRS_SUOMI_NPP", "VIIRS_NOAA_20"];
  if (sensor === "both") return [...SATELLITE_PLATFORMS];
  return [sensor];
}

function splitBoundsAtDateLine(bounds: GeographicBounds): GeographicBounds[] {
  if (bounds.west <= bounds.east) return [bounds];
  return [
    { ...bounds, east: 180 },
    { ...bounds, west: -180 },
  ];
}

function mergeAnalytics(
  results: HistoricalAnalytics[],
  dateFrom: string,
  dateTo: string,
  temporalInterval: "day" | "week",
): HistoricalAnalytics {
  if (results.length === 1) return results[0];

  const platformCounts = new Map<SatellitePlatform, AnalyticsPlatformCount>();
  const yearlyCounts = new Map<number, number>();
  const temporalCounts = new Map<string, AnalyticsTemporalCount>();
  const confidenceCounts = new Map<string, AnalyticsConfidenceCount>();
  let totalObservations = 0;
  let frpValidObservations = 0;
  let frpInvalidObservations = 0;
  let frpSum = 0;
  let maximumFrp: number | null = null;

  for (const result of results) {
    totalObservations += result.total_observations;
    frpValidObservations += result.frp_valid_observations;
    frpInvalidObservations += result.frp_invalid_observations;
    if (result.average_frp_mw !== null) {
      frpSum += result.average_frp_mw * result.frp_valid_observations;
    }
    if (result.maximum_frp_mw !== null) {
      maximumFrp = maximumFrp === null ? result.maximum_frp_mw : Math.max(maximumFrp, result.maximum_frp_mw);
    }
    for (const item of result.platform_counts) {
      const current = platformCounts.get(item.platform);
      if (!current) {
        platformCounts.set(item.platform, { ...item });
        continue;
      }
      const validCount = current.frp_valid_observations + item.frp_valid_observations;
      const sum = (current.average_frp_mw ?? 0) * current.frp_valid_observations
        + (item.average_frp_mw ?? 0) * item.frp_valid_observations;
      current.observation_count += item.observation_count;
      current.frp_valid_observations = validCount;
      current.average_frp_mw = validCount > 0 ? sum / validCount : null;
      current.maximum_frp_mw = current.maximum_frp_mw === null
        ? item.maximum_frp_mw
        : item.maximum_frp_mw === null
          ? current.maximum_frp_mw
          : Math.max(current.maximum_frp_mw, item.maximum_frp_mw);
    }
    for (const item of result.yearly_counts) {
      yearlyCounts.set(item.year, (yearlyCounts.get(item.year) ?? 0) + item.observation_count);
    }
    for (const item of result.temporal_counts) {
      const current = temporalCounts.get(item.period_start);
      if (current) {
        current.observation_count += item.observation_count;
        current.modis_observation_count += item.modis_observation_count;
        current.viirs_observation_count += item.viirs_observation_count;
      } else {
        temporalCounts.set(item.period_start, { ...item });
      }
    }
    for (const item of result.confidence_counts) {
      const key = `${item.scale}:${item.category}`;
      const current = confidenceCounts.get(key);
      if (current) current.observation_count += item.observation_count;
      else confidenceCounts.set(key, { ...item });
    }
  }

  return {
    date_from: dateFrom,
    date_to: dateTo,
    temporal_interval: temporalInterval,
    total_observations: totalObservations,
    platform_counts: [...platformCounts.values()],
    yearly_counts: [...yearlyCounts.entries()]
      .sort(([yearA], [yearB]) => yearA - yearB)
      .map(([year, observation_count]) => ({ year, observation_count })),
    frp_valid_observations: frpValidObservations,
    frp_invalid_observations: frpInvalidObservations,
    average_frp_mw: frpValidObservations > 0 ? frpSum / frpValidObservations : null,
    maximum_frp_mw: maximumFrp,
    temporal_counts: [...temporalCounts.values()].sort((a, b) => a.period_start.localeCompare(b.period_start)),
    confidence_counts: [...confidenceCounts.values()].sort((a, b) => (
      a.scale.localeCompare(b.scale) || a.category.localeCompare(b.category)
    )),
  };
}

export async function fetchRegionalAnalytics(
  dateFrom: string,
  dateTo: string,
  bounds: GeographicBounds,
  sensor: SensorFilter,
  temporalInterval: "day" | "week",
  signal: AbortSignal,
): Promise<HistoricalAnalytics> {
  const boxes = splitBoundsAtDateLine(bounds);
  const results = await Promise.all(boxes.map((box) => requestAnalytics(dateFrom, dateTo, signal, {
    bounds: box,
    platforms: platformsForSensor(sensor),
    temporalInterval,
  })));
  return mergeAnalytics(results, dateFrom, dateTo, temporalInterval);
}
