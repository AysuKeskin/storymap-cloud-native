# Base settings — shared across all environments
from datetime import timedelta
from pathlib import Path

import environ

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# django-environ setup
env = environ.Env()
environ.Env.read_env(BASE_DIR / '.env')

SECRET_KEY = env('SECRET_KEY')

DEBUG = False

ALLOWED_HOSTS = []

# Application definition
DJANGO_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
]

THIRD_PARTY_APPS = [
    'corsheaders',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'django_filters',
    'drf_spectacular',
]

LOCAL_APPS = [
    'apps.users',
    'apps.stories',
    'apps.tags',
    'apps.media',
    'apps.interactions',
    'apps.reports',
    'apps.notifications',
    'apps.gamification',
    'apps.geocoding',
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    'common.middleware.HealthCheckMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': env('DB_NAME'),
        'USER': env('DB_USER'),
        'PASSWORD': env('DB_PASSWORD'),
        'HOST': env('DB_HOST', default='127.0.0.1'),
        'PORT': env('DB_PORT', default='3306'),
        'OPTIONS': {
            'charset': 'utf8mb4',
        },
    }
}

# Custom user model
AUTH_USER_MODEL = 'users.User'

# Password hashing — Argon2 first (NIST SP 800-63B), PBKDF2 as legacy fallback.
# Existing PBKDF2 hashes are transparently re-hashed to Argon2 on next successful login.
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
]

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Email — provider: Resend
# Production uses ResendEmailBackend (HTTP API, port 443 — never blocked by cloud hosts).
# Development uses the console backend (overridden in development.py).
# Set EMAIL_BACKEND=common.email_backend.ResendEmailBackend and RESEND_API_KEY=re_...
# in production. SMTP settings below are kept for local Mailpit dev catcher only.
EMAIL_BACKEND = env('EMAIL_BACKEND', default='django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = env('EMAIL_HOST', default='smtp.resend.com')
EMAIL_PORT = env.int('EMAIL_PORT', default=465)
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='resend')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')
EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=False)
EMAIL_USE_SSL = env.bool('EMAIL_USE_SSL', default=True)
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default='Local History Story Map <noreply@yourdomain.example>')
RESEND_API_KEY = env('RESEND_API_KEY', default='')

FRONTEND_URL = env('FRONTEND_URL', default='http://localhost:5173')

# Nominatim geocoding proxy
NOMINATIM_CONTACT_EMAIL = env('NOMINATIM_CONTACT_EMAIL')

# URL prefix for every Django route. Empty for local dev and the nginx setup,
# which strips /api/ itself. On GKE the Ingress cannot rewrite paths, so the
# deployment sets API_URL_PREFIX=api/ and Django serves /api/... directly.
API_URL_PREFIX = env('API_URL_PREFIX', default='')

# Cache — shared Redis when REDIS_URL is set (GKE), per-process memory otherwise.
REDIS_URL = env('REDIS_URL', default='')
if REDIS_URL:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': REDIS_URL,
            'TIMEOUT': 300,
        }
    }

# Seconds that public story list responses (map / feed / timeline) stay in the
# cache. 0 disables response caching; used to switch the cache off in the
# cache-on vs cache-off Locust experiment.
STORY_CACHE_TTL = env.int('STORY_CACHE_TTL', default=0)

# The make-thumbnail Cloud Function writes a resized copy of every JPEG/PNG
# upload to `thumbnails/<original path>` in the media bucket. When enabled, the
# API also returns that URL so list views can load the small image. Only
# production on Cloud Storage turns this on; elsewhere no thumbnails exist.
THUMBNAILS_ENABLED = env.bool('THUMBNAILS_ENABLED', default=False)
THUMBNAIL_PREFIX = 'thumbnails/'

# Pub/Sub e-mail: used by common.email_backend.PubSubEmailBackend.
GCP_PROJECT_ID = env('GCP_PROJECT_ID', default='')
EMAIL_PUBSUB_TOPIC = env('EMAIL_PUBSUB_TOPIC', default='email-events')

# Static files
STATIC_URL = '/' + API_URL_PREFIX + 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Media files
MEDIA_URL = '/media/'
MEDIA_ROOT = env('MEDIA_ROOT', default=str(BASE_DIR / 'media'))

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Django REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'EXCEPTION_HANDLER': 'common.exceptions.custom_exception_handler',
    # Behind the GKE load balancer REMOTE_ADDR is the load balancer, so rate
    # limits must use X-Forwarded-For, which Google sets to
    # "<client>, <load balancer>". NUM_PROXIES=2 picks the client entry.
    # Unset (None) = use REMOTE_ADDR, as in local development.
    'NUM_PROXIES': env.int('NUM_PROXIES', default=None),
    # Rate limiting (RFC 6585 — 429 Too Many Requests)
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        # Overridable so the load tests (one Locust VM = one client IP) are not
        # cut off by the per-IP guest limit.
        'anon': env('THROTTLE_ANON', default='60/minute'),
        'user': env('THROTTLE_USER', default='300/minute'),
        # Brute-force protection per client IP; raised only for load tests.
        'login': env('THROTTLE_LOGIN', default='10/minute'),
        'password_reset': '5/minute',
        'verify_email': '10/minute',
    },
}

# SimpleJWT
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'AUTH_TOKEN_CLASSES': ('rest_framework_simplejwt.tokens.AccessToken',),
    'TOKEN_BLACKLIST_ENABLED': True,
}

# API documentation
SPECTACULAR_SETTINGS = {
    'TITLE': 'Story Map API Documentation',
    'DESCRIPTION': """
API for the Story Map platform.

## How to authenticate

Some endpoints require a JWT access token. To obtain one:

1. Find **POST /auth/login/** below and click **Try it out**.
2. Enter your `email` and `password`, then click **Execute**.
3. Copy the `access` value from the response body.
4. Click the **Authorize** button at the top of this page.
5. In the **Value** field paste **only the token** (do NOT type "Bearer", Swagger adds it automatically) and click **Authorize**.

Access tokens expire after **15 minutes**. Use **POST /auth/token/refresh/** with your `refresh` token to get a new one.
""",
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'SORT_OPERATIONS': False,
    'ENUM_NAME_MAPPING': {
        'Status6b8Enum': 'StoryStatus',
    },
    # Global security enables Swagger UI to send the JWT token on all requests.
    'SECURITY': [{'jwtAuth': []}],
}
