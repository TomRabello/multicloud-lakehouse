terraform {
  required_version = ">= 1.5"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

locals {
  name = "${var.project}-${var.env}"
  labels = {
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }
}

resource "google_project_service" "apis" {
  for_each           = toset(["storage.googleapis.com", "bigquery.googleapis.com", "iam.googleapis.com"])
  service            = each.key
  disable_on_destroy = false
}

# ---------- Storage: one bucket, bronze/silver/gold as prefixes ----------
resource "google_storage_bucket" "lake" {
  name                        = "${local.name}-${var.project_id}"
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = var.force_destroy
  labels                      = local.labels

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      age            = 30
      matches_prefix = ["lakehouse/bronze/"]
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }

  lifecycle_rule {
    condition {
      days_since_noncurrent_time = 30
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.apis]
}

# ---------- Serving: BigQuery dataset for the gold layer ----------
resource "google_bigquery_dataset" "gold" {
  dataset_id = replace("${local.name}_gold", "-", "_")
  location   = var.region
  labels     = local.labels
  depends_on = [google_project_service.apis]
}

# ---------- Identity: service account for the pipeline ----------
resource "google_service_account" "pipeline" {
  account_id   = "${local.name}-pipeline"
  display_name = "Lakehouse pipeline"
  depends_on   = [google_project_service.apis]
}

resource "google_storage_bucket_iam_member" "pipeline_rw" {
  bucket = google_storage_bucket.lake.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.pipeline.email}"
}

resource "google_bigquery_dataset_iam_member" "pipeline_bq" {
  dataset_id = google_bigquery_dataset.gold.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.pipeline.email}"
}
