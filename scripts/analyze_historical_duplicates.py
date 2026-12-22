
from pathlib import Path
import duckdb
import json
import time

ROOT = Path(__file__).resolve().parents[1]

PARQUET = ROOT / "datasets" / "processed" / "fire_observations_historical_2006_2025.parquet"
OUTPUT = ROOT / "datasets" / "processed" / "diagnostics" / "historical_duplicate_report.json"
TEMP = ROOT / ".tmp" / "duckdb_duplicates"

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
TEMP.mkdir(parents=True, exist_ok=True)

if not PARQUET.exists():
    raise FileNotFoundError(PARQUET)

con = duckdb.connect()
con.execute("SET memory_limit = '8GB'")
con.execute("SET threads = 4")
con.execute(f"SET temp_directory = '{TEMP.as_posix()}'")
con.execute("SET max_temp_directory_size = '45GB'")

source = PARQUET.as_posix().replace("'", "''")

print("FIRETRACE YEAR-BY-YEAR DUPLICATE ANALYSIS")
print("Dataset:", PARQUET)
print("Temporary storage:", TEMP)
print("Original dataset will not be modified.")

results = []
start = time.time()

for year in range(2006, 2026):
    print(f"\nChecking {year}...", flush=True)

    query = f"""
        SELECT
            sensor,
            COUNT(*) AS duplicate_groups,
            SUM(occurrences - 1) AS extra_duplicate_rows
        FROM (
            SELECT
                sensor,
                platform,
                source_file,
                latitude,
                longitude,
                acquisition_date,
                acquisition_time_original,
                acquisition_time_utc,
                COUNT(*) AS occurrences
            FROM read_parquet('{source}')
            WHERE acquisition_date >= DATE '{year}-01-01'
              AND acquisition_date < DATE '{year + 1}-01-01'
            GROUP BY ALL
            HAVING COUNT(*) > 1
        )
        GROUP BY sensor
    """

    rows = con.execute(query).fetchall()

    year_result = {
        "year": year,
        "sensors": {
            sensor: {
                "duplicate_groups": int(groups),
                "extra_duplicate_rows": int(extra)
            }
            for sensor, groups, extra in rows
        }
    }

    results.append(year_result)

    print(year_result, flush=True)

report = {
    "dataset": str(PARQUET),
    "duplicate_definition": (
        "Exact match on sensor, platform, source file, coordinates, "
        "acquisition date, original acquisition time and normalized UTC time."
    ),
    "yearly_results": results,
    "elapsed_seconds": round(time.time() - start, 2)
}

OUTPUT.write_text(json.dumps(report, indent=2))

print("\nANALYSIS COMPLETE")
print("Report:", OUTPUT)
print("Elapsed seconds:", report["elapsed_seconds"])

con.close()
