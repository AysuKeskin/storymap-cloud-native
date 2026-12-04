locals {
  functions = {
    "send-email"     = "${path.module}/../functions/send-email"
    "make-thumbnail" = "${path.module}/../functions/make-thumbnail"
  }
}

data "archive_file" "functions" {
  for_each    = local.functions
  type        = "zip"
  source_dir  = each.value
  output_path = "${path.module}/.build/${each.key}.zip"
  excludes    = ["test_main.py", "__pycache__", ".pytest_cache"]
}

# The object name contains the zip hash, so a code change redeploys the function.
resource "google_storage_bucket_object" "functions" {
  for_each = local.functions
  bucket   = google_storage_bucket.functions_src.name
  name     = "${each.key}-${data.archive_file.functions[each.key].output_md5}.zip"
  source   = data.archive_file.functions[each.key].output_path
}

resource "google_cloudfunctions2_function" "send_email" {
  name        = "send-email"
  location    = var.region
  description = "Delivers e-mails queued on the email-events topic through Resend."

  build_config {
    runtime         = "python312"
    entry_point     = "handle"
    service_account = google_service_account.functions_build.id
    source {
      storage_source {
        bucket = google_storage_bucket.functions_src.name
        object = google_storage_bucket_object.functions["send-email"].name
      }
    }
  }

  service_config {
    available_memory      = "256M"
    timeout_seconds       = 60
    max_instance_count    = 3
    service_account_email = google_service_account.functions.email
    ingress_settings      = "ALLOW_INTERNAL_ONLY"

    secret_environment_variables {
      key        = "RESEND_API_KEY"
      project_id = var.project_id
      secret     = google_secret_manager_secret.resend_api_key.secret_id
      version    = "latest"
    }
  }

  event_trigger {
    trigger_region        = var.region
    event_type            = "google.cloud.pubsub.topic.v1.messagePublished"
    pubsub_topic          = google_pubsub_topic.email_events.id
    retry_policy          = "RETRY_POLICY_RETRY"
    service_account_email = google_service_account.functions.email
  }

  depends_on = [
    google_project_iam_member.eventarc_agent,
    google_project_iam_member.pubsub_agent_token,
    google_project_iam_member.functions_service_usage,
    google_project_iam_member.functions,
    google_project_iam_member.functions_build,
    google_secret_manager_secret_iam_member.functions_resend,
    google_secret_manager_secret_version.resend_placeholder,
  ]
}

resource "google_cloudfunctions2_function" "make_thumbnail" {
  name        = "make-thumbnail"
  location    = var.region
  description = "Writes thumbnails/<path> for every image uploaded to the media bucket."

  build_config {
    runtime         = "python312"
    entry_point     = "handle"
    service_account = google_service_account.functions_build.id
    source {
      storage_source {
        bucket = google_storage_bucket.functions_src.name
        object = google_storage_bucket_object.functions["make-thumbnail"].name
      }
    }
  }

  service_config {
    available_memory      = "512M"
    timeout_seconds       = 60
    max_instance_count    = 5
    service_account_email = google_service_account.functions.email
    ingress_settings      = "ALLOW_INTERNAL_ONLY"
  }

  event_trigger {
    trigger_region        = var.region
    event_type            = "google.cloud.storage.object.v1.finalized"
    retry_policy          = "RETRY_POLICY_DO_NOT_RETRY"
    service_account_email = google_service_account.functions.email
    event_filters {
      attribute = "bucket"
      value     = google_storage_bucket.media.name
    }
  }

  depends_on = [
    google_project_iam_member.eventarc_agent,
    google_project_iam_member.pubsub_agent_token,
    google_project_iam_member.functions_service_usage,
    google_project_iam_member.functions,
    google_project_iam_member.functions_build,
    google_project_iam_member.gcs_pubsub,
  ]
}
