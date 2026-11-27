# 🏔️ Multicloud Lakehouse

![CI](https://github.com/TomRabello/multicloud-lakehouse/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Spark](https://img.shields.io/badge/Spark-4.0-E25A1C?logo=apachespark&logoColor=white)
![Delta Lake](https://img.shields.io/badge/Delta%20Lake-4.0-003366)
![Terraform](https://img.shields.io/badge/Terraform-AWS%20%7C%20Azure%20%7C%20GCP-7B42BC?logo=terraform&logoColor=white)

**One Medallion Lakehouse codebase, deployable to AWS, Azure or GCP by changing two environment variables.**

The pipeline ingests hourly weather data for Braga, Porto, Lisbon and São Paulo from the public
[Open-Meteo API](https://open-meteo.com). It lands raw data in **bronze**, cleans and deduplicates it into
**silver** with an idempotent Delta `MERGE`, and publishes daily KPIs to **gold**, with data quality gates
between each layer.

> **Why this project?** Most companies are not "an AWS shop" or "an Azure shop" forever. Migrations,
> acquisitions and cost pressure mean that data platforms need to be **portable**. This repo shows how to keep
> the business logic cloud-agnostic and isolate the cloud-specific parts (storage, identity, IaC).

---

## Architecture

```mermaid
flowchart LR
    API[Open-Meteo API] -->|requests + retry| B

    subgraph Lakehouse["Delta Lake on S3 · ADLS Gen2 · GCS"]
        B[(🥉 bronze<br/>weather_raw<br/>append-only JSON)]
        S[(🥈 silver<br/>weather_hourly<br/>typed · deduplicated)]
        G[(🥇 gold<br/>weather_daily<br/>KPIs · Z-Ordered)]
        B -->|parse · explode · dedup| DQ1{DQ gate}
        DQ1 -->|MERGE upsert| S
        S -->|aggregate| DQ2{DQ gate}
        DQ2 -->|overwrite + OPTIMIZE| G
    end

    G --> BI[BI / SQL<br/>Athena · Synapse · BigQuery]

    subgraph IaC["Terraform"]
        AWS[infra/aws<br/>S3 · Glue Catalog · IAM]
        AZ[infra/azure<br/>ADLS Gen2 · Service Principal · RBAC]
        GCP[infra/gcp<br/>GCS · BigQuery · Service Account]
    end
```

### Same logic, different cloud

| Concern | AWS | Azure | GCP |
|---|---|---|---|
| Storage | S3 (`s3a://`) | ADLS Gen2 (`abfss://`) | GCS (`gs://`) |
| Identity | IAM policy (least privilege) | Service principal + RBAC, **no account keys** | Service account |
| Catalog / serving | Glue Data Catalog | (Unity Catalog / Synapse) | BigQuery dataset |
| Cost control | Lifecycle → Standard-IA | LRS, HNS | Lifecycle → Nearline |
| Spark connector | `hadoop-aws` | `hadoop-azure` | `gcs-connector` |

Only [`src/lakehouse/spark.py`](src/lakehouse/spark.py) knows which cloud it is running on. Transformations in
[`transform.py`](src/lakehouse/transform.py) are pure DataFrame functions and never touch I/O.

---

## Design decisions

| Decision | Why |
|---|---|
| **Delta Lake** over plain Parquet | ACID writes, `MERGE`, time travel and `OPTIMIZE`/`ZORDER`, the same on every cloud |
| **Bronze is append-only** and stores the raw payload | Any bug in silver/gold can be fixed and **replayed from history** |
| **Silver uses `MERGE` on `(city, observed_at)`** | Re-running a batch is safe: **idempotent**, no duplicates (covered by a test) |
| **"Latest ingestion wins"** dedup | The API revises recent hours; the newest value is the truth |
| **DQ gates before every write** | Bad data never reaches consumers. The pipeline fails loudly instead |
| **Z-Order gold by `city`** | Dashboards filter by city: fewer files scanned, lower query cost |
| **Credentials from the platform** | IAM roles, managed identities and ADC. No secrets in code or images |
| **One bucket + layer prefixes** | Simpler IAM and lifecycle rules. Per-layer buckets are a valid alternative at larger scale |

---

## Quick start (local, no cloud account needed)

Requirements: Python 3.11+ and Java 17+.

```bash
make install   # virtualenv + dependencies
make test      # unit + end-to-end tests on local Delta tables
make run       # full pipeline against the real API, writes to ./data/lakehouse
```

Or with Docker:

```bash
make docker-build && make docker-run
```

## Deploy to a cloud

```bash
make tf-plan  CLOUD=aws      # or azure / gcp
make tf-apply CLOUD=aws
```

Take `lakehouse_root` from the Terraform output and run the same pipeline:

```bash
export CLOUD=aws
export LAKEHOUSE_ROOT=$(terraform -chdir=infra/aws output -raw lakehouse_root)
.venv/bin/lakehouse all
```

> ⚠️ **Avoid surprise bills:** `make tf-destroy CLOUD=aws` when you're done.
> Everything here fits within free tiers for a small run.

---

## Project layout

```
.
├── src/lakehouse/
│   ├── config.py      # settings from env, validates cloud ↔ URI scheme
│   ├── spark.py       # SparkSession + Delta + per-cloud connector/auth
│   ├── ingest.py      # bronze: API → raw Delta (append)
│   ├── transform.py   # pure functions: bronze→silver, silver→gold
│   ├── quality.py     # data quality gates
│   └── pipeline.py    # CLI: lakehouse bronze|silver|gold|all
├── infra/{aws,azure,gcp}/  # Terraform per cloud
├── tests/             # pytest: config, transforms, DQ, end-to-end idempotency
├── .github/workflows/ci.yml  # lint, tests, terraform fmt/validate ×3 clouds
├── Dockerfile
└── Makefile
```

## Data model

**silver.weather_hourly**: one row per city and hour, partitioned by `observed_date`

| column | type | notes |
|---|---|---|
| city | string | key |
| observed_at | timestamp (UTC) | key |
| temperature_c, precipitation_mm, wind_speed_kmh, humidity_pct | double | |
| latitude, longitude | double | |
| ingested_at, batch_id | timestamp, string | lineage back to bronze |

**gold.weather_daily**: one row per city and day

`temp_min_c`, `temp_max_c`, `temp_avg_c`, `precipitation_total_mm`, `wind_max_kmh`, `humidity_avg_pct`,
`hours_observed`, `is_complete_day`, `rainy_day`

---

## Roadmap

- [ ] Orchestration with Airflow (MWAA / Cloud Composer / ADF trigger)
- [ ] Register gold as an external table in Athena, Synapse and BigQuery
- [ ] Pipeline SLIs (freshness, row count) exported to Prometheus/Grafana
- [ ] Remote Terraform state (S3 + DynamoDB / Azure Blob / GCS)
- [ ] OIDC from GitHub Actions to each cloud for keyless deploys

---

Data: [Open-Meteo](https://open-meteo.com), CC BY 4.0 · Author: [Ewerton Rabello](https://www.linkedin.com/in/tomrabello/)
