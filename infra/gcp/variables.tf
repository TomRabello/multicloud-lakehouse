variable "project_id" {
  type = string
}

variable "project" {
  type    = string
  default = "mc-lakehouse"
}

variable "env" {
  type    = string
  default = "dev"
}

variable "region" {
  type    = string
  default = "europe-west1"
}

variable "force_destroy" {
  description = "Allow terraform destroy to delete a non-empty bucket (dev only)."
  type        = bool
  default     = true
}
