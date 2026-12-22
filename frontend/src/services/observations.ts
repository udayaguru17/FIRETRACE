import {
  SATELLITE_PLATFORMS,
  type FireObservation,
  type PlatformFilter,
  type SatellitePlatform,
  type SensorFilter,
  type SensorSource,
} from "../types/fire";
import { requestJson } from "./api";

export interface GeographicBounds {
  west: number;
  south: number;
  east: number;
  north: number;
}

export interface ObservationQueryResult {
  items: FireObservation[];
  hasMore: boolean;
  nextOffsets: number[];
}

export interface SpatialGridCell {
  center_longitude: number;
  center_latitude: number;
  observation_count: number;
  modis_terra_count: number;
  modis_aqua_count: number;
  suomi_npp_count: number;
  noaa_20_count: number;
  mean_frp_mw: number | null;
  total_frp_mw: number | null;
  valid_frp_count: number;
}

export interface SpatialGridResult {
  cells: SpatialGridCell[];
  totalObservations: number;
}

const PLATFORM_LABELS: Record<SatellitePlatform, string> = {
  MODIS_TERRA: "MODIS Terra",
  MODIS_AQUA: "MODIS Aqua",
  VIIRS_SUOMI_NPP: "VIIRS Suomi-NPP",
  VIIRS_NOAA_20: "VIIRS NOAA-20",
};

export type ObservationPlatformFilter = PlatformFilter | SensorFilter;

const PLATFORM_FILTERS: Record<ObservationPlatformFilter, SatellitePlatform[]> = {
  all: [...SATELLITE_PLATFORMS],
  both: [...SATELLITE_PLATFORMS],
  modis: ["MODIS_TERRA", "MODIS_AQUA"],
  viirs: ["VIIRS_SUOMI_NPP", "VIIRS_NOAA_20"],
  MODIS_TERRA: ["MODIS_TERRA"],
  MODIS_AQUA: ["MODIS_AQUA"],
  VIIRS_SUOMI_NPP: ["VIIRS_SUOMI_NPP"],
  VIIRS_NOAA_20: ["VIIRS_NOAA_20"],
};

function platformsForFilter(filter: ObservationPlatformFilter): SatellitePlatform[] {
  return PLATFORM_FILTERS[filter];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function finiteNumber(value: unknown, name: string): number {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`Observation response field "${name}" is invalid`);
  }
  return value;
}

function parseObservation(value: unknown): FireObservation {
  if (!isRecord(value)
    || (value.sensor !== "MODIS" && value.sensor !== "VIIRS")
    || !SATELLITE_PLATFORMS.includes(value.platform as SatellitePlatform)
    || typeof value.acquisition_date !== "string"
    || typeof value.acquisition_time_utc !== "string"
    || typeof value.platform !== "string") {
    throw new Error("Observation response contains an invalid record");
  }
  const platform = value.platform as SatellitePlatform;

  const brightness = value.sensor === "MODIS"
    ? value.modis_brightness
    : value.viirs_bright_ti4;

  return {
    ...value,
    latitude: finiteNumber(value.latitude, "latitude"),
    longitude: finiteNumber(value.longitude, "longitude"),
    acq_date: value.acquisition_date,
    acq_time: value.acquisition_time_utc,
    satellite: PLATFORM_LABELS[platform],
    platform,
    confidence: typeof value.confidence_original === "number" || typeof value.confidence_original === "string"
      ? value.confidence_original
      : null,
    frp: typeof value.frp_mw === "number" && Number.isFinite(value.frp_mw) ? value.frp_mw : null,
    brightness: typeof brightness === "number" && Number.isFinite(brightness) ? brightness : null,
    source: value.sensor as SensorSource,
  };
}

function appendBounds(params: URLSearchParams, bounds: GeographicBounds): void {
  params.set("west", String(bounds.west));
  params.set("south", String(bounds.south));
  params.set("east", String(bounds.east));
  params.set("north", String(bounds.north));
}

function splitAtDateLine(bounds: GeographicBounds): GeographicBounds[] {
  if (bounds.west <= bounds.east) return [bounds];
  return [
    { ...bounds, east: 180 },
    { ...bounds, west: -180 },
  ];
}

export async function fetchFireObservations(
  dateFrom: string,
  dateTo: string,
  platform: ObservationPlatformFilter,
  bounds: GeographicBounds,
  signal: AbortSignal,
  offsets?: number[],
  limit = 1000,
): Promise<ObservationQueryResult> {
  const boxes = splitAtDateLine(bounds);
  const pages = await Promise.all(boxes.map(async (box, index) => {
    const offset = offsets?.[index] ?? 0;
    const boxLimit = Math.max(1, Math.ceil(limit / boxes.length));
    const params = new URLSearchParams({
      date_from: dateFrom,
      date_to: dateTo,
      limit: String(boxLimit),
      offset: String(offset),
    });
    platformsForFilter(platform).forEach((value) => params.append("platforms", value));
    appendBounds(params, box);
    const body = await requestJson(`/api/observations?${params.toString()}`, { signal });
    if (!isRecord(body) || !Array.isArray(body.items) || typeof body.has_more !== "boolean") {
      throw new Error("Observation API returned an invalid page");
    }
    return {
      items: body.items.map(parseObservation),
      hasMore: body.has_more,
    };
  }));
  return {
    items: pages.flatMap((page) => page.items),
    hasMore: pages.some((page) => page.hasMore),
    nextOffsets: pages.map((page, index) => (offsets?.[index] ?? 0) + page.items.length),
  };
}

