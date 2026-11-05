variable subscription_id {
  type = string
}

variable "location" {
  type = string
}

#################

provider "azurerm" {
  subscription_id = var.subscription_id
  features {}
}

#################

resource "azurerm_resource_group" "rg" {
  name     = "${local.name_prefix}-rg"
  location = var.location
}

resource "random_id" "cosmos_suffix" {
  byte_length = 3
}

module "db" {
  source = "./modules/azure/cosmos_db"

  environment         = var.environment
  location            = var.location
  resource_group_name = azurerm_resource_group.rg.name
  cosmos_account_name = "${local.name_prefix}-cos-${random_id.cosmos_suffix.hex}"
  db_name             = "${local.name_prefix}-db"
}

