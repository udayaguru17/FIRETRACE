export interface DatasetYearCount {
  year: number;
  observation_count: number;
}

export interface DatasetPlatformCount {
  platform: string;
  observation_count: number;
}

export interface HistoricalDatasetSummary {
  dataset_id: string;
  total_observations: number;
  date_from: string;
  date_to: string;
  sensor_counts: Record<string, number>;
  platforms: DatasetPlatformCount[];
  yearly_counts: DatasetYearCount[];
  integrity: {
    null_required_values: Record<string, number>;
    invalid_coordinates: number;
    invalid_dates: number;
    timestamp_mismatches: number;
    negative_frp: number;
    frp_valid_mismatches: number;
  };
  coverage_note: string;
  provenance_note: string;
}

export type SummaryStatus = "loading" | "ready" | "unavailable" | "error";
