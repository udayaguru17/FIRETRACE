import { requestJson } from "./api";
import type { HistoricalDatasetSummary } from "../types/dataset";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isCountRecord(value: unknown): value is Record<string, number> {
  return isRecord(value)
    && Object.values(value).every((count) => typeof count === "number" && Number.isFinite(count) && count >= 0);
}

function readCount(record: Record<string, unknown>, key: string): number {
  const value = record[key];
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) {
    throw new Error(`Historical dataset summary field "${key}" is invalid`);
  }
  return value;
}

function parseSummary(value: unknown): HistoricalDatasetSummary {
  if (!isRecord(value)
    || typeof value.dataset_id !== "string"
    || typeof value.total_observations !== "number"
    || !Number.isFinite(value.total_observations)
    || value.total_observations < 0
    || typeof value.date_from !== "string"
    || typeof value.date_to !== "string"
    || !isCountRecord(value.sensor_counts)
    || !Array.isArray(value.platforms)
    || !Array.isArray(value.yearly_counts)
    || !isRecord(value.integrity)
    || typeof value.coverage_note !== "string"
    || typeof value.provenance_note !== "string") {
    throw new Error("Historical dataset summary has an invalid shape");
  }

  const platforms = value.platforms.map((item) => {
    if (!isRecord(item) || typeof item.platform !== "string") {
      throw new Error("Historical dataset platform summary has an invalid shape");
    }
    return { platform: item.platform, observation_count: readCount(item, "observation_count") };
  });
  const yearlyCounts = value.yearly_counts.map((item) => {
    if (!isRecord(item) || typeof item.year !== "number" || !Number.isInteger(item.year)) {
      throw new Error("Historical yearly summary has an invalid shape");
    }
    return { year: item.year, observation_count: readCount(item, "observation_count") };
  });

  const integrity = value.integrity;
  if (!isCountRecord(integrity.null_required_values)) {
    throw new Error("Historical dataset integrity summary has an invalid shape");
  }

  return {
    dataset_id: value.dataset_id,
    total_observations: value.total_observations,
    date_from: value.date_from,
    date_to: value.date_to,
    sensor_counts: value.sensor_counts,
    platforms,
    yearly_counts: yearlyCounts,
    integrity: {
      null_required_values: integrity.null_required_values,
      invalid_coordinates: readCount(integrity, "invalid_coordinates"),
      invalid_dates: readCount(integrity, "invalid_dates"),
      timestamp_mismatches: readCount(integrity, "timestamp_mismatches"),
      negative_frp: readCount(integrity, "negative_frp"),
      frp_valid_mismatches: readCount(integrity, "frp_valid_mismatches"),
    },
    coverage_note: value.coverage_note,
    provenance_note: value.provenance_note,
  };
}

export async function fetchDatasetSummary(signal: AbortSignal): Promise<HistoricalDatasetSummary> {
  return parseSummary(
    await requestJson("/api/observations/summary", { signal }),
  );
}
