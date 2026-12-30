#!/bin/sh
# Prepares the database, checks the settings and starts the web app.
set -eu
python manage.py migrate --noinput
python manage.py createcachetable
# Stops here if a setting is unsafe, such as a server that cannot send email.
python manage.py check --deploy --fail-level ERROR
exec gunicorn config.wsgi --bind 0.0.0.0:8000 --workers "${WEB_WORKERS:-2}" --threads 4 \
    --timeout 60 --worker-tmp-dir /dev/shm
