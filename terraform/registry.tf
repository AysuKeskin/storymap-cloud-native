resource "google_artifact_registry_repository" "images" {
  repository_id = "storymap"
  location      = var.region
  format        = "DOCKER"
  description   = "api and frontend images"

  # Keep storage small: only the 5 most recent versions of each image.
  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = 5
    }
  }
  cleanup_policies {
    id     = "delete-old"
    action = "DELETE"
    condition {
      older_than = "86400s"
    }
  }

  depends_on = [google_project_service.services]
}

# Public entry point used by the GKE Ingress.
resource "google_compute_global_address" "ingress" {
  name = "storymap-ip"

  depends_on = [google_project_service.services]
}
