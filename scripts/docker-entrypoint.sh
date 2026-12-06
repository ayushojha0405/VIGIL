#!/usr/bin/env sh
set -eu

if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
  echo "[vigil-entrypoint] Waiting for database and running Alembic migrations..."
  python - <<'PY'
import os
import time
from sqlalchemy import create_engine, text

db_url = os.environ["DATABASE_URL"]
for attempt in range(1, 31):
    try:
        engine = create_engine(db_url, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        break
    except Exception as exc:
        print(f"[vigil-entrypoint] Database not ready (attempt {attempt}/30): {exc}")
        time.sleep(2)
else:
    raise SystemExit("Database failed to become ready within 60 seconds.")
PY
  alembic upgrade head
fi

exec "$@"
