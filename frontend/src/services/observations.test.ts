import { describe, expect, it } from "vitest";
import { spatialCellsToObservations, type SpatialGridCell } from "./observations";

const cell: SpatialGridCell = {
  center_longitude: 104.5,
  center_latitude: -3.25,
  observation_count: 7,
  modis_terra_count: 2,
  modis_aqua_count: 1,
  suomi_npp_count: 3,
  noaa_20_count: 1,
  mean_frp_mw: 12.5,
  total_frp_mw: 75,
  valid_frp_count: 6,
};

describe("spatialCellsToObservations", () => {
  it("preserves aggregated sensor totals and their real grid center", () => {
    const [observation] = spatialCellsToObservations([cell], "both", "2025-11-15", "2025-11-15");

    expect(observation).toMatchObject({
      latitude: -3.25,
      longitude: 104.5,
      source: "MIXED",
      observation_count: 7,
      modis_count: 3,
      viirs_count: 4,
      frp: 12.5,
      is_aggregate: true,
    });
  });

  it("filters empty sensor cells and uses that sensor's count", () => {
    const [observation] = spatialCellsToObservations([cell], "modis", "2025-11-15", "2025-11-15");
    const emptyResult = spatialCellsToObservations(
      [{ ...cell, modis_terra_count: 0, modis_aqua_count: 0 }],
      "modis",
      "2025-11-15",
      "2025-11-15",
    );

    expect(observation).toMatchObject({
      source: "MODIS",
      platform: "MULTI_PLATFORM",
      observation_count: 3,
      frp: null,
    });
    expect(emptyResult).toEqual([]);
  });
});
