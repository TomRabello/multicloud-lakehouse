"""SparkSession factory with Delta Lake and the storage connector for each cloud."""

from __future__ import annotations

import os

from delta import configure_spark_with_delta_pip
from pyspark.sql import SparkSession

from lakehouse.config import Settings

# Spark 4.0 ships with Hadoop 3.4.1, so the connectors must match that version.
CLOUD_PACKAGES: dict[str, list[str]] = {
    "local": [],
    "aws": ["org.apache.hadoop:hadoop-aws:3.4.1"],
    "azure": ["org.apache.hadoop:hadoop-azure:3.4.1"],
    "gcp": ["com.google.cloud.bigdataoss:gcs-connector:hadoop3-2.2.26:shaded"],
}


def _cloud_conf(settings: Settings) -> dict[str, str]:
    """Credentials come from the platform (instance role, managed identity, workload identity)
    or from standard env vars. Nothing secret lives in the code."""
    if settings.cloud == "aws":
        return {
            "spark.hadoop.fs.s3a.impl": "org.apache.hadoop.fs.s3a.S3AFileSystem",
            "spark.hadoop.fs.s3a.aws.credentials.provider": "software.amazon.awssdk.auth.credentials.DefaultCredentialsProvider",
        }
    if settings.cloud == "azure":
        account = os.environ["AZURE_STORAGE_ACCOUNT"]
        host = f"{account}.dfs.core.windows.net"
        return {
            f"spark.hadoop.fs.azure.account.auth.type.{host}": "OAuth",
            f"spark.hadoop.fs.azure.account.oauth.provider.type.{host}": "org.apache.hadoop.fs.azurebfs.oauth2.ClientCredsTokenProvider",
            f"spark.hadoop.fs.azure.account.oauth2.client.id.{host}": os.environ["AZURE_CLIENT_ID"],
            f"spark.hadoop.fs.azure.account.oauth2.client.secret.{host}": os.environ[
                "AZURE_CLIENT_SECRET"
            ],
            f"spark.hadoop.fs.azure.account.oauth2.client.endpoint.{host}": f"https://login.microsoftonline.com/{os.environ['AZURE_TENANT_ID']}/oauth2/token",
        }
    if settings.cloud == "gcp":
        return {
            "spark.hadoop.fs.gs.impl": "com.google.cloud.hadoop.fs.gcs.GoogleHadoopFileSystem",
            "spark.hadoop.fs.AbstractFileSystem.gs.impl": "com.google.cloud.hadoop.fs.gcs.GoogleHadoopFS",
            "spark.hadoop.google.cloud.auth.type": "APPLICATION_DEFAULT",
        }
    return {}


def build_spark(settings: Settings, app_name: str = "multicloud-lakehouse") -> SparkSession:
    builder = (
        SparkSession.builder.appName(app_name)
        .master(os.getenv("SPARK_MASTER", "local[*]"))
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog",
            "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        )
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", os.getenv("SHUFFLE_PARTITIONS", "8"))
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.databricks.delta.schema.autoMerge.enabled", "false")
    )
    for key, value in _cloud_conf(settings).items():
        builder = builder.config(key, value)

    return configure_spark_with_delta_pip(
        builder, extra_packages=CLOUD_PACKAGES[settings.cloud]
    ).getOrCreate()
