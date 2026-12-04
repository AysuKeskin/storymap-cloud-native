# Cloud Functions

Two Cloud Functions (gen2, Python 3.12), deployed by Terraform
(`terraform/functions.tf`). Both take work off the API's request path.

| Function | Trigger | What it does |
|---|---|---|
| `send-email` | Pub/Sub topic `email-events` | The API (`common.email_backend.PubSubEmailBackend`) publishes `{"from", "to", "subject", "text"}`; the function sends it through the Resend API. Timeouts, 429 and 5xx raise so Pub/Sub retries; malformed messages and other 4xx are logged and dropped. |
| `make-thumbnail` | Cloud Storage `object.v1.finalized` on the media bucket | For each JPEG/PNG upload writes a max 400×400 copy to `thumbnails/<original path>`. Skips its own `thumbnails/` output. |

`send-email` reads `RESEND_API_KEY` from Secret Manager (`resend-api-key`).
Until a real key (`re_...`) is stored it drops messages with an error log;
see `terraform/README.md` for how to set it.

## Tests

```bash
cd functions/send-email     && pip install -r requirements.txt pytest && python -m pytest
cd functions/make-thumbnail && pip install -r requirements.txt pytest && python -m pytest
```

## Manual checks after deploy

```bash
# Thumbnail
gcloud storage cp photo.jpg gs://cmpe-cloud-assignment-media/stories/test/photo.jpg
gcloud storage ls gs://cmpe-cloud-assignment-media/thumbnails/stories/test/

# E-mail
gcloud pubsub topics publish email-events \
  --message='{"from":"StoryMap <noreply@your-domain>","to":["you@example.com"],"subject":"Test","text":"Hello"}'

# Logs
gcloud functions logs read make-thumbnail --region us-central1 --limit 20
gcloud functions logs read send-email --region us-central1 --limit 20
```
