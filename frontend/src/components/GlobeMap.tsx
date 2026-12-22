import { useEffect, useRef, useState } from "react";
import {
  Crosshair,
  Minus,
  Plus,
  RotateCcw,
  X,
} from "lucide-react";
import type * as CesiumTypes from "cesium";
import { DEFAULT_REGION, REGION_VIEWS } from "../config/study";
import { fetchFireObservations, fetchSpatialGrid, spatialCellsToObservations, type GeographicBounds } from "../services/observations";
import {
  CITY_DATA_URL,
  COUNTRY_BOUNDARY_DATA_URL,
  COUNTRY_DATA_URL,
  loadNaturalEarthData,
  loadNaturalEarthProperties,
  STATE_BOUNDARY_DATA_URL,
  STATE_DATA_URL,
} from "../services/geography";
import type { FireObservation, FocusRequest, MapSettings, ProjectionMode, SensorFilter } from "../types/fire";

const MAX_VISIBLE_OBSERVATIONS = 20_000;
const MAX_POINT_OBSERVATIONS = 5000;
const GRID_ZOOM_THRESHOLD_METERS = 2_500_000;
function startPerformanceStage(): number | null {
  return import.meta.env.DEV ? performance.now() : null;
}

function logPerformanceStage(name: string, start: number | null): void {
  if (start !== null) console.debug(`[GlobeMap] ${name}: ${(performance.now() - start).toFixed(1)} ms`);
}

interface GeographicLabel {
  entity: CesiumTypes.Entity;
  text: string;
  kind: "country" | "region" | "city";
  priority: number;
  fontSize: number;
  minHeight: number;
  maxHeight: number;
  visible: boolean;
}

interface ObservationPalette {
  modis: CesiumTypes.Color;
  viirs: CesiumTypes.Color;
  other: CesiumTypes.Color;
  modisAggregate: CesiumTypes.Color;
  viirsAggregate: CesiumTypes.Color;
  otherAggregate: CesiumTypes.Color;
  aggregateOutline: CesiumTypes.Color;
  selected: CesiumTypes.Color;
  individualOutline: CesiumTypes.Color;
}

interface ViewportObservationState {
  key: string;
  state: ObservationLoadState;
  pointQuery: { date: string; sensor: SensorFilter; bounds: GeographicBounds; offsets: number[] } | null;
}

function addGeographicLabel(
  source: CesiumTypes.CustomDataSource,
  Cesium: typeof import("cesium"),
  labels: GeographicLabel[],
  text: string,
  longitude: number,
  latitude: number,
  kind: "country" | "region" | "city",
  minHeight: number,
  maxHeight: number,
  priority: number,
): void {
  if (!text || !Number.isFinite(longitude) || !Number.isFinite(latitude)) return;
  const isCountry = kind === "country";
  const label = source.entities.add({
    position: Cesium.Cartesian3.fromDegrees(longitude, latitude),
    label: {
      text,
      font: isCountry ? "12px sans-serif" : "10px sans-serif",
      fillColor: Cesium.Color.fromCssColorString(isCountry ? "#e4ece7" : "#cbd5d2").withAlpha(isCountry ? 0.84 : 0.74),
      outlineColor: Cesium.Color.fromCssColorString("#07100c").withAlpha(0.82),
      outlineWidth: 2,
      style: Cesium.LabelStyle.FILL_AND_OUTLINE,
      horizontalOrigin: Cesium.HorizontalOrigin.CENTER,
      verticalOrigin: Cesium.VerticalOrigin.CENTER,
      disableDepthTestDistance: 0,
      show: false,
    },
  });
  labels.push({
    entity: label,
    text,
    kind,
    priority,
    fontSize: isCountry ? 12 : 10,
    minHeight,
    maxHeight,
    visible: false,
  });
}

async function loadGeoJsonDataSource(
  Cesium: typeof import("cesium"),
  url: string,
  options: CesiumTypes.GeoJsonDataSource.LoadOptions,
): Promise<CesiumTypes.GeoJsonDataSource> {
  return Cesium.GeoJsonDataSource.load(await loadNaturalEarthData(url), options);
}

function createObservationPalette(Cesium: typeof import("cesium")): ObservationPalette {
  const modis = Cesium.Color.fromCssColorString("#ffad4e");
  const viirs = Cesium.Color.fromCssColorString("#56cfe1");
  const other = Cesium.Color.fromCssColorString("#cbd5d2");
  return {
    modis,
    viirs,
    other,
    modisAggregate: modis.withAlpha(0.62),
    viirsAggregate: viirs.withAlpha(0.62),
    otherAggregate: other.withAlpha(0.62),
    aggregateOutline: Cesium.Color.fromCssColorString("#edf2ef").withAlpha(0.48),
    selected: Cesium.Color.fromCssColorString("#fff4d6"),
    individualOutline: Cesium.Color.fromCssColorString("#111713"),
  };
}

function setObservationStyle(
  point: CesiumTypes.PointPrimitive,
  palette: ObservationPalette,
  observation: FireObservation,
  selected: boolean,
): void {
  const sensorColor = observation.source === "MODIS"
    ? palette.modis
    : observation.source === "VIIRS"
      ? palette.viirs
      : palette.other;
  const aggregateColor = observation.source === "MODIS"
    ? palette.modisAggregate
    : observation.source === "VIIRS"
      ? palette.viirsAggregate
      : palette.otherAggregate;
  point.pixelSize = selected ? 11 : observation.is_aggregate ? 4 : 7;
  point.color = selected
    ? palette.selected
    : observation.is_aggregate
      ? aggregateColor
      : sensorColor;
  point.outlineColor = selected ? sensorColor : observation.is_aggregate ? palette.aggregateOutline : palette.individualOutline;
  point.outlineWidth = selected || observation.is_aggregate ? 2 : 1;
}

