output "get_credentials" {
  description = "Configure kubectl for the cluster."
  value       = "gcloud container clusters get-credentials ${google_container_cluster.main.name} --zone ${var.zone} --project ${var.project_id}"
}

output "mysql_private_ip" {
  value = google_compute_instance.mysql.network_interface[0].network_ip
}

output "db_name" {
  value = local.db_name
}

output "db_user" {
  value = local.db_user
}

output "media_bucket" {
  value = google_storage_bucket.media.name
}

output "registry" {
  description = "Docker image prefix, e.g. <registry>/api:<tag>."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}

output "ingress_ip_name" {
  value = google_compute_global_address.ingress.name
}

output "ingress_ip" {
  value = google_compute_global_address.ingress.address
}

output "api_service_account" {
  description = "Annotate the storymap/api Kubernetes service account with this."
  value       = google_service_account.api.email
}

output "email_topic" {
  value = google_pubsub_topic.email_events.name
}
