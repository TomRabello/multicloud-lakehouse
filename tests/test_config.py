import pytest

from lakehouse.config import Settings


def test_table_paths():
    s = Settings(cloud="aws", root="s3a://bucket/lakehouse/")
    assert s.silver_weather == "s3a://bucket/lakehouse/silver/weather_hourly"


@pytest.mark.parametrize(
    "cloud,root",
    [("aws", "gs://x"), ("azure", "s3a://x"), ("gcp", "abfss://x"), ("oracle", "/tmp")],
)
def test_rejects_mismatched_cloud_and_root(cloud, root):
    with pytest.raises(ValueError):
        Settings(cloud=cloud, root=root)


def test_from_env(monkeypatch):
    monkeypatch.setenv("CLOUD", "GCP")
    monkeypatch.setenv("LAKEHOUSE_ROOT", "gs://b/lakehouse")
    s = Settings.from_env()
    assert s.cloud == "gcp"
    assert s.gold_weather.endswith("/gold/weather_daily")
