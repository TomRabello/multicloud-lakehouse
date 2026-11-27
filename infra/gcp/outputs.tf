output "lakehouse_root" {
  description = "Value for LAKEHOUSE_ROOT"
  value       = "gs://${google_storage_bucket.lake.name}/lakehouse"
}

output "pipeline_service_account" {
  value = google_service_account.pipeline.email
}

output "bigquery_gold_dataset" {
  value = google_bigquery_dataset.gold.dataset_id
}
