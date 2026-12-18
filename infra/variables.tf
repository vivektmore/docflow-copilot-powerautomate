variable "subscription_id" {
  type = string
}

variable "location" {
  type    = string
  default = "eastus2"
}

variable "image_tag" {
  type    = string
  default = "latest"
}

variable "github_repo" {
  type    = string
  default = "vivektmore/m365-docflow-agent"
}

variable "provider_mode" {
  type    = string
  default = "fake"
}

variable "sharepoint_backend" {
  type    = string
  default = "local"
}

variable "azure_foundry_endpoint" {
  type    = string
  default = ""
}

variable "azure_foundry_api_key" {
  type      = string
  default   = ""
  sensitive = true
}

variable "tags" {
  type = map(string)
  default = {
    project = "m365-docflow-agent"
    managed = "terraform"
  }
}
