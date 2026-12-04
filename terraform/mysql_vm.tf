locals {
  db_name = "storymap"
  db_user = "storymap"
}

resource "google_service_account" "mysql_vm" {
  account_id   = "mysql-vm"
  display_name = "mysql-vm"
}

resource "google_secret_manager_secret_iam_member" "mysql_vm_password" {
  secret_id = google_secret_manager_secret.generated["mysql-app-password"].id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.mysql_vm.email}"
}

resource "google_project_iam_member" "mysql_vm_logging" {
  for_each = toset(["roles/logging.logWriter", "roles/monitoring.metricWriter"])
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.mysql_vm.email}"
}

resource "google_compute_instance" "mysql" {
  name         = "mysql-vm"
  machine_type = "e2-medium"
  zone         = var.zone
  tags         = ["mysql", "ssh"]

  boot_disk {
    initialize_params {
      image = "ubuntu-os-cloud/ubuntu-2204-lts"
      size  = 20
      type  = "pd-balanced"
    }
  }

  # Private IP only; outbound traffic goes through Cloud NAT.
  network_interface {
    subnetwork = google_compute_subnetwork.main.id
    network_ip = var.mysql_private_ip
  }

  service_account {
    email  = google_service_account.mysql_vm.email
    scopes = ["cloud-platform"]
  }

  metadata = {
    enable-oslogin = "TRUE"
  }

  metadata_startup_script = templatefile("${path.module}/scripts/mysql-startup.sh", {
    project_id = var.project_id
    db_name    = local.db_name
    db_user    = local.db_user
  })

  allow_stopping_for_update = true
  desired_status            = var.mysql_running ? "RUNNING" : "TERMINATED"

  depends_on = [
    google_compute_router_nat.nat,
    google_secret_manager_secret_version.generated,
    google_secret_manager_secret_iam_member.mysql_vm_password,
  ]

  lifecycle {
    ignore_changes = [boot_disk[0].initialize_params[0].image]
  }
}

# Daily snapshots of the data disk, kept for 7 days.
resource "google_compute_resource_policy" "mysql_snapshots" {
  name   = "mysql-daily-snapshot"
  region = var.region

  snapshot_schedule_policy {
    schedule {
      daily_schedule {
        days_in_cycle = 1
        start_time    = "03:00"
      }
    }
    retention_policy {
      max_retention_days    = 7
      on_source_disk_delete = "APPLY_RETENTION_POLICY"
    }
  }
}

resource "google_compute_disk_resource_policy_attachment" "mysql_snapshots" {
  name = google_compute_resource_policy.mysql_snapshots.name
  disk = google_compute_instance.mysql.name # boot disk has the instance's name
  zone = var.zone
}
