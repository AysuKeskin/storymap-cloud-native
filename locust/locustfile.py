"""
Locust load test for Local History Story Map on GKE.

Two user types, modelled on how the web client is used:

* Visitor (70 %) — not logged in. Opens the map for a city, scrolls the feed
  and timeline, opens stories, reads comments, sometimes searches.
* Member (30 %) — logged in with one of the seeded load-test accounts. Same
  browsing (feed is personalised, so never cached) plus likes, comments,
  notifications and, rarely, publishing a story.

Query parameters (city bounding boxes, pages, year ranges, search words) are
randomised so that the Redis cache sees a realistic mix of hits and misses
instead of one hot key.

Environment:
  LOCUST_PASSWORD    password of the seeded users (manage.py seed_loadtest)
  LOCUST_USER_POOL   number of seeded users (default 200)
  MEMBER_WEIGHT      share of Member users, 0-10 (default 3)

Run (see README.md for the experiments):
  locust -f locustfile.py,shapes/step_load.py --host http://<ingress-ip>
"""
import itertools
import os
import random
import time

import requests
from locust import HttpUser, between, events, task

API = '/api'
PASSWORD = os.environ.get('LOCUST_PASSWORD', '')
USER_POOL = int(os.environ.get('LOCUST_USER_POOL', '200'))
MEMBER_WEIGHT = int(os.environ.get('MEMBER_WEIGHT', '3'))

# Same cities and vocabulary as seed_loadtest, so filters and searches hit data.
CITIES = {
    'Istanbul': (41.0082, 28.9784), 'Ankara': (39.9334, 32.8597), 'Izmir': (38.4237, 27.1428),
    'Bursa': (40.1885, 29.0610), 'Konya': (37.8746, 32.4932), 'Trabzon': (41.0027, 39.7168),
    'Gaziantep': (37.0662, 37.3833), 'Antalya': (36.8969, 30.7133), 'Edirne': (41.6771, 26.5557),
}
CITY_WEIGHTS = [40, 12, 10, 7, 6, 5, 5, 5, 4]
SEARCH_WORDS = ['mosque', 'bazaar', 'harbor', 'bridge', 'fountain', 'library', 'station',
                'castle', 'bakery', 'earthquake', 'ferry', 'wedding', 'grandmother', 'fire']
TAGS = ['architecture', 'art', 'childhood', 'culture', 'daily-life', 'religion', 'war',
        'food', 'history']

STORY_IDS = []
_account_numbers = itertools.count()


@events.test_start.add_listener
def load_story_ids(environment, **_):
    """Fetch the ids of published stories once, so tasks can open real stories."""
    host = environment.host or ''
    try:
        page, ids = 1, []
        while page <= 30:
            r = requests.get(f'{host}{API}/stories/timeline/', params={'page': page, 'page_size': 100},
                             timeout=30)
            if r.status_code != 200:
                break
            data = r.json()
            ids += [s['id'] for s in data['results']]
            if not data.get('next'):
                break
            page += 1
        STORY_IDS[:] = ids
    except requests.RequestException as exc:
        print(f'Could not load story ids: {exc}')
    print(f'Loaded {len(STORY_IDS)} story ids')


def city_bbox():
    lat, lng = random.choices(list(CITIES.values()), weights=CITY_WEIGHTS)[0]
    half = random.choice([0.05, 0.1, 0.2, 0.4])  # zoom level
    return {'lat_min': round(lat - half, 4), 'lat_max': round(lat + half, 4),
            'lng_min': round(lng - half, 4), 'lng_max': round(lng + half, 4)}


def year_filter():
    if random.random() < 0.7:
        return {}
    start = random.randrange(1300, 2000, 50)
    return {'year_from': start, 'year_to': start + random.choice([50, 100, 200])}


def page_number(filtered):
    # Users mostly stay on the first pages. Filtered lists are short, and the
    # web client never asks for a page past the end (that would be a 404).
    if filtered:
        return random.choices([1, 2], weights=[80, 20])[0]
    return random.choices([1, 2, 3, 4, 5], weights=[50, 20, 12, 10, 8])[0]


def story_id():
    return random.choice(STORY_IDS) if STORY_IDS else 1


