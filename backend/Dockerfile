FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DEFAULT_TIMEOUT=300 \
    PIP_RETRIES=10

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --timeout 300 --retries 10 -r requirements.txt \
    && python -c "import greenlet, sqlalchemy.ext.asyncio; print('Verified greenlet:', greenlet.__version__)"

COPY backend ./backend
COPY data ./data

RUN chmod +x /app/backend/docker-entrypoint.sh

EXPOSE 8000 8001

ENTRYPOINT ["/app/backend/docker-entrypoint.sh"]
