from datetime import date, datetime

import pytest
from pyspark.sql import functions as F

from lakehouse import quality
from lakehouse.ingest import BRONZE_SCHEMA, build_bronze_rows
from lakehouse.transform import bronze_to_silver, silver_to_gold


def test_silver_explodes_one_row_per_hour(bronze_df):
    silver = bronze_to_silver(bronze_df)
    assert silver.count() == 48
    assert set(silver.columns) >= {"city", "observed_at", "temperature_c", "observed_date"}
    quality.check_silver(silver)


def test_silver_keeps_latest_ingestion(spark, braga_payload):
    newer = dict(braga_payload, hourly=dict(braga_payload["hourly"]))
    newer["hourly"]["temperature_2m"] = [99.0 / 10] * 48
    rows = build_bronze_rows(
        {"braga": braga_payload}, "old", datetime(2026, 11, 20, 6)
    ) + build_bronze_rows({"braga": newer}, "new", datetime(2026, 11, 21, 6))
    silver = bronze_to_silver(spark.createDataFrame(rows, schema=BRONZE_SCHEMA))

    assert silver.count() == 48
    assert {r.batch_id for r in silver.select("batch_id").distinct().collect()} == {"new"}


def test_gold_daily_aggregates(bronze_df):
    gold = silver_to_gold(bronze_to_silver(bronze_df)).orderBy("observed_date").collect()

    assert [r.observed_date for r in gold] == [date(2026, 11, 19), date(2026, 11, 20)]
    assert all(r.hours_observed == 24 and r.is_complete_day for r in gold)
    day2 = gold[1]
    assert day2.precipitation_total_mm == 3.0  # 6 hours x 0.5 mm
    assert day2.rainy_day is True
    assert day2.temp_max_c == 14.0
    assert gold[0].rainy_day is False


def test_quality_gate_blocks_bad_data(bronze_df):
    silver = bronze_to_silver(bronze_df).withColumn("temperature_c", F.lit(80.0))
    with pytest.raises(quality.DataQualityError, match="range_temperature_c"):
        quality.check_silver(silver)
