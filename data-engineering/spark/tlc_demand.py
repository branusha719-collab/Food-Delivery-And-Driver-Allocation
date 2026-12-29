"""Hourly taxi demand per zone from a real public dataset (New York yellow taxis).

A taxi trip is close to a food delivery: a start zone, a start time and a duration. One month is
about 4 million trips, far more than our app has. Source and terms: docs/PUBLIC_DATASET.md

    python spark/tlc_demand.py --trips DATA/yellow_tripdata_2026-10.parquet \
        --zones DATA/taxi_zone_lookup.csv --month 2026-10 --out DATA/demand
"""
import argparse
import sys
from datetime import date

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

MIN_MINUTES, MAX_MINUTES = 1, 180
MAX_MILES = 100
LAST_ZONE = 263                      # 264 and 265 mean "unknown" and "outside the city"


def month_range(month: str) -> tuple[str, str]:
    """'2026-10' -> ('2026-10-01', '2026-11-01')"""
    year, number = map(int, month.split("-"))
    after = date(year + number // 12, number % 12 + 1, 1)
    return date(year, number, 1).isoformat(), after.isoformat()


def with_minutes(trips: DataFrame) -> DataFrame:
    seconds = (F.unix_timestamp(F.col("tpep_dropoff_datetime").cast("timestamp"))
               - F.unix_timestamp(F.col("tpep_pickup_datetime").cast("timestamp")))
    return trips.withColumn("minutes", seconds / 60)


def rules(month: str) -> dict:
    """Name -> condition a good trip must meet. compare_pandas.py has the same rules."""
    first, after = month_range(month)
    pickup = F.col("tpep_pickup_datetime")
    return {
        "pickup is inside the month": (pickup >= F.lit(first).cast("timestamp_ntz"))
        & (pickup < F.lit(after).cast("timestamp_ntz")),
        f"lasts {MIN_MINUTES} to {MAX_MINUTES} minutes":
            F.col("minutes").between(MIN_MINUTES, MAX_MINUTES),
        f"distance is above 0, up to {MAX_MILES} miles":
            (F.col("trip_distance") > 0) & (F.col("trip_distance") <= MAX_MILES),
        "fare is above 0 (not a refund)": F.col("fare_amount") > 0,
        "pickup zone is known": F.col("PULocationID").between(1, LAST_ZONE),
    }


def clean(trips: DataFrame, month: str) -> DataFrame:
    trips = with_minutes(trips)
    for condition in rules(month).values():
        trips = trips.filter(condition)
    return trips


def demand(trips: DataFrame, zones: DataFrame, month: str) -> DataFrame:
    """One row per zone per hour that had at least one trip."""
    names = zones.select(F.col("LocationID").cast("int").alias("zone_id"),
                         F.col("Borough").alias("borough"), F.col("Zone").alias("zone"))
    return (clean(trips, month)
            .groupBy(F.date_trunc("hour", F.col("tpep_pickup_datetime")).alias("pickup_hour"),
                     F.col("PULocationID").alias("zone_id"))
            .agg(F.count("*").alias("trips"), F.avg("minutes").alias("avg_trip_minutes"))
            .join(F.broadcast(names), "zone_id", "left"))


def run(spark: SparkSession, trips_path: str, zones_path: str, month: str, out: str) -> None:
    result = demand(spark.read.parquet(trips_path),
                    spark.read.csv(zones_path, header=True), month)
    result.write.mode("overwrite").parquet(out)


def start_spark(name: str) -> SparkSession:
    spark = (SparkSession.builder.appName(name).master("local[*]")
             .config("spark.driver.memory", "1g")
             .config("spark.sql.session.timeZone", "UTC")     # keep the file's New York times as is
             .config("spark.ui.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def arguments(description: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--trips", required=True)
    parser.add_argument("--zones", required=True)
    parser.add_argument("--month", required=True, help="YYYY-MM, the month in the file name")
    parser.add_argument("--out", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    args = arguments(__doc__)
    session = start_spark("tlc-demand")
    all_trips = with_minutes(session.read.parquet(args.trips))
    checks = rules(args.month)
    failed = [F.sum(F.when(ok, 0).otherwise(1)).alias(name) for name, ok in checks.items()]
    counts = all_trips.agg(F.count("*").alias("rows"), *failed).first()
    if not counts["rows"]:
        sys.exit("The file has no trips")
    run(session, args.trips, args.zones, args.month, args.out)
    saved = session.read.parquet(args.out)
    kept = saved.agg(F.sum("trips")).first()[0] or 0

    print(f"\nTrips read:    {counts['rows']:,}")
    for name in checks:
        print(f"  broke the rule '{name}': {counts[name]:,}")
    print(f"Trips kept:    {kept:,} ({100 * kept / counts['rows']:.1f}%)")
    print(f"Rows written:  {saved.count():,} (zone x hour) to {args.out}")
    print("\nBusiest zones:")
    (saved.groupBy("zone", "borough")
     .agg(F.sum("trips").alias("trips"),
          F.round(F.sum(F.col("trips") * F.col("avg_trip_minutes")) / F.sum("trips"), 1)
          .alias("avg_trip_minutes"))
     .orderBy(F.desc("trips")).show(5, truncate=False))
    session.stop()
