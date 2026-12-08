resource "azurerm_cosmosdb_account" "account" {
  name                = var.cosmos_account_name
  resource_group_name = var.resource_group_name
  location            = var.location

  offer_type = "Standard"
  kind       = "GlobalDocumentDB"

  capabilities {
    name = "EnableServerless"
  }

  consistency_policy {
    consistency_level = "Session"
  }

  geo_location {
    location          = var.location
    failover_priority = 0
  }
}

resource "azurerm_cosmosdb_sql_database" "database" {
  name                = var.db_name
  resource_group_name = var.resource_group_name
  account_name        = azurerm_cosmosdb_account.account.name
}

resource "azurerm_management_lock" "database" {
  count = var.environment == "prod" ? 1 : 0

  name       = "${var.db_name}-delete-protection"
  scope      = azurerm_cosmosdb_sql_database.database.id
  lock_level = "CanNotDelete"
  notes      = "Protect the production database from accidental deletion."
}
