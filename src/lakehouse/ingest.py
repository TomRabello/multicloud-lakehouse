"""Bronze layer: land the raw API payload as-is, plus ingestion metadata.

Source: Open-Meteo (https://open-meteo.com) - free, no API key, CC BY 4.0.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime

import requests
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql import types as T
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from lakehouse.config import Settings

log = logging.getLogger(__name__)

API_URL = "https://api.open-meteo.com/v1/forecast"
HOURLY_VARS = "temperature_2m,precipitation,wind_speed_10m,relative_humidity_2m"

BRONZE_SCHEMA = T.StructType(
    [
        T.StructField("batch_id", T.StringType(), False),
        T.StructField("ingested_at", T.TimestampType(), False),
        T.StructField("source", T.StringType(), False),
        T.StructField("city", T.StringType(), False),
        T.StructField("payload", T.StringType(), False),
    ]
)


def _session() -> requests.Session:
    retry = Retry(total=5, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))
    s = requests.Session()
    s.mount("https://", HTTPAdapter(max_retries=retry))
    return s


def fetch_city(http: requests.Session, lat: float, lon: float, past_days: int) -> dict:
    resp = http.get(
        API_URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "hourly": HOURLY_VARS,
            "past_days": past_days,
            "forecast_days": 1,
            "timezone": "UTC",
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def build_bronze_rows(payloads: dict[str, dict], batch_id: str, ingested_at: datetime) -> list:
    return [
        (batch_id, ingested_at, "open-meteo", city, json.dumps(payload))
        for city, payload in payloads.items()
    ]


def ingest(spark: SparkSession, settings: Settings, http: requests.Session | None = None) -> str:
    http = http or _session()
    batch_id = str(uuid.uuid4())
    ingested_at = datetime.now(UTC).replace(tzinfo=None)

    payloads = {}
    for city, (lat, lon) in settings.cities.items():
        log.info("Fetching %s", city)
        payloads[city] = fetch_city(http, lat, lon, settings.past_days)

    df: DataFrame = spark.createDataFrame(
        build_bronze_rows(payloads, batch_id, ingested_at), schema=BRONZE_SCHEMA
    ).withColumn("ingest_date", F.to_date("ingested_at"))

    # Bronze is append-only: every batch is kept, so history can always be replayed.
    (
        df.write.format("delta")
        .mode("append")
        .partitionBy("ingest_date")
        .save(settings.bronze_weather)
    )
    log.info("Bronze batch %s: %d payloads -> %s", batch_id, len(payloads), settings.bronze_weather)
    return batch_id
