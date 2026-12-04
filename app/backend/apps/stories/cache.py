"""
Response cache for the public story read endpoints (map, feed, timeline).

These are the hottest endpoints and return the same data to every anonymous
visitor, so their JSON body is cached in the shared Redis cache, keyed by the
full request path (query string included). Authenticated feed requests are not
cached because they carry per-user fields (liked / saved).

Invalidation: every key embeds a version number that is bumped whenever a
Story or MediaItem changes (see signals.py), so new stories appear at once
instead of after the TTL. The TTL (settings.STORY_CACHE_TTL) only bounds how
long stale keys stay in Redis. A TTL of 0 disables caching entirely.
"""
import hashlib

from django.conf import settings
from django.core.cache import cache

_VERSION_KEY = 'stories:cache-version'


def _version():
    version = cache.get(_VERSION_KEY)
    if version is None:
        cache.add(_VERSION_KEY, 1, timeout=None)
        version = cache.get(_VERSION_KEY, 1)
    return version


def bump_version():
    """Invalidate every cached story response."""
    if settings.STORY_CACHE_TTL <= 0:
        return
    try:
        cache.incr(_VERSION_KEY)
    except ValueError:  # key missing (evicted or never set)
        cache.set(_VERSION_KEY, 1, timeout=None)


def cached_data(request, name, build):
    """
    Return the cached response body for this request, or call build() and
    cache its result. build() must return JSON-serialisable data.
    """
    ttl = settings.STORY_CACHE_TTL
    if ttl <= 0:
        return build()
    digest = hashlib.md5(request.get_full_path().encode()).hexdigest()
    key = f'stories:{name}:v{_version()}:{digest}'
    data = cache.get(key)
    if data is None:
        data = build()
        cache.set(key, data, timeout=ttl)
    return data
