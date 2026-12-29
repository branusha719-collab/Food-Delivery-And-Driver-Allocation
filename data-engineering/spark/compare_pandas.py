"""Time the same job (spark/tlc_demand.py) in pandas and in Spark, and check they agree.

Takes the same arguments as tlc_demand.py. Each tool reads the file, cleans, groups and writes
Parquet, three times. The median is the fair number: the first run warms things up.
"""
import resource
import shutil
import time
from pathlib import Path
from statistics import median

import pandas as pd
import tlc_demand as tlc

COLUMNS = ["tpep_pickup_datetime", "tpep_dropoff_datetime", "trip_distance", "fare_amount",
           "PULocationID"]
RUNS = 3


def pandas_demand(trips: pd.DataFrame, zones: pd.DataFrame, month: str) -> pd.DataFrame:
    first, after = tlc.month_range(month)
    pickup = trips["tpep_pickup_datetime"]
    minutes = (trips["tpep_dropoff_datetime"].dt.floor("s")
               - pickup.dt.floor("s")).dt.total_seconds() / 60
    good = ((pickup >= first) & (pickup < after)
            & minutes.between(tlc.MIN_MINUTES, tlc.MAX_MINUTES)
            & (trips["trip_distance"] > 0) & (trips["trip_distance"] <= tlc.MAX_MILES)
            & (trips["fare_amount"] > 0)
            & trips["PULocationID"].between(1, tlc.LAST_ZONE))
    kept = pd.DataFrame({"zone_id": trips["PULocationID"], "pickup_hour": pickup.dt.floor("h"),
                         "minutes": minutes})[good]
    result = kept.groupby(["zone_id", "pickup_hour"], as_index=False).agg(
        trips=("minutes", "size"), avg_trip_minutes=("minutes", "mean"))
    names = zones.rename(columns={"LocationID": "zone_id", "Borough": "borough", "Zone": "zone"})
    return result.merge(names[["zone_id", "borough", "zone"]], on="zone_id", how="left")


def run_pandas(args, out: str) -> None:
    result = pandas_demand(pd.read_parquet(args.trips, columns=COLUMNS),
                           pd.read_csv(args.zones), args.month)
    Path(out).mkdir(parents=True, exist_ok=True)
    result.to_parquet(f"{out}/demand.parquet", index=False)


def timed(job) -> list[float]:
    seconds = []
    for _ in range(RUNS):
        start = time.perf_counter()
        job()
        seconds.append(time.perf_counter() - start)
    return seconds


def main():
    args = tlc.arguments(__doc__)
    pandas_out, spark_out = f"{args.out}/pandas", f"{args.out}/spark"
    shutil.rmtree(pandas_out, ignore_errors=True)

    pandas_times = timed(lambda: run_pandas(args, pandas_out))
    pandas_memory = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024    # Linux: KB

    start = time.perf_counter()
    spark = tlc.start_spark("compare-pandas")
    startup = time.perf_counter() - start
    spark_times = timed(lambda: tlc.run(spark, args.trips, args.zones, args.month, spark_out))
    rows = spark.read.parquet(args.trips).count()
    cores = spark.sparkContext.defaultParallelism
    spark.stop()

    keys = ["zone_id", "pickup_hour"]
    a, b = (pd.read_parquet(p).sort_values(keys).reset_index(drop=True)
            for p in (pandas_out, spark_out))
    b["pickup_hour"] = b["pickup_hour"].dt.tz_localize(None)
    pd.testing.assert_frame_equal(a, b[list(a.columns)], check_dtype=False)

    print(f"\nTrips read: {rows:,}   Trips kept: {a['trips'].sum():,}   Rows written: {len(a):,}")
    print("Both tools gave the same result.\n")
    for name, times in (("pandas", pandas_times), ("Spark", spark_times)):
        print(f"{name:<7} median {median(times):6.2f} s   runs: "
              + ", ".join(f"{t:.2f}" for t in times))
    print(f"Spark also needed {startup:.2f} s to start. It used {cores} CPU cores.")
    print(f"pandas peak memory: {pandas_memory:,.0f} MB")


if __name__ == "__main__":
    main()
