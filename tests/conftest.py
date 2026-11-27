import json
from datetime import datetime
from pathlib import Path

import pytest

from lakehouse.config import Settings
from lakehouse.ingest import BRONZE_SCHEMA, build_bronze_rows
from lakehouse.spark import build_spark

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def spark(tmp_path_factory):
    settings = Settings(cloud="local", root=str(tmp_path_factory.mktemp("lake")))
    session = build_spark(settings, app_name="tests")
    session.sparkContext.setLogLevel("ERROR")
    yield session
    session.stop()


@pytest.fixture
def settings(tmp_path):
    return Settings(cloud="local", root=str(tmp_path / "lakehouse"))


@pytest.fixture
def braga_payload():
    return json.loads((FIXTURES / "open_meteo_braga.json").read_text())


@pytest.fixture
def bronze_df(spark, braga_payload):
    rows = build_bronze_rows({"braga": braga_payload}, "batch-1", datetime(2026, 11, 20, 6, 0))
    return spark.createDataFrame(rows, schema=BRONZE_SCHEMA)
