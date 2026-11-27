"""End-to-end run on local Delta tables, with the HTTP call mocked."""

from unittest.mock import MagicMock

from lakehouse.ingest import ingest
from lakehouse.pipeline import run_gold, run_silver


def _fake_http(payload):
    resp = MagicMock()
    resp.json.return_value = payload
    http = MagicMock()
    http.get.return_value = resp
    return http


def test_end_to_end_is_idempotent(spark, settings, braga_payload):
    settings = type(settings)(cloud="local", root=settings.root, cities={"braga": (41.55, -8.42)})
    http = _fake_http(braga_payload)

    for _ in range(2):  # run twice: silver MERGE must not duplicate rows
        ingest(spark, settings, http=http)
        run_silver(spark, settings)
        run_gold(spark, settings)

    bronze = spark.read.format("delta").load(settings.bronze_weather)
    silver = spark.read.format("delta").load(settings.silver_weather)
    gold = spark.read.format("delta").load(settings.gold_weather)

    assert bronze.count() == 2  # bronze keeps every batch
    assert silver.count() == 48
    assert gold.count() == 2
    http.get.assert_called()
