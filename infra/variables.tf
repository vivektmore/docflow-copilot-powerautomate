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
  default = "vivektmore/docflow-copilot-powerautomate"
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
    project = "docflow-copilot-powerautomate"
    managed = "terraform"
  }
}

variable "monthly_budget_amount" {
  description = "Monthly budget for this resource group, in the subscription's billing currency (USD, EUR, INR, ...); alerts fire at 50% and 100%. No default, because the same number means a different amount in each currency."
  type        = number
}

variable "budget_contact_emails" {
  description = "Email addresses that receive budget and failure alerts (set in terraform.tfvars, not committed)."
  type        = list(string)

  validation {
    condition     = length(var.budget_contact_emails) > 0
    error_message = "Provide at least one budget alert email."
  }
}

variable "automation_paused" {
  description = "Kill switch: true pauses automated actions (see docs/operations.md)."
  type        = bool
  default     = false
}
