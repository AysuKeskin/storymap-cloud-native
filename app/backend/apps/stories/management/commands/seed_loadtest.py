"""
Seed a realistic data set for the Locust load tests.

    python manage.py seed_loadtest --password <pw>            # 200 users, 2000 stories
    python manage.py seed_loadtest --password <pw> --users 300 --stories 3000
    python manage.py seed_loadtest --clear                    # remove load-test data only

Users are loadtest0000@storymap.test ... (active, e-mail verified) and all
share one password, which the Locust script reads from LOCUST_PASSWORD.
Stories are spread over Turkish cities, years 1300-2020, with tags, likes
and comments, and use a fixed vocabulary so search queries return results.
Bulk inserts skip signals (notifications, points), which keeps seeding fast
and does not touch the e-mail pipeline. Deterministic: --seed fixes the data.
"""
import random
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count

from apps.interactions.models import Comment, Like
from apps.stories.models import Story
from apps.tags.models import StoryTag, Tag
from apps.users.models import User

EMAIL_DOMAIN = '@storymap.test'
EMAIL_PREFIX = 'loadtest'

# (name, region, lat, lng, weight) — weight ~ share of stories
CITIES = [
    ('Istanbul', 'Marmara', 41.0082, 28.9784, 40),
    ('Ankara', 'Central Anatolia', 39.9334, 32.8597, 12),
    ('Izmir', 'Aegean', 38.4237, 27.1428, 10),
    ('Bursa', 'Marmara', 40.1885, 29.0610, 7),
    ('Konya', 'Central Anatolia', 37.8746, 32.4932, 6),
    ('Trabzon', 'Black Sea', 41.0027, 39.7168, 5),
    ('Gaziantep', 'Southeastern Anatolia', 37.0662, 37.3833, 5),
    ('Antalya', 'Mediterranean', 36.8969, 30.7133, 5),
    ('Edirne', 'Marmara', 41.6771, 26.5557, 4),
    ('Mardin', 'Southeastern Anatolia', 37.3212, 40.7245, 3),
    ('Kars', 'Eastern Anatolia', 40.6013, 43.0975, 3),
]
PLACES = ['mosque', 'bazaar', 'harbor', 'school', 'bridge', 'fountain', 'bathhouse', 'library',
          'station', 'market', 'garden', 'castle', 'church', 'synagogue', 'cinema', 'bakery',
          'lighthouse', 'caravanserai', 'factory', 'theatre']
ADJECTIVES = ['old', 'forgotten', 'famous', 'little', 'grand', 'ruined', 'hidden', 'ancient',
              'busy', 'quiet']
EVENTS = ['the great fire', 'the earthquake', 'the flood', 'a wedding', 'the first tram',
          'the harvest festival', 'the winter of hunger', 'the opening day', 'a wartime night',
          'the last ferry']
PEOPLE = ['my grandmother', 'the baker', 'a fisherman', 'the teacher', 'an old imam',
          'my father', 'the shoemaker', 'a young poet', 'the station master', 'our neighbour']


def _story_fields(rng, user):
    city, region, lat, lng, _ = rng.choices(CITIES, weights=[c[4] for c in CITIES])[0]
    place, adj, event, person = (rng.choice(PLACES), rng.choice(ADJECTIVES),
                                 rng.choice(EVENTS), rng.choice(PEOPLE))
    year = rng.randint(1300, 2020)
    fields = dict(
        user=user,
        title=f'The {adj} {place} of {city}',
        narrative=(f'{person.capitalize()} used to tell how {event} changed the {place} near '
                   f'the centre of {city}. ' * rng.randint(2, 6)).strip(),
        location_lat=Decimal(f'{lat + rng.gauss(0, 0.05):.6f}'),
        location_lng=Decimal(f'{lng + rng.gauss(0, 0.05):.6f}'),
        location_name=f'{place.capitalize()} district, {city}',
        region=region,
        status=Story.STATUS_PUBLISHED,
        contributor_visible=True,
    )
    kind = rng.random()
    if kind < 0.6:
        fields.update(time_type=Story.TIME_EXACT, year=year)
    elif kind < 0.8:
        fields.update(time_type=Story.TIME_DECADE, year=year - year % 10)
    else:
        fields.update(time_type=Story.TIME_RANGE, year_start=year, year_end=min(year + rng.randint(5, 60), 2024))
    return fields


