#!/bin/sh
# Apply migrations, seed demo data on first boot, then start the server.
set -e
echo "Running database migrations..."
alembic upgrade head
if [ "${SEED_ON_STARTUP:-true}" = "true" ]; then
  python -m app.seed
fi
exec "$@"
