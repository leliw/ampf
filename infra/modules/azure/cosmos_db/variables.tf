variable "environment" {
  type        = string
  description = "Deployment environment, for example prod or dev"
}
variable "location" {
  type        = string
  description = "Azure region for the Cosmos DB account"
}
variable "resource_group_name" {
  type        = string
  description = "Name of the resource group"
}
variable "cosmos_account_name" {
  type        = string
  description = "Globally unique Cosmos DB account name"

  validation {
    condition     = can(regex("^[a-z0-9-]{3,44}$", var.cosmos_account_name))
    error_message = "The account name must contain 3 to 44 lowercase letters, digits, or hyphens."
  }
}
variable "db_name" {
  type        = string
  description = "Database name"
}

