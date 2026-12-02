#!/bin/sh
set -eu
python -m alembic upgrade head
python -m scripts.public_catalog seed
exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --forwarded-allow-ips="*"
