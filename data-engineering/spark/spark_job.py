"""The same kind of summaries, computed with PySpark (for data too big for pandas).

Run the pandas pipeline first, then:   python spark/spark_job.py
Needs: pip install -r requirements-spark.txt, plus Java 17 or 21.
"""
import argparse
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parents[1]


def daily_restaurant_summary(orders: DataFrame) -> DataFrame:
    delivered = F.col("status") == "DELIVERED"
    return orders.groupBy("order_date_ist", "restaurant_id").agg(
        F.count("order_id").alias("orders"),
        F.sum(delivered.cast("int")).alias("delivered_orders"),
        F.sum((F.col("status") == "CANCELLED").cast("int")).alias("cancelled_orders"),
        F.sum((F.col("status") == "REJECTED").cast("int")).alias("rejected_orders"),
        F.sum(F.when(delivered, F.col("total_amount_minor")).otherwise(0))
         .alias("delivered_revenue_minor"),
        F.avg(F.when(delivered, F.col("delivery_minutes"))).alias("avg_delivery_minutes"),
    )


def hourly_demand(orders: DataFrame) -> DataFrame:
    return (orders.groupBy("order_hour_ist")
            .agg(F.count("order_id").alias("orders"),
                 F.avg("prep_minutes").alias("avg_prep_minutes"))
            .orderBy("order_hour_ist"))


def top_items(items: DataFrame, orders: DataFrame) -> DataFrame:
    delivered = orders.filter(F.col("status") == "DELIVERED").select("order_id")
    return (items.join(delivered, "order_id")
            .groupBy("restaurant_id", "menu_item_id", "item_name")
            .agg(F.sum("quantity").alias("units_sold"),
                 F.sum("line_subtotal_minor").alias("revenue_minor"))
            .orderBy(F.desc("units_sold"), "restaurant_id", "menu_item_id"))


def run(spark: SparkSession, clean_dir: str, out_dir: str) -> dict:
    orders = spark.read.parquet(f"{clean_dir}/fact_orders.parquet")
    items = spark.read.parquet(f"{clean_dir}/fact_order_items.parquet")
    results = {
        "daily_restaurant": daily_restaurant_summary(orders),
        "hourly_demand": hourly_demand(orders),
        "top_items": top_items(items, orders),
    }
    for name, df in results.items():
        df.write.mode("overwrite").parquet(f"{out_dir}/{name}")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", default=str(ROOT / "output" / "clean"))
    parser.add_argument("--out", default=str(ROOT / "output" / "spark"))
    args = parser.parse_args()
    session = (SparkSession.builder.appName("food-delivery-etl")
               .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    session.sparkContext.setLogLevel("ERROR")
    for title, frame in run(session, args.clean, args.out).items():
        print(f"\n== {title} ==")
        frame.show(5, truncate=False)
    session.stop()
