"""Pure DataFrame transformations (no I/O), so they are easy to unit test."""

from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

PAYLOAD_SCHEMA = T.StructType(
    [
        T.StructField("latitude", T.DoubleType()),
        T.StructField("longitude", T.DoubleType()),
        T.StructField(
            "hourly",
            T.StructType(
                [
                    T.StructField("time", T.ArrayType(T.StringType())),
                    T.StructField("temperature_2m", T.ArrayType(T.DoubleType())),
                    T.StructField("precipitation", T.ArrayType(T.DoubleType())),
                    T.StructField("wind_speed_10m", T.ArrayType(T.DoubleType())),
                    T.StructField("relative_humidity_2m", T.ArrayType(T.DoubleType())),
                ]
            ),
        ),
    ]
)

SILVER_KEYS = ("city", "observed_at")


def bronze_to_silver(bronze: DataFrame) -> DataFrame:
    """Parse JSON, explode the hourly arrays into one row per (city, hour),
    cast types and keep only the most recent ingestion of each hour."""
    parsed = bronze.withColumn("p", F.from_json("payload", PAYLOAD_SCHEMA))

    exploded = parsed.select(
        "city",
        "ingested_at",
        "batch_id",
        F.col("p.latitude").alias("latitude"),
        F.col("p.longitude").alias("longitude"),
        F.explode(
            F.arrays_zip(
                F.col("p.hourly.time").alias("time"),
                F.col("p.hourly.temperature_2m").alias("temperature_c"),
                F.col("p.hourly.precipitation").alias("precipitation_mm"),
                F.col("p.hourly.wind_speed_10m").alias("wind_speed_kmh"),
                F.col("p.hourly.relative_humidity_2m").alias("humidity_pct"),
            )
        ).alias("h"),
    )

    typed = exploded.select(
        "city",
        F.to_timestamp("h.time", "yyyy-MM-dd'T'HH:mm").alias("observed_at"),
        F.col("h.temperature_c").alias("temperature_c"),
        F.col("h.precipitation_mm").alias("precipitation_mm"),
        F.col("h.wind_speed_kmh").alias("wind_speed_kmh"),
        F.col("h.humidity_pct").alias("humidity_pct"),
        "latitude",
        "longitude",
        "ingested_at",
        "batch_id",
    ).where(F.col("observed_at").isNotNull() & F.col("temperature_c").isNotNull())

    latest = Window.partitionBy(*SILVER_KEYS).orderBy(F.col("ingested_at").desc())
    return (
        typed.withColumn("_rn", F.row_number().over(latest))
        .where("_rn = 1")
        .drop("_rn")
        .withColumn("observed_date", F.to_date("observed_at"))
    )


def silver_to_gold(silver: DataFrame) -> DataFrame:
    """Daily weather KPIs per city."""
    return (
        silver.groupBy("city", "observed_date")
        .agg(
            F.round(F.min("temperature_c"), 1).alias("temp_min_c"),
            F.round(F.max("temperature_c"), 1).alias("temp_max_c"),
            F.round(F.avg("temperature_c"), 1).alias("temp_avg_c"),
            F.round(F.sum("precipitation_mm"), 1).alias("precipitation_total_mm"),
            F.round(F.max("wind_speed_kmh"), 1).alias("wind_max_kmh"),
            F.round(F.avg("humidity_pct"), 0).alias("humidity_avg_pct"),
            F.count("*").alias("hours_observed"),
        )
        .withColumn("is_complete_day", F.col("hours_observed") == 24)
        .withColumn("rainy_day", F.col("precipitation_total_mm") >= 1.0)
    )
