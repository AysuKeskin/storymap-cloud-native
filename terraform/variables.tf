variable "project_id" {
  description = "GCP project that hosts the system."
  type        = string
}

variable "billing_account" {
  description = "Billing account ID (XXXXXX-XXXXXX-XXXXXX), used for the budget."
  type        = string
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "zone" {
  type    = string
  default = "us-central1-a"
}

variable "node_count_min" {
  description = "Minimum GKE nodes. 2 x e2-standard-2 + mysql-vm = 6 vCPUs."
  type        = number
  default     = 2
}

variable "node_count_max" {
  description = "Maximum GKE nodes. 3 keeps the project at the 8-vCPU free-trial limit."
  type        = number
  default     = 3
}

variable "mysql_private_ip" {
  description = "Fixed private IP of mysql-vm, used by the API as DB_HOST."
  type        = string
  default     = "10.10.0.10"
}

variable "budget_amount" {
  description = "Budget in the billing account's currency (the whole trial credit)."
  type        = number
  default     = 14441
}

variable "budget_currency" {
  type    = string
  default = "TRY"
}

variable "gke_nodes_enabled" {
  description = <<-EOT
    false removes the node pool to stop paying for nodes between work
    sessions. The cluster and everything deployed to it stay; pods wait in
    Pending until the nodes are back.
  EOT
  type        = bool
  default     = true
}

variable "mysql_running" {
  description = "false stops mysql-vm (its disk and data are kept)."
  type        = bool
  default     = true
}