export interface ObservationLoadState {
  observations: FireObservation[];
  status: "loading" | "ready" | "empty" | "error";
  mode: "points" | "grid";
  hasMore: boolean;
  error: string | null;
}

function updateObservationPoint(
  collection: CesiumTypes.PointPrimitiveCollection,
  Cesium: typeof import("cesium"),
  palette: ObservationPalette,
  observation: FireObservation,
  index: number,
  pointByIndex: Map<number, CesiumTypes.PointPrimitive>,
  selected: boolean,
): void {
  if (!Number.isFinite(observation.latitude) || !Number.isFinite(observation.longitude)) return;
  const position = Cesium.Cartesian3.fromDegrees(observation.longitude, observation.latitude);
  let point = pointByIndex.get(index);
  if (point) {
    point.position = position;
    point.id = { observationIndex: index };
  } else {
    point = collection.add({
      position,
      pixelSize: 6,
      color: Cesium.Color.WHITE,
      outlineColor: Cesium.Color.BLACK,
      outlineWidth: 1,
      disableDepthTestDistance: 0,
      id: { observationIndex: index },
    });
    pointByIndex.set(index, point);
  }
  setObservationStyle(point, palette, observation, selected);
}

function replaceObservationPoints(
  viewer: CesiumTypes.Viewer,
  Cesium: typeof import("cesium"),
  palette: ObservationPalette,
  observations: FireObservation[],
  collection: CesiumTypes.PointPrimitiveCollection,
  pointByIndex: Map<number, CesiumTypes.PointPrimitive>,
  selectedIndex: number | null,
): void {
  const visibleCount = Math.min(observations.length, MAX_VISIBLE_OBSERVATIONS);
  for (const [index, point] of pointByIndex) {
    const observation = observations[index];
    if (index >= visibleCount || !observation || !Number.isFinite(observation.latitude) || !Number.isFinite(observation.longitude)) {
      collection.remove(point);
      pointByIndex.delete(index);
    }
  }
  for (let index = 0; index < visibleCount; index += 1) {
    const observation = observations[index];
    if (Number.isFinite(observation.latitude) && Number.isFinite(observation.longitude)) {
      updateObservationPoint(collection, Cesium, palette, observation, index, pointByIndex, index === selectedIndex);
    }
  }
  viewer.scene.requestRender();
}

function appendObservationPoints(
  viewer: CesiumTypes.Viewer,
  Cesium: typeof import("cesium"),
  palette: ObservationPalette,
  observations: FireObservation[],
  startIndex: number,
  collection: CesiumTypes.PointPrimitiveCollection,
  pointByIndex: Map<number, CesiumTypes.PointPrimitive>,
  selectedIndex: number | null,
): void {
  for (let index = startIndex; index < Math.min(observations.length, MAX_VISIBLE_OBSERVATIONS); index += 1) {
    updateObservationPoint(collection, Cesium, palette, observations[index], index, pointByIndex, index === selectedIndex);
  }
  viewer.scene.requestRender();
}

interface GlobeMapProps {
  settings: MapSettings;
  focus: FocusRequest;
  panelOpen: boolean;
  date: string;
  hour: number;
  sensor: SensorFilter;
  onObservationDataChange: (state: ObservationLoadState) => void;
  onViewportBoundsChange: (bounds: GeographicBounds) => void;
  onProjectionChange: (projection: ProjectionMode) => void;
  onResetView: () => void;
  onFocusStudy: () => void;
}