class Command(BaseCommand):
    help = 'Seed users, stories, tags, likes and comments for the Locust load tests.'

    def add_arguments(self, parser):
        parser.add_argument('--users', type=int, default=200)
        parser.add_argument('--stories', type=int, default=2000)
        parser.add_argument('--password', help='Password for every load-test user.')
        parser.add_argument('--seed', type=int, default=48)
        parser.add_argument('--clear', action='store_true', help='Only delete existing load-test data.')

    def handle(self, *args, **opts):
        if opts['clear']:
            self._clear()
            return
        if not opts['password']:
            raise CommandError('--password is required (Locust reads it from LOCUST_PASSWORD).')
        if User.objects.filter(email__startswith=EMAIL_PREFIX, email__endswith=EMAIL_DOMAIN).exists():
            raise CommandError('Load-test data already exists; run with --clear first.')
        rng = random.Random(opts['seed'])
        with transaction.atomic():
            users = self._users(opts['users'], opts['password'])
            stories = self._stories(rng, users, opts['stories'])
            self._tags(rng, stories)
            self._interactions(rng, users, stories)
        cache.clear()  # cached map/feed responses are stale now
        self.stdout.write(self.style.SUCCESS(
            f'Created {len(users)} users and {len(stories)} stories '
            f'({EMAIL_PREFIX}0000{EMAIL_DOMAIN} ... {EMAIL_PREFIX}{len(users) - 1:04d}{EMAIL_DOMAIN}).'))

    def _clear(self):
        users = User.objects.filter(email__startswith=EMAIL_PREFIX, email__endswith=EMAIL_DOMAIN)
        stories = Story.objects.filter(user__in=users)
        n_stories = stories.count()
        with transaction.atomic():
            stories.delete()   # cascades to tags, likes, comments, media rows
            n_users, _ = users.delete()
            self._recount_tags()
        cache.clear()
        self.stdout.write(self.style.SUCCESS(f'Deleted {n_stories} stories and load-test users.'))

    def _users(self, n, password):
        hashed = make_password(password)  # hash once; argon2 per user would take minutes
        User.objects.bulk_create([
            User(email=f'{EMAIL_PREFIX}{i:04d}{EMAIL_DOMAIN}', username=f'{EMAIL_PREFIX}{i:04d}',
                 password=hashed, is_active=True, is_email_verified=True)
            for i in range(n)
        ], batch_size=500)
        return list(User.objects.filter(email__startswith=EMAIL_PREFIX, email__endswith=EMAIL_DOMAIN)
                    .order_by('email'))

    def _stories(self, rng, users, n):
        Story.objects.bulk_create([Story(**_story_fields(rng, rng.choice(users))) for _ in range(n)],
                                  batch_size=500)
        return list(Story.objects.filter(user__in=users).order_by('id'))

    def _tags(self, rng, stories):
        tags = list(Tag.objects.filter(is_predefined=True)) or list(Tag.objects.all())
        if not tags:
            return
        StoryTag.objects.bulk_create([
            StoryTag(story=s, tag=t) for s in stories for t in rng.sample(tags, rng.randint(1, min(3, len(tags))))
        ], batch_size=1000)
        self._recount_tags()

    @staticmethod
    def _recount_tags():
        for tag in Tag.objects.annotate(n=Count('story_tags')):
            if tag.story_count != tag.n:
                tag.story_count = tag.n
                tag.save(update_fields=['story_count'])

    def _interactions(self, rng, users, stories):
        # Popularity is skewed: a few stories get most of the likes.
        weights = [1 / (rank + 1) for rank in range(len(stories))]
        rng.shuffle(weights)
        likes = set()
        for user in users:
            for story in rng.choices(stories, weights=weights, k=rng.randint(5, 30)):
                likes.add((user.pk, story.pk))
        Like.objects.bulk_create([Like(user_id=u, story_id=s) for u, s in likes], batch_size=1000)
        counts = {}
        for _, s in likes:
            counts[s] = counts.get(s, 0) + 1
        for story in stories:
            story.like_count = counts.get(story.pk, 0)
        Story.objects.bulk_update(stories, ['like_count'], batch_size=500)

        Comment.objects.bulk_create([
            Comment(story=rng.choices(stories, weights=weights)[0], author=rng.choice(users),
                    text=f'I remember {rng.choice(EVENTS)} too.')
            for _ in range(len(stories))
        ], batch_size=1000)