class Browsing:
    """Read-only tasks shared by both user types."""

    def open_map(self):
        self.client.get(f'{API}/stories/map/', params={**city_bbox(), **year_filter()},
                        name='/api/stories/map/')

    def scroll_feed(self):
        params = {'sort_by': random.choice(['recent', 'recent', 'popular']), **year_filter()}
        if random.random() < 0.2:
            params['tags'] = random.choice(TAGS)
        params['page'] = page_number(filtered=len(params) > 1)
        self.client.get(f'{API}/stories/feed/', params=params, name='/api/stories/feed/')

    def scroll_timeline(self):
        params = year_filter()
        params['page'] = page_number(filtered=bool(params))
        self.client.get(f'{API}/stories/timeline/', params=params, name='/api/stories/timeline/')

    def read_story(self):
        sid = story_id()
        self.client.get(f'{API}/stories/{sid}/', name='/api/stories/[id]/')
        if random.random() < 0.5:
            self.client.get(f'{API}/stories/{sid}/comments/', name='/api/stories/[id]/comments/')

    def search(self):
        self.client.get(f'{API}/stories/search/', params={'q': random.choice(SEARCH_WORDS)},
                        name='/api/stories/search/')

    def list_tags(self):
        self.client.get(f'{API}/tags/', name='/api/tags/')


class Visitor(Browsing, HttpUser):
    weight = 10 - MEMBER_WEIGHT
    wait_time = between(2, 6)  # think time between page views

    def on_start(self):
        self.client.get('/', name='/ (frontend)')  # the React app shell

    @task(4)
    def t_map(self): self.open_map()

    @task(3)
    def t_feed(self): self.scroll_feed()

    @task(2)
    def t_timeline(self): self.scroll_timeline()

    @task(3)
    def t_story(self): self.read_story()

    @task(1)
    def t_search(self): self.search()

    @task(1)
    def t_tags(self): self.list_tags()


class Member(Browsing, HttpUser):
    weight = MEMBER_WEIGHT
    wait_time = between(2, 6)

    def on_start(self):
        n = next(_account_numbers) % USER_POOL
        self.email = f'loadtest{n:04d}@storymap.test'
        self.login()

    def login(self):
        with self.client.post(f'{API}/auth/login/', json={'email': self.email, 'password': PASSWORD},
                              name='/api/auth/login/', catch_response=True) as r:
            if r.status_code == 200:
                self.client.headers['Authorization'] = f"Bearer {r.json()['access']}"
                self.logged_in_at = time.monotonic()
            else:
                r.failure(f'login failed: {r.status_code}')

    def fresh_token(self):
        # Access tokens live 15 minutes; log in again before they expire so a
        # long run (E1 is 18 min) does not count expired tokens as 401 errors.
        if time.monotonic() - getattr(self, 'logged_in_at', 0) > 13 * 60:
            self.login()

    def on_401(self, response):
        if response.status_code == 401:  # access token expired (15 min)
            self.login()

    @task(4)
    def t_map(self):
        self.fresh_token()
        self.open_map()

    @task(4)
    def t_feed(self):
        self.fresh_token()
        self.scroll_feed()  # personalised, never cached

    @task(3)
    def t_story(self):
        self.fresh_token()
        self.read_story()

    @task(1)
    def t_timeline(self):
        self.fresh_token()
        self.scroll_timeline()

    @task(1)
    def t_search(self):
        self.fresh_token()
        self.search()

    @task(2)
    def like_story(self):
        self.fresh_token()
        sid = story_id()
        with self.client.post(f'{API}/stories/{sid}/like/', name='/api/stories/[id]/like/ POST',
                              catch_response=True) as r:
            # 400 = already liked (seeded likes); a normal outcome, not a server error.
            if r.status_code == 400:
                r.success()
        self.on_401(r)
        if r.status_code == 201 and random.random() < 0.5:
            self.client.delete(f'{API}/stories/{sid}/like/', name='/api/stories/[id]/like/ DELETE')

    @task(1)
    def comment(self):
        self.fresh_token()
        r = self.client.post(f'{API}/stories/{story_id()}/comments/',
                             json={'text': random.choice(['Beautiful memory.', 'I was there too!',
                                                          'My grandfather told me the same story.'])},
                             name='/api/stories/[id]/comments/ POST')
        self.on_401(r)

    @task(1)
    def notifications(self):
        self.fresh_token()
        self.on_401(self.client.get(f'{API}/notifications/', name='/api/notifications/'))

    @task(1)
    def profile(self):
        self.fresh_token()
        self.on_401(self.client.get(f'{API}/users/me/', name='/api/users/me/'))

    @task(1)
    def publish_story(self):
        self.fresh_token()
        if random.random() > 0.2:  # ~1 in 100 member actions publishes
            return
        lat, lng = random.choices(list(CITIES.values()), weights=CITY_WEIGHTS)[0]
        word = random.choice(SEARCH_WORDS)
        r = self.client.post(f'{API}/stories/', name='/api/stories/ POST', json={
            'title': f'Load test memory of the {word}',
            'narrative': f'A short memory about the {word}, written during a load test.',
            'location_lat': f'{lat + random.uniform(-0.05, 0.05):.6f}',
            'location_lng': f'{lng + random.uniform(-0.05, 0.05):.6f}',
            'location_name': 'Load test', 'time_type': 'exact_year',
            'year': random.randint(1900, 2020), 'status': 'published'})
        self.on_401(r)