function parseGridCell(value: unknown): SpatialGridCell {
  if (!isRecord(value)) throw new Error("Spatial grid response contains an invalid cell");
  const optionalNumber = (field: unknown) => typeof field === "number" && Number.isFinite(field) ? field : null;
  return {
    center_longitude: finiteNumber(value.center_longitude, "center_longitude"),
    center_latitude: finiteNumber(value.center_latitude, "center_latitude"),
    observation_count: finiteNumber(value.observation_count, "observation_count"),
    modis_terra_count: finiteNumber(value.modis_terra_count, "modis_terra_count"),
    modis_aqua_count: finiteNumber(value.modis_aqua_count, "modis_aqua_count"),
    suomi_npp_count: finiteNumber(value.suomi_npp_count, "suomi_npp_count"),
    noaa_20_count: finiteNumber(value.noaa_20_count, "noaa_20_count"),
    mean_frp_mw: optionalNumber(value.mean_frp_mw),
    total_frp_mw: optionalNumber(value.total_frp_mw),
    valid_frp_count: finiteNumber(value.valid_frp_count, "valid_frp_count"),
  };
}

export async function fetchSpatialGrid(
  dateFrom: string,
  dateTo: string,
  platform: ObservationPlatformFilter,
  bounds: GeographicBounds,
  cellSizeMeters: number,
  signal: AbortSignal,
): Promise<SpatialGridResult> {
  const boxes = splitAtDateLine(bounds);
  const results = await Promise.all(boxes.map(async (box) => {
    const params = new URLSearchParams({
      date_from: dateFrom,
      date_to: dateTo,
      cell_size_m: String(cellSizeMeters),
    });
    platformsForFilter(platform).forEach((value) => params.append("platforms", value));
    appendBounds(params, box);
    const body = await requestJson(
      `/api/observations/spatial-grid?${params.toString()}`,
      { signal },
    );
    if (!isRecord(body) || !Array.isArray(body.cells)) {
      throw new Error("Spatial grid API returned an invalid response");
    }
    return {
      cells: body.cells.map(parseGridCell),
      totalObservations: finiteNumber(body.total_observations, "total_observations"),
    };
  }));
  return {
    cells: results.flatMap((result) => result.cells),
    totalObservations: results.reduce((total, result) => total + result.totalObservations, 0),
  };
}

export function spatialCellsToObservations(
  cells: SpatialGridCell[],
  platformFilter: ObservationPlatformFilter,
  dateFrom: string,
  dateTo: string,
): FireObservation[] {
  return cells.flatMap((cell) => {
    const platformCounts: Record<SatellitePlatform, number> = {
      MODIS_TERRA: cell.modis_terra_count,
      MODIS_AQUA: cell.modis_aqua_count,
      VIIRS_SUOMI_NPP: cell.suomi_npp_count,
      VIIRS_NOAA_20: cell.noaa_20_count,
    };
    const selectedPlatforms = platformsForFilter(platformFilter);
    const selectedModisCount = selectedPlatforms
      .filter((platform) => platform.startsWith("MODIS"))
      .reduce((total, platform) => total + platformCounts[platform], 0);
    const selectedViirsCount = selectedPlatforms
      .filter((platform) => platform.startsWith("VIIRS"))
      .reduce((total, platform) => total + platformCounts[platform], 0);
    const observationCount = selectedModisCount + selectedViirsCount;
    if (observationCount === 0) return [];

    const source: SensorSource = selectedModisCount > 0 && selectedViirsCount > 0
      ? "MIXED"
      : selectedModisCount > 0
        ? "MODIS"
        : "VIIRS";
    const selectedPlatformLabels = selectedPlatforms
      .filter((platform) => platformCounts[platform] > 0)
      .map((platform) => PLATFORM_LABELS[platform]);
    const selectedPlatform = selectedPlatforms.length === 1 ? selectedPlatforms[0] : null;
    const satellite = selectedPlatform
      ? `${PLATFORM_LABELS[selectedPlatform]} · aggregated grid cell`
      : "Multiple platforms · aggregated grid cell";

    return [{
      latitude: cell.center_latitude,
      longitude: cell.center_longitude,
      acq_date: dateFrom === dateTo ? dateFrom : `${dateFrom} to ${dateTo}`,
      acq_time: "—",
      satellite,
      confidence: null,
      frp: selectedPlatforms.length === SATELLITE_PLATFORMS.length ? cell.mean_frp_mw : null,
      brightness: null,
      source,
      platform: selectedPlatform ?? "MULTI_PLATFORM",
      platform_counts: platformCounts,
      date_from: dateFrom,
      date_to: dateTo,
      observation_count: observationCount,
      modis_count: selectedModisCount,
      viirs_count: selectedViirsCount,
      valid_frp_count: cell.valid_frp_count,
      selected_platforms: selectedPlatformLabels,
      total_frp_mw: selectedPlatforms.length === SATELLITE_PLATFORMS.length ? cell.total_frp_mw : null,
      is_aggregate: true,
    }];
  });
}
