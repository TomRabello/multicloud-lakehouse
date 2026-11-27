terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = local.tags
  }
}

locals {
  name = "${var.project}-${var.env}"
  tags = {
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }
}

data "aws_caller_identity" "current" {}

# ---------- Storage: one bucket, bronze/silver/gold as prefixes ----------
resource "aws_s3_bucket" "lake" {
  bucket        = "${local.name}-${data.aws_caller_identity.current.account_id}"
  force_destroy = var.force_destroy
}

resource "aws_s3_bucket_public_access_block" "lake" {
  bucket                  = aws_s3_bucket.lake.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "lake" {
  bucket = aws_s3_bucket.lake.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id

  rule {
    id     = "bronze-to-ia"
    status = "Enabled"
    filter {
      prefix = "lakehouse/bronze/"
    }
    transition {
      days          = 30
      storage_class = "STANDARD_IA"
    }
  }

  rule {
    id     = "expire-old-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
  }
}

# ---------- Catalog: Glue databases per layer ----------
resource "aws_glue_catalog_database" "layer" {
  for_each     = toset(["bronze", "silver", "gold"])
  name         = replace("${local.name}_${each.key}", "-", "_")
  location_uri = "s3://${aws_s3_bucket.lake.bucket}/lakehouse/${each.key}/"
}

# ---------- IAM: least-privilege policy for the pipeline runtime ----------
data "aws_iam_policy_document" "pipeline" {
  statement {
    sid       = "ListBucket"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = [aws_s3_bucket.lake.arn]
  }
  statement {
    sid       = "ReadWriteLakehouse"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.lake.arn}/lakehouse/*"]
  }
}

resource "aws_iam_policy" "pipeline" {
  name   = "${local.name}-pipeline"
  policy = data.aws_iam_policy_document.pipeline.json
}