function formatAttribute(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function observationAttributes(observation: FireObservation): [string, unknown][] {
  const knownFields: [string, unknown][] = [
    [observation.is_aggregate ? "Grid center latitude" : "Latitude", observation.latitude],
    [observation.is_aggregate ? "Grid center longitude" : "Longitude", observation.longitude],
    ["Acquisition date", observation.acq_date],
    ["Acquisition time", observation.acq_time],
    ["Satellite / sensor", observation.satellite || observation.source],
    ["Confidence", observation.confidence],
    ["FRP (MW)", observation.frp],
    ["Brightness (K)", observation.brightness],
  ];
  const knownKeys = new Set([
    "latitude", "longitude", "acq_date", "acq_time", "satellite",
    "source", "confidence", "frp", "brightness",
  ]);
  const otherFields = Object.entries(observation)
    .filter(([key, value]) => !knownKeys.has(key) && value !== undefined)
    .map(([key, value]) => [key.replaceAll("_", " "), value] as [string, unknown]);
  return [...knownFields, ...otherFields];
}

export default function GlobeMap({
  settings,
  focus,
  panelOpen,
  date,
  hour,
  sensor,
  onObservationDataChange,
  onViewportBoundsChange,
  onProjectionChange,
  onResetView,
  onFocusStudy,
}: GlobeMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const viewerRef = useRef<CesiumTypes.Viewer | null>(null);
  const cesiumRef = useRef<typeof import("cesium") | null>(null);
  const dailyImageryLayerRef = useRef<CesiumTypes.ImageryLayer | null>(null);
  const observationPointsRef = useRef<CesiumTypes.PointPrimitiveCollection | null>(null);
  const observationPaletteRef = useRef<ObservationPalette | null>(null);
  const observationsRef = useRef<FireObservation[]>([]);
  const observationPointsByIndexRef = useRef(new Map<number, CesiumTypes.PointPrimitive>());
  const geographicLabelsRef = useRef<GeographicLabel[]>([]);
  const geographicLabelSourceRef = useRef<CesiumTypes.CustomDataSource | null>(null);
  const stateBoundariesRef = useRef<CesiumTypes.GeoJsonDataSource | null>(null);
  const projectionRef = useRef(settings.projection);
  const selectedIndexRef = useRef<number | null>(null);
  const requestRef = useRef<AbortController | null>(null);
  const activeViewportKeyRef = useRef<string | null>(null);
  const loadedViewportRef = useRef<ViewportObservationState | null>(null);
  const observationLoadStateRef = useRef<ObservationLoadState>({
    observations: [],
    status: "loading",
    mode: "grid",
    hasMore: false,
    error: null,
  });
  const loadingMoreRef = useRef(false);
  const refreshViewportRef = useRef<() => void>(() => undefined);
  const refreshGeographicContextRef = useRef<() => void>(() => undefined);
  const loadMoreRef = useRef<() => void>(() => undefined);
  const dailyImageryUpdateRef = useRef<(selectedDate: string) => void>(() => undefined);
  const onObservationDataChangeRef = useRef(onObservationDataChange);
  const onViewportBoundsChangeRef = useRef(onViewportBoundsChange);
  const queryRef = useRef({ date, sensor });
  const pointQueryRef = useRef<{ date: string; sensor: SensorFilter; bounds: GeographicBounds; offsets: number[] } | null>(null);
  const [selectedObservation, setSelectedObservation] = useState<FireObservation | null>(null);
  const [canLoadMore, setCanLoadMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  projectionRef.current = settings.projection;
  onObservationDataChangeRef.current = onObservationDataChange;
  onViewportBoundsChangeRef.current = onViewportBoundsChange;
  queryRef.current = { date, sensor };
  const [loadError, setLoadError] = useState<string | null>(null);
  const [imageryError, setImageryError] = useState(false);
  const [geographyError, setGeographyError] = useState(false);

  const publishObservationState = (state: ObservationLoadState) => {
    if (observationLoadStateRef.current === state) return;
    observationLoadStateRef.current = state;
    onObservationDataChangeRef.current(state);
  };

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let active = true;
    let viewer: CesiumTypes.Viewer | null = null;
    let resizeObserver: ResizeObserver | null = null;
    let removeMoveEnd: (() => void) | null = null;
    let refreshTimeout = 0;
    let geographyRefreshTimeout = 0;

    const initialize = async () => {
      const initializationStart = startPerformanceStage();
      try {
        const Cesium = await import("cesium");
        if (!active || !containerRef.current) return;
        cesiumRef.current = Cesium;

        viewer = new Cesium.Viewer(containerRef.current, {
          animation: false,
          baseLayer: false,
          baseLayerPicker: false,
          fullscreenButton: false,
          geocoder: false,
          homeButton: false,
          infoBox: false,
          navigationHelpButton: false,
          sceneModePicker: false,
          selectionIndicator: false,
          timeline: false,
          shouldAnimate: false,
          requestRenderMode: true,
          maximumRenderTimeChange: Number.POSITIVE_INFINITY,
        });
        viewerRef.current = viewer;
        logPerformanceStage("viewer initialization", initializationStart);
        const observationPalette = createObservationPalette(Cesium);
        const observationPoints = viewer.scene.primitives.add(new Cesium.PointPrimitiveCollection());
        observationPaletteRef.current = observationPalette;
        observationPointsRef.current = observationPoints;
        const geographicLabelSource = new Cesium.CustomDataSource("Natural Earth labels");
        geographicLabelSourceRef.current = geographicLabelSource;
        void viewer.dataSources.add(geographicLabelSource);
        const geographicLabels = geographicLabelsRef.current;
        const reportGeographyError = (error: unknown) => {
          if (!active) return;
          console.error("Unable to load Natural Earth geographic context.", error);
          setGeographyError(true);
        };
        let lastGeographicViewKey = "";
        let geographyStarted = false;
        let countriesLoading: Promise<void> | null = null;
        let statesLoading: Promise<void> | null = null;
        let citiesLoading: Promise<void> | null = null;
        const scheduleGeographicRefresh = () => {
          window.clearTimeout(geographyRefreshTimeout);
          geographyRefreshTimeout = window.setTimeout(() => refreshGeographicContextRef.current(), 200);
        };

        const countryBoundaryOptions: CesiumTypes.GeoJsonDataSource.LoadOptions = {
          stroke: Cesium.Color.fromCssColorString("#d5e0da").withAlpha(0.24),
          strokeWidth: 0.8,
          clampToGround: true,
        };
        const stateBoundaryOptions: CesiumTypes.GeoJsonDataSource.LoadOptions = {
          stroke: Cesium.Color.fromCssColorString("#aebbb4").withAlpha(0.16),
          strokeWidth: 0.6,
          clampToGround: true,
        };

        const ensureCountries = () => {
          if (countriesLoading) return countriesLoading;
          const geographyStart = startPerformanceStage();
          countriesLoading = Promise.all([
            loadNaturalEarthProperties(COUNTRY_DATA_URL),
            loadGeoJsonDataSource(Cesium, COUNTRY_BOUNDARY_DATA_URL, countryBoundaryOptions),
          ])
            .then(async ([labels, boundaries]) => {
              if (!active || viewer!.isDestroyed()) return;
              await viewer!.dataSources.add(boundaries);
              for (const properties of labels) {
                const labelRank = Number(properties?.LABELRANK);
                addGeographicLabel(
                  geographicLabelSource,
                  Cesium,
                  geographicLabels,
                  String(properties.NAME_EN ?? properties.NAME ?? properties.ADMIN ?? ""),
                  Number(properties?.LABEL_X),
                  Number(properties?.LABEL_Y),
                  "country",
                  1_000_000,
                  Number.POSITIVE_INFINITY,
                  Number.isFinite(labelRank) ? labelRank : 10,
                );
              }
              logPerformanceStage("country boundaries and labels", geographyStart);
              lastGeographicViewKey = "";
              scheduleGeographicRefresh();
            })
            .catch(reportGeographyError);
          return countriesLoading;
        };

        const ensureStates = () => {
          if (stateBoundariesRef.current || statesLoading) return statesLoading ?? Promise.resolve();
          const geographyStart = startPerformanceStage();
          statesLoading = Promise.all([
            loadNaturalEarthProperties(STATE_DATA_URL),
            loadGeoJsonDataSource(Cesium, STATE_BOUNDARY_DATA_URL, stateBoundaryOptions),
          ])
            .then(async ([labels, boundaries]) => {
              if (!active || viewer!.isDestroyed()) return;
              await viewer!.dataSources.add(boundaries);
              stateBoundariesRef.current = boundaries;
              for (const properties of labels) {
                const labelRank = Number(properties?.labelrank);
                if (Number.isFinite(labelRank) && labelRank > 4) continue;
                addGeographicLabel(
                  geographicLabelSource,
                  Cesium,
                  geographicLabels,
                  String(properties.name_en ?? properties.name ?? properties.name_local ?? ""),
                  Number(properties?.longitude),
                  Number(properties?.latitude),
                  "region",
                  250_000,
                  5_000_000,
                  Number.isFinite(labelRank) ? labelRank : 10,
                );
              }
              logPerformanceStage("regional boundaries and labels", geographyStart);
              lastGeographicViewKey = "";
              scheduleGeographicRefresh();
            })
            .catch(reportGeographyError);
          return statesLoading;
        };

        const ensureCities = () => {
          if (citiesLoading) return citiesLoading;
          const geographyStart = startPerformanceStage();
          citiesLoading = loadNaturalEarthProperties(CITY_DATA_URL)
            .then((places) => {
              if (!active || viewer!.isDestroyed()) return;
              for (const properties of places) {
                const rank = Number(properties?.SCALERANK);
                const minZoom = Number(properties?.MIN_ZOOM);
                if ((Number.isFinite(rank) && rank > 8) || (Number.isFinite(minZoom) && minZoom > 8)) continue;
                addGeographicLabel(
                  geographicLabelSource,
                  Cesium,
                  geographicLabels,
                  String(properties.NAME_EN ?? properties.NAME ?? ""),
                  Number(properties?.LONGITUDE),
                  Number(properties?.LATITUDE),
                  "city",
                  0,
                  1_500_000,
                  Number.isFinite(rank) ? rank : 10,
                );
              }
              logPerformanceStage("city labels", geographyStart);
              lastGeographicViewKey = "";
              scheduleGeographicRefresh();
            })
            .catch(reportGeographyError);
          return citiesLoading;
        };

        const startGeographicLoading = () => {
          if (geographyStarted) return;
          geographyStarted = true;
          window.setTimeout(() => {
            if (active) void ensureCountries();
          }, 0);
        };

        const refreshGeographicContext = () => {
          if (!viewer || viewer.isDestroyed()) return;
          const height = viewer.camera.positionCartographic.height;
          const rectangle = viewer.camera.computeViewRectangle(viewer.scene.globe.ellipsoid);
          const time = Cesium.JulianDate.now();
          const scene = viewer.scene;
          const roundedDegrees = (value: number) => Math.round(Cesium.Math.toDegrees(value) * 2) / 2;
          const regionKey = rectangle
            ? [
                roundedDegrees(rectangle.west),
                roundedDegrees(rectangle.south),
                roundedDegrees(rectangle.east),
                roundedDegrees(rectangle.north),
              ].join(",")
            : "all";
          const zoomKey = Math.round(Math.log2(Math.max(height, 1)) * 4);
          const labelTier = height > 6_000_000 ? 0 : height > 1_500_000 ? 1 : height > 1_000_000 ? 2 : height > 250_000 ? 3 : 4;
          const viewKey = `${scene.mode}:${zoomKey}:${labelTier}:${regionKey}:${scene.canvas.clientWidth}x${scene.canvas.clientHeight}`;
          if (viewKey === lastGeographicViewKey) return;
          lastGeographicViewKey = viewKey;
          const labelRefreshStart = startPerformanceStage();
          const is3d = scene.mode === Cesium.SceneMode.SCENE3D;
          const cameraToPoint = new Cesium.Cartesian3();
          const surfaceNormal = new Cesium.Cartesian3();
          const cellSize = height > 5_000_000 ? 60 : height > 2_000_000 ? 50 : 38;
          const width = scene.canvas.clientWidth;
          const heightInPixels = scene.canvas.clientHeight;
          const candidates: {
            label: GeographicLabel;
            left: number;
            top: number;
            right: number;
            bottom: number;
          }[] = [];

          for (const item of geographicLabels) {
            if (height < item.minHeight || height > item.maxHeight) continue;
            const position = item.entity.position?.getValue(time);
            if (!position) continue;
            const cartographic = Cesium.Cartographic.fromCartesian(position);
            if (rectangle && !Cesium.Rectangle.contains(rectangle, cartographic)) continue;
            if (is3d) {
              viewer.scene.globe.ellipsoid.geodeticSurfaceNormal(position, surfaceNormal);
              Cesium.Cartesian3.subtract(viewer.camera.positionWC, position, cameraToPoint);
              if (Cesium.Cartesian3.dot(surfaceNormal, cameraToPoint) <= 0) continue;
            }
            const screenPosition = Cesium.SceneTransforms.worldToWindowCoordinates(scene, position);
            if (!screenPosition) continue;
            const labelWidth = Math.max(item.fontSize * 2, item.text.length * item.fontSize * 0.58);
            const labelHeight = item.fontSize * 1.4;
            const left = screenPosition.x - labelWidth / 2;
            const top = screenPosition.y - labelHeight / 2;
            const right = screenPosition.x + labelWidth / 2;
            const bottom = screenPosition.y + labelHeight / 2;
            if (right < 0 || bottom < 0 || left > width || top > heightInPixels) continue;
            candidates.push({ label: item, left, top, right, bottom });
          }

          candidates.sort((a, b) => {
            const kindOrder = { country: 0, region: 1, city: 2 };
            return kindOrder[a.label.kind] - kindOrder[b.label.kind] || a.label.priority - b.label.priority;
          });
          const occupiedCells = new Set<string>();
          const visibleLabels = new Set<GeographicLabel>();
          for (const candidate of candidates) {
            const leftCell = Math.floor(candidate.left / cellSize);
            const rightCell = Math.floor(candidate.right / cellSize);
            const topCell = Math.floor(candidate.top / cellSize);
            const bottomCell = Math.floor(candidate.bottom / cellSize);
            let overlaps = false;
            for (let row = topCell; row <= bottomCell && !overlaps; row += 1) {
              for (let column = leftCell; column <= rightCell; column += 1) {
                if (occupiedCells.has(`${row}:${column}`)) {
                  overlaps = true;
                  break;
                }
              }
            }
            if (overlaps) continue;
            visibleLabels.add(candidate.label);
            for (let row = topCell; row <= bottomCell; row += 1) {
              for (let column = leftCell; column <= rightCell; column += 1) {
                occupiedCells.add(`${row}:${column}`);
              }
            }
          }

          for (const item of geographicLabels) {
            const visible = visibleLabels.has(item);
            if (item.entity.label && item.visible !== visible) {
              item.entity.label.show = new Cesium.ConstantProperty(visible);
              item.visible = visible;
            }
          }
          if (stateBoundariesRef.current) stateBoundariesRef.current.show = height <= 6_000_000;
          if (height <= 6_000_000) void ensureStates();
          if (height <= 1_500_000) void ensureCities();
          logPerformanceStage("geographic label refresh", labelRefreshStart);
          viewer.scene.requestRender();
        };
        refreshGeographicContextRef.current = refreshGeographicContext;

        viewer.scene.globe.baseColor = Cesium.Color.fromCssColorString("#07100c");
        viewer.scene.globe.enableLighting = true;
        viewer.scene.globe.showGroundAtmosphere = true;
        if (viewer.scene.skyBox) viewer.scene.skyBox.show = true;
        if (viewer.scene.skyAtmosphere) viewer.scene.skyAtmosphere.show = true;
        viewer.scene.backgroundColor = Cesium.Color.fromCssColorString("#030605");
        viewer.clock.shouldAnimate = false;
        viewer.clock.currentTime = Cesium.JulianDate.fromDate(new Date(`${date}T${String(hour).padStart(2, "0")}:00:00Z`));
        viewer.scene.screenSpaceCameraController.enableTilt = true;
        viewer.scene.screenSpaceCameraController.enableLook = true;
        if (projectionRef.current === "mercator") viewer.scene.morphTo2D(0);

        const imageryProvider = new Cesium.UrlTemplateImageryProvider({
          url: "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_NextGeneration/default/2020-07-01/GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpg",
          credit: "NASA Global Imagery Browse Services (GIBS) · Blue Marble Next Generation",
          maximumLevel: 8,
        });
        const imagery = viewer.imageryLayers.addImageryProvider(
          imageryProvider,
        );
        imagery.brightness = 0.94;
        imagery.saturation = 0.9;
        imagery.contrast = 1.08;

        const updateDailyImagery = (selectedDate: string) => {
          if (!viewer || viewer.isDestroyed()) return;
          if (dailyImageryLayerRef.current) {
            viewer.imageryLayers.remove(dailyImageryLayerRef.current, true);
            dailyImageryLayerRef.current = null;
          }
          setImageryError(false);
          const dailyProvider = new Cesium.UrlTemplateImageryProvider({
            url: `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/MODIS_Terra_CorrectedReflectance_TrueColor/default/${selectedDate}/GoogleMapsCompatible_Level9/{z}/{y}/{x}.jpg`,
            credit: "NASA GIBS · MODIS Terra Corrected Reflectance (True Color)",
            maximumLevel: 9,
          });
          dailyProvider.errorEvent.addEventListener((error) => {
            if (active && error.timesRetried >= 2) setImageryError(true);
          });
          const layer = viewer.imageryLayers.addImageryProvider(dailyProvider);
          layer.alpha = 0.38;
          layer.brightness = 1.06;
          layer.saturation = 0.94;
          dailyImageryLayerRef.current = layer;
        };
        updateDailyImagery(queryRef.current.date);
        dailyImageryUpdateRef.current = updateDailyImagery;

        const start = REGION_VIEWS[DEFAULT_REGION];
        viewer.camera.setView({
          destination: Cesium.Cartesian3.fromDegrees(start.center[0], start.center[1], 8_000_000 / start.zoom),
        });
        imageryProvider.errorEvent.addEventListener((error) => {
          if (active && error.timesRetried >= 2) {
            setImageryError(true);
          }
        });

        viewer.screenSpaceEventHandler.setInputAction(
          (movement: CesiumTypes.ScreenSpaceEventHandler.PositionedEvent) => {
            const picked = viewer?.scene.pick(movement.position);
            const pickedId = picked?.id as { observationIndex?: unknown } | undefined;
            const index = pickedId?.observationIndex;
            const previousIndex = selectedIndexRef.current;
            const nextIndex = typeof index === "number" && observationPointsByIndexRef.current.has(index) ? index : null;
            if (previousIndex !== nextIndex) {
              const previousPoint = previousIndex === null ? undefined : observationPointsByIndexRef.current.get(previousIndex);
              const previousObservation = previousIndex === null ? undefined : observationsRef.current[previousIndex];
              const palette = observationPaletteRef.current;
              if (previousPoint && previousObservation && palette) {
                setObservationStyle(previousPoint, palette, previousObservation, false);
              }

              selectedIndexRef.current = nextIndex;
              const nextPoint = nextIndex === null ? undefined : observationPointsByIndexRef.current.get(nextIndex);
              const nextObservation = nextIndex === null ? undefined : observationsRef.current[nextIndex];
              if (nextPoint && nextObservation && palette) setObservationStyle(nextPoint, palette, nextObservation, true);
              setSelectedObservation(nextObservation ?? null);
              viewer?.scene.requestRender();
            }
          },
          Cesium.ScreenSpaceEventType.LEFT_CLICK,
        );

        const loadViewport = async () => {
          if (!viewer || viewer.isDestroyed()) return;
          const query = queryRef.current;
          const rectangle = viewer.camera.computeViewRectangle(viewer.scene.globe.ellipsoid);
          const bounds: GeographicBounds = rectangle
            ? {
                west: Cesium.Math.toDegrees(rectangle.west),
                south: Math.max(-86, Cesium.Math.toDegrees(rectangle.south)),
                east: Cesium.Math.toDegrees(rectangle.east),
                north: Math.min(86, Cesium.Math.toDegrees(rectangle.north)),
              }
            : { west: -180, south: -86, east: 180, north: 86 };
          if (bounds.north <= bounds.south) {
            bounds.south = -86;
            bounds.north = 86;
          }
          onViewportBoundsChangeRef.current(bounds);
          const mode = viewer.camera.positionCartographic.height > GRID_ZOOM_THRESHOLD_METERS ? "grid" : "points";
          const cellSize = Math.max(
            1000,
            Math.min(100_000, Math.round(viewer.camera.positionCartographic.height / 80 / 1000) * 1000),
          );
          const key = [
            query.date,
            query.sensor,
            mode,
            mode === "grid" ? cellSize : "",
            bounds.west,
            bounds.south,
            bounds.east,
            bounds.north,
          ].join(":");
          if (activeViewportKeyRef.current === key) return;
          if (loadedViewportRef.current?.key === key) {
            requestRef.current?.abort();
            activeViewportKeyRef.current = null;
            observationPoints.show = true;
            viewer.scene.requestRender();
            pointQueryRef.current = loadedViewportRef.current.pointQuery;
            setCanLoadMore(loadedViewportRef.current.state.hasMore);
            publishObservationState(loadedViewportRef.current.state);
            return;
          }

          requestRef.current?.abort();
          const controller = new AbortController();
          requestRef.current = controller;
          activeViewportKeyRef.current = key;
          pointQueryRef.current = null;
          setCanLoadMore(false);
          observationPoints.show = false;
          loadingMoreRef.current = false;
          setLoadingMore(false);
          const previousIndex = selectedIndexRef.current;
          const previousPoint = previousIndex === null ? undefined : observationPointsByIndexRef.current.get(previousIndex);
          const previousObservation = previousIndex === null ? undefined : observationsRef.current[previousIndex];
          const palette = observationPaletteRef.current;
          if (previousPoint && previousObservation && palette) {
            setObservationStyle(previousPoint, palette, previousObservation, false);
          }
          selectedIndexRef.current = null;
          if (previousIndex !== null) setSelectedObservation(null);
          publishObservationState({
            observations: [],
            status: "loading",
            mode,
            hasMore: false,
            error: null,
          });
          const requestStart = startPerformanceStage();
          try {
            let loaded: FireObservation[];
            let hasMore = false;
            let nextOffsets: number[] = [];
            if (mode === "grid") {
              const gridRequest = fetchSpatialGrid(query.date, query.date, query.sensor, bounds, cellSize, controller.signal);
              startGeographicLoading();
              const result = await gridRequest;
              logPerformanceStage("spatial grid request", requestStart);
              const conversionStart = startPerformanceStage();
              loaded = spatialCellsToObservations(result.cells, query.sensor, query.date, query.date);
              logPerformanceStage("spatial grid conversion", conversionStart);
            } else {
              const observationsRequest = fetchFireObservations(
                query.date,
                query.date,
                query.sensor,
                bounds,
                controller.signal,
              );
              startGeographicLoading();
              const result = await observationsRequest;
              logPerformanceStage("point observation request", requestStart);
              loaded = result.items;
              hasMore = result.hasMore;
              nextOffsets = result.nextOffsets;
            }
            if (!active || controller.signal.aborted) return;
            pointQueryRef.current = mode === "points" ? { ...query, bounds, offsets: nextOffsets } : null;
            observationsRef.current = loaded;
            selectedIndexRef.current = null;
            setSelectedObservation(null);
            const renderStart = startPerformanceStage();
            observationPoints.show = true;
            replaceObservationPoints(
              viewer,
              Cesium,
              observationPalette,
              loaded,
              observationPoints,
              observationPointsByIndexRef.current,
              null,
            );
            logPerformanceStage(`rendered ${loaded.length} observations`, renderStart);
            setCanLoadMore(mode === "points" && hasMore);
            const state: ObservationLoadState = {
              observations: loaded,
              status: loaded.length > 0 ? "ready" : "empty",
              mode,
              hasMore,
              error: null,
            };
            loadedViewportRef.current = {
              key,
              state,
              pointQuery: mode === "points" ? { ...query, bounds, offsets: nextOffsets } : null,
            };
            activeViewportKeyRef.current = null;
            publishObservationState(state);
          } catch (error) {
            if (!active || controller.signal.aborted) return;
            const message = error instanceof Error ? error.message : "Observation query failed";
            startGeographicLoading();
            if (activeViewportKeyRef.current === key) activeViewportKeyRef.current = null;
            observationPoints.show = true;
            viewer.scene.requestRender();
            publishObservationState({
              observations: observationsRef.current,
              status: "error",
              mode,
              hasMore: false,
              error: message,
            });
          }
        };
        refreshViewportRef.current = () => void loadViewport();
        const handleMoveEnd = () => {
          window.clearTimeout(refreshTimeout);
          refreshTimeout = window.setTimeout(() => {
            scheduleGeographicRefresh();
            refreshViewportRef.current();
          }, 250);
        };
        viewer.camera.moveEnd.addEventListener(handleMoveEnd);
        removeMoveEnd = () => viewer?.camera.moveEnd.removeEventListener(handleMoveEnd);

        resizeObserver = new ResizeObserver(() => {
          if (viewer && !viewer.isDestroyed()) {
            viewer.resize();
            viewer.scene.requestRender();
            scheduleGeographicRefresh();
            window.clearTimeout(refreshTimeout);
            refreshTimeout = window.setTimeout(() => refreshViewportRef.current(), 250);
          }
        });
        resizeObserver.observe(container);
        setLoadError(null);
        refreshViewportRef.current();
      } catch (error) {
        if (active) {
          const message = error instanceof Error ? error.message : "The 3D globe could not be initialized.";
          setLoadError(message);
          publishObservationState({
            observations: [],
            status: "error",
            mode: "grid",
            hasMore: false,
            error: message,
          });
        }
      }
    };

    void initialize();

    return () => {
      active = false;
      window.clearTimeout(refreshTimeout);
      window.clearTimeout(geographyRefreshTimeout);
      requestRef.current?.abort();
      resizeObserver?.disconnect();
      removeMoveEnd?.();
      if (viewer && !viewer.isDestroyed()) viewer.destroy();
      dailyImageryLayerRef.current = null;
      geographicLabelSourceRef.current = null;
      geographicLabelsRef.current = [];
      stateBoundariesRef.current = null;
      observationPointsRef.current = null;
      observationPaletteRef.current = null;
      viewerRef.current = null;
      cesiumRef.current = null;
    };
  // The viewer is initialized once; date and sensor updates use the current refresh callback.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    refreshViewportRef.current();
  }, [date, sensor]);

  useEffect(() => {
    dailyImageryUpdateRef.current(date);
  }, [date]);

  useEffect(() => {
    const viewer = viewerRef.current;
    const Cesium = cesiumRef.current;
    if (!viewer || !Cesium || viewer.isDestroyed()) return;
    viewer.clock.currentTime = Cesium.JulianDate.fromDate(new Date(`${date}T${String(hour).padStart(2, "0")}:00:00Z`));
    viewer.scene.requestRender();
  }, [date, hour]);

  loadMoreRef.current = () => {
    const query = pointQueryRef.current;
    const viewer = viewerRef.current;
    const Cesium = cesiumRef.current;
    const existing = observationsRef.current;
    if (!query || !viewer || !Cesium || viewer.isDestroyed() || existing.length >= MAX_POINT_OBSERVATIONS || loadingMoreRef.current) return;

    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    loadingMoreRef.current = true;
    setLoadingMore(true);
    const requestStart = startPerformanceStage();
    void fetchFireObservations(
      query.date,
      query.date,
      query.sensor,
      query.bounds,
      controller.signal,
      query.offsets,
      Math.min(1000, MAX_POINT_OBSERVATIONS - existing.length),
    ).then((result) => {
      if (controller.signal.aborted || viewer.isDestroyed() || requestRef.current !== controller) return;
      logPerformanceStage("next observation page", requestStart);
      const loaded = [...existing, ...result.items];
      pointQueryRef.current = { ...query, offsets: result.nextOffsets };
      observationsRef.current = loaded;
      setCanLoadMore(result.hasMore);
      const points = observationPointsRef.current;
      const palette = observationPaletteRef.current;
      if (!points || !palette) throw new Error("Observation point renderer is unavailable.");
      appendObservationPoints(
        viewer,
        Cesium,
        palette,
        loaded,
        existing.length,
        points,
        observationPointsByIndexRef.current,
        selectedIndexRef.current,
      );
      const state: ObservationLoadState = {
        observations: loaded,
        status: loaded.length > 0 ? "ready" : "empty",
        mode: "points",
        hasMore: result.hasMore,
        error: null,
      };
      if (loadedViewportRef.current) {
        loadedViewportRef.current.state = state;
        loadedViewportRef.current.pointQuery = { ...query, offsets: result.nextOffsets };
      }
      publishObservationState(state);
    }).catch((error: unknown) => {
      if (controller.signal.aborted || viewer.isDestroyed() || requestRef.current !== controller) return;
      const message = error instanceof Error ? error.message : "Observation page request failed";
      publishObservationState({
        observations: existing,
        status: "error",
        mode: "points",
        hasMore: true,
        error: message,
      });
    }).finally(() => {
      if (requestRef.current === controller) {
        loadingMoreRef.current = false;
        setLoadingMore(false);
      }
    });
  };

  useEffect(() => {
    const viewer = viewerRef.current;
    if (!viewer || viewer.isDestroyed() || focus.seq === 0) return;
    const view = REGION_VIEWS[focus.region];
    void import("cesium").then((Cesium) => {
      if (viewer.isDestroyed()) return;
      viewer.camera.flyTo({
        destination: focus.destination
          ? Cesium.Cartesian3.fromDegrees(
              focus.destination.longitude,
              focus.destination.latitude,
              focus.destination.altitude,
            )
          : Cesium.Cartesian3.fromDegrees(view.center[0], view.center[1], 8_000_000 / view.zoom),
        duration: 1.2,
      });
    });
  }, [focus]);

  useEffect(() => {
    const viewer = viewerRef.current;
    if (!viewer || viewer.isDestroyed()) return;
    if (settings.projection === "mercator") viewer.scene.morphTo2D(0.7);
    else viewer.scene.morphTo3D(0.7);
  }, [settings.projection]);

  const is3d = settings.projection === "globe";

  return (
    <>
      <div ref={containerRef} className="globe-canvas cesium-globe" data-testid="globe-map" />
      {loadError && (
        <div className="globe-load-error" role="alert">
          <strong>3D globe unavailable</strong>
          <span>{loadError}</span>
        </div>
      )}
      {imageryError && (
        <div className="globe-imagery-note" role="status">
          NASA GIBS tile request failed · available base imagery, lighting and stars remain active
        </div>
      )}
      {geographyError && (
        <div className="globe-imagery-note" role="status">
          Natural Earth geographic labels and boundaries could not be loaded
        </div>
      )}
      {canLoadMore && (
        <button
          className="point-load-more"
          type="button"
          disabled={loadingMore || observationsRef.current.length >= MAX_POINT_OBSERVATIONS}
          onClick={() => loadMoreRef.current()}
        >
          {loadingMore
            ? "Loading observations…"
            : observationsRef.current.length >= MAX_POINT_OBSERVATIONS
              ? "5,000 point limit · zoom in"
              : "Load next observation page"}
        </button>
      )}
      {selectedObservation && (
        <aside className="observation-detail" aria-label="Fire observation details" data-testid="observation-detail">
          <div className="observation-detail-head">
            <div>
              <span className="section-label">Satellite detection</span>
              <strong>Observation details</strong>
            </div>
            <button className="icon-btn sm" aria-label="Close observation details" onClick={() => {
              const selectedIndex = selectedIndexRef.current;
              const viewer = viewerRef.current;
              const point = selectedIndex === null ? undefined : observationPointsByIndexRef.current.get(selectedIndex);
              const observation = selectedIndex === null ? undefined : observationsRef.current[selectedIndex];
              const palette = observationPaletteRef.current;
              if (point && observation && palette) setObservationStyle(point, palette, observation, false);
              selectedIndexRef.current = null;
              setSelectedObservation(null);
              if (viewer && !viewer.isDestroyed()) viewer.scene.requestRender();
            }}>
              <X size={15} />
            </button>
          </div>
          <dl>
            {observationAttributes(selectedObservation).map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd className="mono">{formatAttribute(value)}</dd>
              </div>
            ))}
          </dl>
        </aside>
      )}
      <div className="map-tools" role="toolbar" aria-label="Globe controls" data-testid="map-controls">
        <div className="tool-group">
          <button className={`tool-btn text ${is3d ? "on" : ""}`} aria-label="3D globe" data-testid="map-projection-3d" onClick={() => onProjectionChange("globe")}>3D</button>
          <button className={`tool-btn text ${!is3d ? "on" : ""}`} aria-label="2D map" data-testid="map-projection-2d" onClick={() => onProjectionChange("mercator")}>2D</button>
        </div>
        <div className="tool-group">
          <button className="tool-btn" aria-label="Zoom in" title="Zoom in" data-testid="map-zoom-in" onClick={() => viewerRef.current?.camera.zoomIn(1_000_000)}>
            <Plus size={15} />
          </button>
          <button className="tool-btn" aria-label="Zoom out" title="Zoom out" data-testid="map-zoom-out" onClick={() => viewerRef.current?.camera.zoomOut(1_000_000)}>
            <Minus size={15} />
          </button>
        </div>
        <div className="tool-group">
          <button className="tool-btn" aria-label="Reset view" title="Reset to default view" data-testid="map-reset-view" onClick={onResetView}>
            <RotateCcw size={14} />
          </button>
          <button className="tool-btn" aria-label="Focus study region" title="Focus study region" data-testid="map-focus-study" onClick={onFocusStudy}>
            <Crosshair size={14} />
          </button>
        </div>
      </div>
      <div className={`globe-attribution ${panelOpen ? "panel-visible" : ""}`}>
        NASA GIBS Blue Marble · daily MODIS Terra true color · Natural Earth geographic data
      </div>
    </>
  );
}
