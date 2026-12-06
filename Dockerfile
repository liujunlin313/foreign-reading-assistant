# Build the shared image used by the reading site and library services, including offline speech.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /opt/reader
COPY backend/requirements.txt backend/requirements.txt
COPY library/requirements.txt library/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip sed '/^\.\.\//d' backend/requirements.txt library/requirements.txt > /tmp/runtime.txt && pip install -r /tmp/runtime.txt segno==1.6.6
COPY packages/reading-metrics packages/reading-metrics
RUN --mount=type=cache,target=/root/.cache/pip pip install ./packages/reading-metrics
RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng && rm -rf /var/lib/apt/lists/*
COPY backend/app backend/app
COPY backend/alembic backend/alembic
COPY backend/alembic.ini backend/alembic.ini
COPY backend/prompts backend/prompts
COPY backend/scripts backend/scripts
COPY library/reader library/reader
COPY library/vendor library/vendor
COPY library/database library/database
COPY deploy deploy
RUN useradd --create-home --uid 10001 reader && mkdir -p backend/data library/data && chown reader:reader backend/data library/data
USER reader
WORKDIR /opt/reader/backend
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
