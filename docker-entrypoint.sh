#!/bin/sh
set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput

if [ "${NAS_SYNC_ENABLED:-True}" != "False" ] && [ "${NAS_SYNC_ENABLED:-True}" != "false" ] && [ "${NAS_SYNC_ENABLED:-True}" != "0" ]; then
    if [ -n "${NAS_SFTP_HOST:-}" ] || [ -n "${NAS_CDR_LOCAL_PATH:-}" ]; then
        (
            INTERVAL="${NAS_SYNC_INTERVAL_SECONDS:-1800}"
            while true; do
                python manage.py sync_llamadas_nas --origen automatica || true
                sleep "$INTERVAL"
            done
        ) &
    fi
fi

exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers "${WEB_CONCURRENCY:-3}" --timeout "${GUNICORN_TIMEOUT:-120}"
