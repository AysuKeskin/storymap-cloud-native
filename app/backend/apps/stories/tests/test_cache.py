"""Tests for the public story response cache (apps/stories/cache.py)."""
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.stories.models import Story
from apps.stories.tests.test_views import make_story

MAP_URL = '/stories/map/'
FEED_URL = '/stories/feed/'
TIMELINE_URL = '/stories/timeline/'


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    return APIClient()


def _count_map(client, url=MAP_URL):
    return len(client.get(url).data['features'])


@pytest.mark.django_db
class TestStoryCacheDisabled:
    def test_ttl_zero_never_caches(self, client):
        make_story()
        assert _count_map(client) == 1
        # Bypass signals so only a disabled cache can explain the fresh result.
        Story.objects.bulk_create([Story(**{**_story_fields(), 'title': 'Second'})])
        assert _count_map(client) == 2


@pytest.fixture
def cache_on(settings):
    settings.STORY_CACHE_TTL = 60


@pytest.mark.django_db
@pytest.mark.usefixtures('cache_on')
class TestStoryCacheEnabled:
    def test_repeated_request_is_served_from_cache(self, client):
        make_story()
        assert _count_map(client) == 1
        # bulk_create sends no post_save signal, so the cache is not invalidated.
        Story.objects.bulk_create([Story(**{**_story_fields(), 'title': 'Second'})])
        assert _count_map(client) == 1

    def test_different_query_strings_use_different_keys(self, client):
        make_story(year=1950)
        assert _count_map(client, MAP_URL + '?year_from=1900') == 1
        assert _count_map(client, MAP_URL + '?year_from=2000') == 0

    def test_saving_a_story_invalidates_the_cache(self, client):
        make_story()
        assert _count_map(client) == 1
        make_story(title='Second')
        assert _count_map(client) == 2

    def test_deleting_a_story_invalidates_the_cache(self, client):
        story = make_story()
        assert _count_map(client) == 1
        story.delete()
        assert _count_map(client) == 0

    def test_timeline_is_cached(self, client):
        make_story()
        assert client.get(TIMELINE_URL).data['count'] == 1
        Story.objects.bulk_create([Story(**{**_story_fields(), 'title': 'Second'})])
        assert client.get(TIMELINE_URL).data['count'] == 1

    def test_guest_feed_is_cached(self, client):
        make_story()
        assert client.get(FEED_URL).data['count'] == 1
        Story.objects.bulk_create([Story(**{**_story_fields(), 'title': 'Second'})])
        assert client.get(FEED_URL).data['count'] == 1

    def test_authenticated_feed_is_not_cached(self, client, user):
        make_story()
        client.force_authenticate(user=user)
        assert client.get(FEED_URL).data['count'] == 1
        Story.objects.bulk_create([Story(**{**_story_fields(), 'title': 'Second'})])
        assert client.get(FEED_URL).data['count'] == 2


def _story_fields():
    return dict(
        title='Test Story',
        narrative='A narrative about the place.',
        location_lat='41.0',
        location_lng='28.9',
        location_name='Istanbul',
        time_type=Story.TIME_EXACT,
        year=1950,
        status=Story.STATUS_PUBLISHED,
    )
