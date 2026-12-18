output "app_url" {
  value = "https://${azurerm_container_app.app.ingress[0].fqdn}"
}

output "deploy_client_id" {
  value = azuread_application.deploy.client_id
}

output "connector_api_key" {
  value     = random_password.connector_key.result
  sensitive = true
}
