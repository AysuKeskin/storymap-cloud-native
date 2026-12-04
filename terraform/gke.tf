resource "google_service_account" "gke_nodes" {
  account_id   = "gke-nodes"
  display_name = "GKE node pool"
}

resource "google_project_iam_member" "gke_nodes" {
  for_each = toset([
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/monitoring.viewer",
    "roles/stackdriver.resourceMetadata.writer",
    "roles/artifactregistry.reader",
  ])

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.gke_nodes.email}"
}

# Zonal cluster: its management fee is covered by the GKE free tier.
resource "google_container_cluster" "main" {
  name     = "storymap-gke"
  location = var.zone

  network    = google_compute_network.vpc.id
  subnetwork = google_compute_subnetwork.main.id

  ip_allocation_policy {
    cluster_secondary_range_name  = "pods"
    services_secondary_range_name = "services"
  }

  # Nodes have no public IPs; the control plane keeps a public endpoint so
  # kubectl works from a laptop.
  private_cluster_config {
    enable_private_nodes    = true
    enable_private_endpoint = false
    master_ipv4_cidr_block  = "172.16.0.0/28"
  }

  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  release_channel {
    channel = "REGULAR"
  }

  # No default node pool (GKE 1.36+): the node pool is managed separately below.
  initial_node_count = 0

  deletion_protection = false

  depends_on = [google_project_service.services]
}

resource "google_container_node_pool" "main" {
  count = var.gke_nodes_enabled ? 1 : 0

  name     = "main-pool"
  location = var.zone
  cluster  = google_container_cluster.main.name

  initial_node_count = var.node_count_min

  autoscaling {
    min_node_count = var.node_count_min
    max_node_count = var.node_count_max
  }

  management {
    auto_repair  = true
    auto_upgrade = true
  }

  # Surge upgrades would add a 4th node and break the 8-vCPU trial limit,
  # so nodes are replaced one at a time instead.
  upgrade_settings {
    max_surge       = 0
    max_unavailable = 1
  }

  node_config {
    machine_type    = "e2-standard-2"
    disk_type       = "pd-balanced"
    disk_size_gb    = 30
    service_account = google_service_account.gke_nodes.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]
    tags            = ["gke-node"]

    workload_metadata_config {
      mode = "GKE_METADATA"
    }
  }

  lifecycle {
    # Scaling to 0 by hand to save money must not be undone by the next apply.
    ignore_changes = [initial_node_count]
  }
}
