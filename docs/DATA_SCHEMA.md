# FIRETRACE Data Schema

The processing pipeline will preserve original source fields.

Common fields:
- latitude
- longitude
- acq_date
- acq_time
- satellite
- confidence
- frp
- brightness
- source
- grid_id

Important:
- Preserve original MODIS and VIIRS observations.
- Keep hotspot counts, FRP and burned area separate.
- Do not treat missing detections as proof of no fire.
- Record quality and observation coverage where available.
