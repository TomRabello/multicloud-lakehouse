output "lakehouse_root" {
  description = "Value for LAKEHOUSE_ROOT"
  value       = "s3a://${aws_s3_bucket.lake.bucket}/lakehouse"
}

output "pipeline_policy_arn" {
  description = "Attach to the role that runs the pipeline (EMR, Glue, ECS or EC2)."
  value       = aws_iam_policy.pipeline.arn
}

output "glue_databases" {
  value = { for k, db in aws_glue_catalog_database.layer : k => db.name }
}
