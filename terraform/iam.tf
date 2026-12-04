data "google_project" "this" {}

# ── API pods (Workload Identity: KSA storymap/api -> GSA api) ────────────────
resource "google_service_account" "api" {
  account_id   = "storymap-api"
  display_name = "StoryMap API pods"
}

resource "google_storage_bucket_iam_member" "api_media" {
  bucket = google_storage_bucket.media.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.api.email}"
}

resource "google_pubsub_topic_iam_member" "api_publish" {
  topic  = google_pubsub_topic.email_events.id
  role   = "roles/pubsub.publisher"
  member = "serviceAccount:${google_service_account.api.email}"
}

resource "google_service_account_iam_member" "api_workload_identity" {
  service_account_id = google_service_account.api.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.project_id}.svc.id.goog[storymap/api]"

  # The identity pool exists only once the cluster has been created.
  depends_on = [google_container_cluster.main]
}

# ── Cloud Functions runtime ───────────────────────────────────────────────────
resource "google_service_account" "functions" {
  account_id   = "storymap-functions"
  display_name = "StoryMap Cloud Functions"
}

resource "google_storage_bucket_iam_member" "functions_media" {
  bucket = google_storage_bucket.media.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.functions.email}"
}

resource "google_secret_manager_secret_iam_member" "functions_resend" {
  secret_id = google_secret_manager_secret.resend_api_key.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.functions.email}"
}

resource "google_project_iam_member" "functions" {
  for_each = toset([
    "roles/eventarc.eventReceiver", # receive Eventarc events
    "roles/run.invoker",            # Eventarc/Pub/Sub push invokes the function
    "roles/logging.logWriter",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.functions.email}"
}

# ── Cloud Functions build (Cloud Build) ───────────────────────────────────────
resource "google_service_account" "functions_build" {
  account_id   = "storymap-functions-build"
  display_name = "Builds the Cloud Functions"
}

resource "google_project_iam_member" "functions_build" {
  for_each = toset([
    "roles/cloudbuild.builds.builder",
    "roles/logging.logWriter",
    "roles/artifactregistry.writer",
    "roles/storage.objectViewer",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.functions_build.email}"
}

# ── Google service agents ─────────────────────────────────────────────────────
# Cloud Storage publishes object events to Pub/Sub for the Eventarc trigger.
data "google_storage_project_service_account" "gcs" {
  depends_on = [google_project_service.services]
}

resource "google_project_iam_member" "gcs_pubsub" {
  project = var.project_id
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${data.google_storage_project_service_account.gcs.email_address}"
}

# Eventarc and Pub/Sub service agents are created lazily by Google, which
# makes the first function deploy in a new project fail. Create them up front
# and grant the roles the triggers need.
resource "google_project_service_identity" "agents" {
  provider = google-beta
  for_each = toset(["eventarc.googleapis.com", "pubsub.googleapis.com"])
  project  = var.project_id
  service  = each.value

  depends_on = [google_project_service.services]
}

resource "google_project_iam_member" "eventarc_agent" {
  project = var.project_id
  role    = "roles/eventarc.serviceAgent"
  member  = google_project_service_identity.agents["eventarc.googleapis.com"].member
}

# Pub/Sub mints OIDC tokens to push events to the function.
resource "google_project_iam_member" "pubsub_agent_token" {
  project = var.project_id
  role    = "roles/iam.serviceAccountTokenCreator"
  member  = google_project_service_identity.agents["pubsub.googleapis.com"].member
}

# Trigger validation checks that the trigger's service account may use the project.
resource "google_project_iam_member" "functions_service_usage" {
  project = var.project_id
  role    = "roles/serviceusage.serviceUsageConsumer"
  member  = "serviceAccount:${google_service_account.functions.email}"
}
