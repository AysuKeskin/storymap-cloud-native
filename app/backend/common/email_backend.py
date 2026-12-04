import logging

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)

_RESEND_API_URL = 'https://api.resend.com/emails'


class ResendEmailBackend(BaseEmailBackend):
    """
    Django email backend that delivers via the Resend HTTP API (port 443).

    Requires RESEND_API_KEY in settings. Use this instead of the SMTP backend
    on hosts that block outbound SMTP ports (465/587), such as DigitalOcean droplets.

    Configuration in .env.prod:
        EMAIL_BACKEND=common.email_backend.ResendEmailBackend
        RESEND_API_KEY=re_...
    """

    def send_messages(self, email_messages):
        api_key = getattr(settings, 'RESEND_API_KEY', '')
        if not api_key:
            if self.fail_silently:
                return 0
            raise ValueError(
                'RESEND_API_KEY is not configured. '
                'Set it in your environment to enable email delivery.'
            )

        sent = 0
        for message in email_messages:
            try:
                response = requests.post(
                    _RESEND_API_URL,
                    json={
                        'from': message.from_email,
                        'to': message.to,
                        'subject': message.subject,
                        'text': message.body,
                    },
                    headers={
                        'Authorization': f'Bearer {api_key}',
                        'Content-Type': 'application/json',
                    },
                    timeout=10,
                )
                response.raise_for_status()
                sent += 1
            except Exception as exc:
                if not self.fail_silently:
                    raise
                logger.error('Resend delivery failed for %s: %s', message.to, exc)

        return sent


class PubSubEmailBackend(BaseEmailBackend):
    """
    Django email backend that hands messages to a Pub/Sub topic instead of
    sending them inline.

    The API only publishes a small JSON message and returns; the send-email
    Cloud Function subscribed to the topic delivers it through Resend. A slow
    or failing mail provider therefore never slows down API requests, and
    Pub/Sub retries delivery on failure.

    Configuration (Kubernetes ConfigMap):
        EMAIL_BACKEND=common.email_backend.PubSubEmailBackend
        GCP_PROJECT_ID=<project>
        EMAIL_PUBSUB_TOPIC=email-events
    Credentials come from Workload Identity.
    """

    _publisher = None  # one client per process; it is thread-safe

    @classmethod
    def _get_publisher(cls):
        if cls._publisher is None:
            from google.cloud import pubsub_v1
            cls._publisher = pubsub_v1.PublisherClient()
        return cls._publisher

    def send_messages(self, email_messages):
        import json

        project = getattr(settings, 'GCP_PROJECT_ID', '')
        topic = getattr(settings, 'EMAIL_PUBSUB_TOPIC', '')
        if not project or not topic:
            if self.fail_silently:
                return 0
            raise ValueError('GCP_PROJECT_ID and EMAIL_PUBSUB_TOPIC must be set.')

        publisher = self._get_publisher()
        topic_path = publisher.topic_path(project, topic)
        sent = 0
        for message in email_messages:
            payload = {
                'from': message.from_email,
                'to': list(message.to),
                'subject': message.subject,
                'text': message.body,
            }
            try:
                publisher.publish(topic_path, json.dumps(payload).encode('utf-8')).result(timeout=10)
                sent += 1
            except Exception as exc:
                if not self.fail_silently:
                    raise
                logger.error('Pub/Sub publish failed for %s: %s', message.to, exc)
        return sent
