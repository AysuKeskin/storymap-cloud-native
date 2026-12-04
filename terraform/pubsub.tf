# Queue between the API and the send-email function.
resource "google_pubsub_topic" "email_events" {
  name                       = "email-events"
  message_retention_duration = "86400s"

  depends_on = [google_project_service.services]
}
