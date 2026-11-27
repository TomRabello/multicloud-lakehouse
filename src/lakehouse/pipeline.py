"""Pipeline entry point.

lakehouse all            # bronze -> silver -> gold
lakehouse bronze|silver|gold
"""

from __future__ import annotations

import argparse
import logging
import time

from delta.tables import DeltaTable
from pyspark.sql import SparkSession

from lakehouse import quality
from lakehouse.config import Settings
from lakehouse.ingest import ingest
from lakehouse.spark import build_spark
from lakehouse.transform import SILVER_KEYS, bronze_to_silver, silver_to_gold

log = logging.getLogger("lakehouse")


def run_silver(spark: SparkSession, settings: Settings) -> None:
    bronze = spark.read.format("delta").load(settings.bronze_weather)
    updates = bronze_to_silver(bronze)
    quality.check_silver(updates)

    if DeltaTable.isDeltaTable(spark, settings.silver_weather):
        # Idempotent upsert: re-running a batch never creates duplicates.
        cond = " AND ".join(f"t.{k} = s.{k}" for k in SILVER_KEYS)
        (
            DeltaTable.forPath(spark, settings.silver_weather)
            .alias("t")
            .merge(updates.alias("s"), cond)
            .whenMatchedUpdateAll(condition="s.ingested_at > t.ingested_at")
            .whenNotMatchedInsertAll()
            .execute()
        )
    else:
        (updates.write.format("delta").partitionBy("observed_date").save(settings.silver_weather))
    log.info("Silver upserted -> %s", settings.silver_weather)


def run_gold(spark: SparkSession, settings: Settings, optimize: bool = True) -> None:
    silver = spark.read.format("delta").load(settings.silver_weather)
    gold = silver_to_gold(silver)
    quality.check_gold(gold)

    gold.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(
        settings.gold_weather
    )
    if optimize:
        # Compact small files and co-locate rows by city for faster dashboard queries.
        DeltaTable.forPath(spark, settings.gold_weather).optimize().executeZOrderBy("city")
    log.info("Gold written -> %s", settings.gold_weather)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="lakehouse")
    parser.add_argument("step", choices=["bronze", "silver", "gold", "all"])
    parser.add_argument("--no-optimize", action="store_true", help="skip OPTIMIZE/ZORDER on gold")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env()
    log.info("cloud=%s root=%s", settings.cloud, settings.root)

    spark = build_spark(settings)
    spark.sparkContext.setLogLevel("WARN")
    started = time.perf_counter()
    try:
        if args.step in ("bronze", "all"):
            ingest(spark, settings)
        if args.step in ("silver", "all"):
            run_silver(spark, settings)
        if args.step in ("gold", "all"):
            run_gold(spark, settings, optimize=not args.no_optimize)
    finally:
        log.info("Finished %s in %.1fs", args.step, time.perf_counter() - started)
        spark.stop()


if __name__ == "__main__":
    main()
