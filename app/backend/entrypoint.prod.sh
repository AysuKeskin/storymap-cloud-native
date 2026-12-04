#!/bin/sh
set -e
# On GKE migrations run once in the `migrate` Job, so API pods set
# RUN_MIGRATIONS=false and do not race each other on startup.
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    python manage.py migrate --noinput
fi
python manage.py collectstatic --noinput
exec "$@"
