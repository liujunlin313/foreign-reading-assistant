FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /opt/reader
COPY packages/reading-metrics packages/reading-metrics
COPY backend/requirements.txt backend/
COPY library/requirements.txt library/
WORKDIR /opt/reader/backend
RUN pip install --no-cache-dir -r requirements.txt -r ../library/requirements.txt segno==1.6.6
WORKDIR /opt/reader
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
