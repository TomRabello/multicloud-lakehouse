terraform {
  required_version = ">= 1.5"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
}

locals {
  name = "${var.project}-${var.env}"
  # Storage account names: 3-24 chars, lowercase letters and digits only.
  storage_name = substr(replace("${var.project}${var.env}${random_string.suffix.result}", "-", ""), 0, 24)
  tags = {
    project    = var.project
    env        = var.env
    managed_by = "terraform"
  }
}

resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

resource "azurerm_resource_group" "rg" {
  name     = "rg-${local.name}"
  location = var.location
  tags     = local.tags
}

# ---------- Storage: ADLS Gen2 (hierarchical namespace) ----------
resource "azurerm_storage_account" "lake" {
  name                            = local.storage_name
  resource_group_name             = azurerm_resource_group.rg.name
  location                        = azurerm_resource_group.rg.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  account_kind                    = "StorageV2"
  is_hns_enabled                  = true
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
  tags                            = local.tags
}

resource "azurerm_storage_data_lake_gen2_filesystem" "lakehouse" {
  name               = "lakehouse"
  storage_account_id = azurerm_storage_account.lake.id
}

resource "azurerm_storage_data_lake_gen2_path" "layer" {
  for_each           = toset(["bronze", "silver", "gold"])
  path               = each.key
  filesystem_name    = azurerm_storage_data_lake_gen2_filesystem.lakehouse.name
  storage_account_id = azurerm_storage_account.lake.id
  resource           = "directory"
}

# ---------- Identity: service principal for the pipeline (OAuth, no account keys) ----------
resource "azuread_application" "pipeline" {
  display_name = "${local.name}-pipeline"
}

resource "azuread_service_principal" "pipeline" {
  client_id = azuread_application.pipeline.client_id
}

resource "azuread_application_password" "pipeline" {
  application_id = azuread_application.pipeline.id
  end_date       = timeadd(plantimestamp(), "2160h") # 90 days
  lifecycle {
    ignore_changes = [end_date]
  }
}

resource "azurerm_role_assignment" "pipeline_blob" {
  scope                = azurerm_storage_account.lake.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azuread_service_principal.pipeline.object_id
}

data "azurerm_client_config" "current" {}

resource "azurerm_role_assignment" "deployer_blob" {
  # Lets the identity running Terraform create the ADLS directories without account keys.
  scope                = azurerm_storage_account.lake.id
  role_definition_name = "Storage Blob Data Owner"
  principal_id         = data.azurerm_client_config.current.object_id
}
