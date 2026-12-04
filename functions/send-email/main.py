"""
send-email — Cloud Function (gen2), triggered by the `email-events` Pub/Sub topic.

The Django API (common.email_backend.PubSubEmailBackend) publishes one JSON
message per e-mail: {"from": str, "to": [str], "subject": str, "text": str}.
This function delivers it through the Resend HTTP API.

Retry policy: the function is deployed with retries enabled, so raising an
exception makes Pub/Sub redeliver the message. Transient failures (timeouts,
HTTP 429 and 5xx) raise; permanent failures (malformed message, other 4xx)
are logged and acknowledged so a bad message is not retried forever.
"""
import base64
import json
import logging
import os

import functions_framework
import requests

RESEND_API_URL = 'https://api.resend.com/emails'
REQUIRED_FIELDS = ('from', 'to', 'subject', 'text')

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('send-email')


class TransientError(Exception):
    """Raised to make Pub/Sub retry the message."""


def parse_message(cloud_event):
    """Return the e-mail dict from a Pub/Sub CloudEvent, or None if malformed."""
    try:
        raw = base64.b64decode(cloud_event.data['message']['data'])
        payload = json.loads(raw)
    except (KeyError, TypeError, ValueError) as exc:
        logger.error('Dropping malformed message: %s', exc)
        return None
    missing = [f for f in REQUIRED_FIELDS if not payload.get(f)]
    if missing:
        logger.error('Dropping message without %s', ', '.join(missing))
        return None
    if isinstance(payload['to'], str):
        payload['to'] = [payload['to']]
    return payload


def send(payload, api_key):
    try:
        response = requests.post(
            RESEND_API_URL,
            json={k: payload[k] for k in REQUIRED_FIELDS},
            headers={'Authorization': f'Bearer {api_key}'},
            timeout=10,
        )
    except requests.RequestException as exc:
        raise TransientError(f'Resend request failed: {exc}') from exc

    if response.status_code == 429 or response.status_code >= 500:
        raise TransientError(f'Resend returned {response.status_code}')
    if response.status_code >= 400:
        logger.error('Resend rejected e-mail to %s: %s %s',
                     payload['to'], response.status_code, response.text[:300])
        return False
    logger.info('Sent "%s" to %s', payload['subject'], payload['to'])
    return True


@functions_framework.cloud_event
def handle(cloud_event):
    payload = parse_message(cloud_event)
    if payload is None:
        return
    api_key = os.environ.get('RESEND_API_KEY', '').strip()
    if not api_key.startswith('re_'):
        # Missing, or still the placeholder Terraform creates. Retrying will not
        # help until a real key is added to Secret Manager, so drop the message.
        logger.error('RESEND_API_KEY is not configured; dropping e-mail to %s', payload['to'])
        return
    send(payload, api_key)
