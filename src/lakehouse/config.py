"""Runtime settings, read from environment variables.

The same code runs on every cloud: only CLOUD and LAKEHOUSE_ROOT change.

    CLOUD=local  LAKEHOUSE_ROOT=./data/lakehouse
    CLOUD=aws    LAKEHOUSE_ROOT=s3a://<bucket>/lakehouse
    CLOUD=azure  LAKEHOUSE_ROOT=abfss://lakehouse@<account>.dfs.core.windows.net
    CLOUD=gcp    LAKEHOUSE_ROOT=gs://<bucket>/lakehouse
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

SUPPORTED_CLOUDS = ("local", "aws", "azure", "gcp")

# City name -> (latitude, longitude)
DEFAULT_CITIES: dict[str, tuple[float, float]] = {
    "braga": (41.5503, -8.4200),
    "porto": (41.1496, -8.6110),
    "lisboa": (38.7223, -9.1393),
    "sao_paulo": (-23.5505, -46.6333),
}

EXPECTED_ROOT_PREFIX = {
    "aws": "s3a://",
    "azure": "abfss://",
    "gcp": "gs://",
}


@dataclass(frozen=True)
class Settings:
    cloud: str = "local"
    root: str = "./data/lakehouse"
    cities: dict[str, tuple[float, float]] = field(default_factory=lambda: dict(DEFAULT_CITIES))
    past_days: int = 7

    def __post_init__(self) -> None:
        if self.cloud not in SUPPORTED_CLOUDS:
            raise ValueError(f"CLOUD must be one of {SUPPORTED_CLOUDS}, got {self.cloud!r}")
        prefix = EXPECTED_ROOT_PREFIX.get(self.cloud)
        if prefix and not self.root.startswith(prefix):
            raise ValueError(
                f"LAKEHOUSE_ROOT for CLOUD={self.cloud} must start with {prefix!r}, got {self.root!r}"
            )

    def table_path(self, layer: str, table: str) -> str:
        return f"{self.root.rstrip('/')}/{layer}/{table}"

    @property
    def bronze_weather(self) -> str:
        return self.table_path("bronze", "weather_raw")

    @property
    def silver_weather(self) -> str:
        return self.table_path("silver", "weather_hourly")

    @property
    def gold_weather(self) -> str:
        return self.table_path("gold", "weather_daily")

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            cloud=os.getenv("CLOUD", "local").lower(),
            root=os.getenv("LAKEHOUSE_ROOT", "./data/lakehouse"),
            past_days=int(os.getenv("PAST_DAYS", "7")),
        )
