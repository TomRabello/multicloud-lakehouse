output "lakehouse_root" {
  description = "Value for LAKEHOUSE_ROOT"
  value       = "abfss://${azurerm_storage_data_lake_gen2_filesystem.lakehouse.name}@${azurerm_storage_account.lake.name}.dfs.core.windows.net"
}

output "storage_account" {
  description = "Value for AZURE_STORAGE_ACCOUNT"
  value       = azurerm_storage_account.lake.name
}

output "tenant_id" {
  description = "Value for AZURE_TENANT_ID"
  value       = data.azurerm_client_config.current.tenant_id
}

output "client_id" {
  description = "Value for AZURE_CLIENT_ID"
  value       = azuread_application.pipeline.client_id
}

output "client_secret" {
  description = "Value for AZURE_CLIENT_SECRET (terraform output -raw client_secret)"
  value       = azuread_application_password.pipeline.value
  sensitive   = true
}
