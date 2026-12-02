FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml /app/
COPY app /app/app
RUN pip install --no-cache-dir . \
 && python -m playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*
# v0.15 visual review renders drafts with the Bridge stylesheets in Chromium
# (copied after install so setuptools only packages `app`).
COPY plugin/thesis-ai-bridge/assets /app/plugin/thesis-ai-bridge/assets

RUN mkdir -p /app/data /app/runs
EXPOSE 10000
CMD ["sh", "-c", "uvicorn app.api:app --host 0.0.0.0 --port ${PORT:-10000}"]
