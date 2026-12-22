# FIRETRACE

Sensor-Aware Satellite Fire Intelligence and Historical Analysis Platform.

## Modules
- MODIS and VIIRS data ingestion
- Data quality and standardisation
- Exploratory Terra-Aqua spatial-temporal candidate screening
- Planned: fire episode clustering, sensor harmonisation, and historical anomaly analysis
- Interactive visualisation
- Intelligence Explorer for Natural Earth place search and bounded regional observation analysis

## Intelligence Explorer

The Explorer searches Natural Earth country, region, and populated-place names, or
latitude/longitude coordinates, and navigates the globe to the selected location.
Investigation analytics apply to the current visible map bounding rectangle (not an
administrative boundary polygon) and the selected date range and sensor filters.
Daily or Monday-anchored weekly distributions and an optional previous equal-length
period comparison are calculated server-side by the existing
`GET /api/observations/analytics` endpoint.

Counts represent satellite observations, not confirmed individual fires. Average and
maximum FRP use only records marked valid with finite, non-negative values. Numeric
confidence values on a 0–100 scale are grouped into `<30`, `30–59`, `60–79`, and
`80–100` bins; categorical confidence values remain distinct. The archive's geographic
and daily completeness has not been independently established, and confirmed-fire or
fire-episode ground truth is not available in these analytics.

## Matching status and limits

Terra-Aqua results are candidate observation pairs, not confirmed individual fires. The
current in-memory matcher accepts at most 31 requested calendar days, materializes no
more than 500,000 Terra/Aqua input rows (including its one-day boundary buffers), and
stops before materializing more than 1,000,000 spatial-neighbor pairs. Larger requests
must be narrowed; this bounded pilot is not a full-archive processing architecture.
The row-count preflight is streamed in 8,192-row batches; the input-row cap bounds
materialization, not disk I/O, because date statistics may overlap many Parquet row
groups. Job outputs retain an `.INCOMPLETE` marker until the worker records successful
completion, and output directories are reserved exclusively to prevent overwrites.

Completed job results record the algorithm version and source SHA-256, requested date
range, thresholds, filtering-stage counts, and input-file size/modification time. The
historical Parquet content itself is not hashed, so those file attributes are
provenance metadata rather than a content-level dataset fingerprint. Original
observations and FRP values are preserved; FRP harmonisation, episode inference, and
independent holdout validation are not implemented.

## Development
Frontend: React + TypeScript
Backend: Python + FastAPI
Database: PostgreSQL + PostGIS (planned)
