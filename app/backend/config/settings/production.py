from .base import *

# ── Hosts & CORS ──────────────────────────────────────────────────────────────

ALLOWED_HOSTS = env.list('ALLOWED_HOSTS')

# Only the deployed frontend origin may make cross-origin requests.
CORS_ALLOWED_ORIGINS = env.list('CORS_ALLOWED_ORIGINS')

# ── Static files ──────────────────────────────────────────────────────────────

# WhiteNoise serves Django's own static files (/static/) efficiently.
# Explicitly reconstruct the list so the position is clear and not tied to
# the index of any particular middleware in base.py.
MIDDLEWARE = [
    'common.middleware.HealthCheckMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
] + MIDDLEWARE[2:]
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# ── Media files ───────────────────────────────────────────────────────────────

# On GKE uploads go to a Cloud Storage bucket so API pods stay stateless.
# Credentials come from Workload Identity; no key file is needed. Objects are
# publicly readable (bucket-level IAM), so plain URLs are returned instead of
# signed ones. Without GS_BUCKET_NAME the local MEDIA_ROOT is used, as in the
# Docker Compose deployment.
GS_BUCKET_NAME = env('GS_BUCKET_NAME', default='')
if GS_BUCKET_NAME:
    DEFAULT_FILE_STORAGE = 'storages.backends.gcloud.GoogleCloudStorage'
    GS_QUERYSTRING_AUTH = False
    GS_DEFAULT_ACL = None  # uniform bucket-level access
    GS_FILE_OVERWRITE = False
    MEDIA_URL = f'https://storage.googleapis.com/{GS_BUCKET_NAME}/'
    THUMBNAILS_ENABLED = env.bool('THUMBNAILS_ENABLED', default=True)

# ── Security headers ──────────────────────────────────────────────────────────

# Django runs behind nginx which terminates SSL; this header tells Django the
# original request was HTTPS so it sets secure cookies and enforces redirects.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Instruct browsers to always use HTTPS for this domain for 1 year.
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True

# ── Error tracking ────────────────────────────────────────────────────────────

SENTRY_DSN = env('SENTRY_DSN', default='')
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration
    sentry_sdk.init(dsn=SENTRY_DSN, integrations=[DjangoIntegration()])
