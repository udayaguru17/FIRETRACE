const NATURAL_EARTH_BASE_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/ca96624a56bd078437bca8184e78163e5039ad19/geojson";
export const COUNTRY_DATA_URL = `${NATURAL_EARTH_BASE_URL}/ne_110m_admin_0_countries.geojson`;
export const COUNTRY_BOUNDARY_DATA_URL = `${NATURAL_EARTH_BASE_URL}/ne_110m_admin_0_boundary_lines_land.geojson`;
export const STATE_DATA_URL = `${NATURAL_EARTH_BASE_URL}/ne_50m_admin_1_states_provinces.geojson`;
export const STATE_BOUNDARY_DATA_URL = `${NATURAL_EARTH_BASE_URL}/ne_50m_admin_1_states_provinces_lines.geojson`;
export const CITY_DATA_URL = `${NATURAL_EARTH_BASE_URL}/ne_50m_populated_places.geojson`;

export interface GeographicPlace {
  name: string;
  kind: "country" | "region" | "city";
  longitude: number;
  latitude: number;
  priority: number;
}

const naturalEarthDataCache = new Map<string, Promise<unknown>>();
const naturalEarthPropertiesCache = new Map<string, Promise<Record<string, unknown>[]>>();
let geographicSearchPlacesCache: Promise<GeographicPlace[]> | null = null;

export function loadNaturalEarthData(url: string): Promise<unknown> {
  const cached = naturalEarthDataCache.get(url);
  if (cached) return cached;

  const request = fetch(url).then(async (response) => {
    if (!response.ok) throw new Error(`Natural Earth data request failed (${response.status}).`);
    return response.json() as Promise<unknown>;
  });
  naturalEarthDataCache.set(url, request);
  void request.catch(() => {
    if (naturalEarthDataCache.get(url) === request) naturalEarthDataCache.delete(url);
  });
  return request;
}

export function loadNaturalEarthProperties(url: string): Promise<Record<string, unknown>[]> {
  const cached = naturalEarthPropertiesCache.get(url);
  if (cached) return cached;

  const request = loadNaturalEarthData(url).then((data) => {
    if (typeof data !== "object" || data === null || !("features" in data) || !Array.isArray(data.features)) {
      throw new Error("Natural Earth data contains an invalid feature collection.");
    }
    return data.features.map((feature: unknown) => {
      if (typeof feature !== "object" || feature === null || !("properties" in feature)) {
        throw new Error("Natural Earth data contains an invalid feature.");
      }
      const properties: unknown = feature.properties;
      if (typeof properties !== "object" || properties === null || Array.isArray(properties)) {
        throw new Error("Natural Earth feature contains invalid properties.");
      }
      return properties as Record<string, unknown>;
    });
  });
  naturalEarthPropertiesCache.set(url, request);
  void request.catch(() => {
    if (naturalEarthPropertiesCache.get(url) === request) naturalEarthPropertiesCache.delete(url);
  });
  return request;
}

function makePlace(
  name: unknown,
  kind: GeographicPlace["kind"],
  longitude: unknown,
  latitude: unknown,
  priority: unknown,
): GeographicPlace | null {
  if (typeof name !== "string" || !name.trim()
    || typeof longitude !== "number" || !Number.isFinite(longitude)
    || typeof latitude !== "number" || !Number.isFinite(latitude)) {
    return null;
  }
  return {
    name: name.trim(),
    kind,
    longitude,
    latitude,
    priority: typeof priority === "number" && Number.isFinite(priority) ? priority : 10,
  };
}

function propertyText(properties: Record<string, unknown>, ...keys: string[]): unknown {
  return keys.map((key) => properties[key]).find((value) => typeof value === "string" && value.trim());
}

export function loadGeographicSearchPlaces(): Promise<GeographicPlace[]> {
  if (geographicSearchPlacesCache) return geographicSearchPlacesCache;

  const request = Promise.all([
    loadNaturalEarthProperties(COUNTRY_DATA_URL),
    loadNaturalEarthProperties(STATE_DATA_URL),
    loadNaturalEarthProperties(CITY_DATA_URL),
  ]).then(([countries, regions, cities]) => {
    const places: GeographicPlace[] = [];
    for (const properties of countries) {
      const place = makePlace(
        propertyText(properties, "NAME_EN", "NAME", "ADMIN"),
        "country",
        properties.LABEL_X,
        properties.LABEL_Y,
        properties.LABELRANK,
      );
      if (place) places.push(place);
    }
    for (const properties of regions) {
      const place = makePlace(
        propertyText(properties, "name_en", "name", "name_local"),
        "region",
        properties.longitude,
        properties.latitude,
        properties.labelrank,
      );
      if (place) places.push(place);
    }
    for (const properties of cities) {
      const rank = Number(properties.SCALERANK);
      const minZoom = Number(properties.MIN_ZOOM);
      if ((Number.isFinite(rank) && rank > 8) || (Number.isFinite(minZoom) && minZoom > 8)) continue;
      const place = makePlace(
        propertyText(properties, "NAME_EN", "NAME"),
        "city",
        properties.LONGITUDE,
        properties.LATITUDE,
        rank,
      );
      if (place) places.push(place);
    }
    return places;
  });
  geographicSearchPlacesCache = request;
  void request.catch(() => {
    if (geographicSearchPlacesCache === request) geographicSearchPlacesCache = null;
  });
  return request;
}
