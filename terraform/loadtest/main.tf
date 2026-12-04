# Load generator in a SEPARATE project (partner's free-trial account), so it
# does not take vCPUs from the system under test and reaches it only through
# the public load balancer, like real users. Local state: run it from the
# machine of the account that owns the project.
terraform {
  required_version = ">= 1.6"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 6.0"
    }
  }
}

variable "project_id" {
  type = string
}

variable "zone" {
  type    = string
  default = "us-central1-a"
}

variable "machine_type" {
  description = "4 vCPUs: one Locust master + 3 workers."
  type        = string
  default     = "e2-standard-4"
}

variable "spot" {
  description = "Spot VM (cheaper). Needs PREEMPTIBLE_CPUS quota > 0."
  type        = bool
  default     = false
}

provider "google" {
  project = var.project_id
  zone    = var.zone
}

resource "google_project_service" "compute" {
  service            = "compute.googleapis.com"
  disable_on_destroy = false
}

# SSH and the Locust web UI only through Identity-Aware Proxy:
#   gcloud compute ssh locust-vm --tunnel-through-iap -- -L 8089:localhost:8089
resource "google_compute_firewall" "iap" {
  name          = "locust-allow-iap"
  network       = "default"
  direction     = "INGRESS"
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["locust"]

  allow {
    protocol = "tcp"
    ports    = ["22", "8089"]
  }

  depends_on = [google_project_service.compute]
}

resource "google_compute_instance" "locust" {
  name         = "locust-vm"
  machine_type = var.machine_type
  tags         = ["locust"]

  boot_disk {
    initialize_params {
      image = "ubuntu-os-cloud/ubuntu-2204-lts"
      size  = 20
    }
  }

  # Ephemeral public IP for outbound traffic to the system's load balancer.
  # No inbound port is open to the internet (see firewall above).
  network_interface {
    network = "default"
    access_config {}
  }

  scheduling {
    provisioning_model          = var.spot ? "SPOT" : "STANDARD"
    preemptible                 = var.spot
    automatic_restart           = !var.spot
    instance_termination_action = var.spot ? "STOP" : null
  }

  metadata = {
    enable-oslogin = "TRUE"
  }

  metadata_startup_script = <<-EOT
    #!/bin/bash
    set -e
    if ! command -v locust >/dev/null; then
      apt-get update -q
      DEBIAN_FRONTEND=noninteractive apt-get install -y -q python3-pip git
      pip3 install 'locust==2.*' pandas matplotlib
    fi
    # Many concurrent users need many open sockets.
    echo '* soft nofile 65535' >  /etc/security/limits.d/locust.conf
    echo '* hard nofile 65535' >> /etc/security/limits.d/locust.conf
  EOT

  depends_on = [google_project_service.compute]
}

output "ssh" {
  value = "gcloud compute ssh locust-vm --zone ${var.zone} --project ${var.project_id} --tunnel-through-iap -- -L 8089:localhost:8089"
}

output "stop" {
  description = "Stop the VM between experiments (disk is kept, CPU billing stops)."
  value       = "gcloud compute instances stop locust-vm --zone ${var.zone} --project ${var.project_id}"
}
