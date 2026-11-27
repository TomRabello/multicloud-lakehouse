variable "subscription_id" {
  type = string
}

variable "project" {
  type    = string
  default = "mclake"
}

variable "env" {
  type    = string
  default = "dev"
}

variable "location" {
  type    = string
  default = "westeurope"
}
