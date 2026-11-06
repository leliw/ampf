output "endpoint" {
  value       = azurerm_cosmosdb_account.account.endpoint
  description = "Cosmos DB account endpoint"
}

output "primary_key" {
  value       = azurerm_cosmosdb_account.account.primary_key
  sensitive   = true
  description = "Cosmos DB account primary key"
}

output "database_name" {
  value       = azurerm_cosmosdb_sql_database.database.name
  description = "Cosmos DB name"
}
