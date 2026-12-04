resource "google_compute_network" "vpc" {
  name                    = "storymap-vpc"
  auto_create_subnetworks = false

  depends_on = [google_project_service.services]
}

resource "google_compute_subnetwork" "main" {
  name          = "storymap-subnet"
  region        = var.region
  network       = google_compute_network.vpc.id
  ip_cidr_range = "10.10.0.0/20"

  # Pods and Services of the VPC-native GKE cluster.
  secondary_ip_range {
    range_name    = "pods"
    ip_cidr_range = "10.20.0.0/16"
  }
  secondary_ip_range {
    range_name    = "services"
    ip_cidr_range = "10.30.0.0/20"
  }

  # Lets VMs without public IPs reach Cloud Storage, Pub/Sub, Artifact
  # Registry and Secret Manager without going through NAT.
  private_ip_google_access = true
}

# Outbound-only internet access for private GKE nodes and mysql-vm
# (Nominatim, Resend, apt packages).
resource "google_compute_router" "router" {
  name    = "storymap-router"
  region  = var.region
  network = google_compute_network.vpc.id
}

resource "google_compute_router_nat" "nat" {
  name                               = "storymap-nat"
  router                             = google_compute_router.router.name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}

# SSH only through Identity-Aware Proxy (gcloud compute ssh --tunnel-through-iap).
resource "google_compute_firewall" "iap_ssh" {
  name          = "storymap-allow-iap-ssh"
  network       = google_compute_network.vpc.id
  direction     = "INGRESS"
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# MySQL is reachable only from inside the VPC: GKE nodes and pods.
resource "google_compute_firewall" "mysql" {
  name      = "storymap-allow-mysql"
  network   = google_compute_network.vpc.id
  direction = "INGRESS"
  source_ranges = [
    google_compute_subnetwork.main.ip_cidr_range,
    google_compute_subnetwork.main.secondary_ip_range[0].ip_cidr_range,
  ]
  target_tags = ["mysql"]

  allow {
    protocol = "tcp"
    ports    = ["3306"]
  }
}
