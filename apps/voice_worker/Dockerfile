FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app/packages/domain/src:/app/packages/protocol/src:/app/packages/event_schemas/src:/app/packages/provider_adapters/src:/app/packages/speech_policy/src:/app/packages/observability/src:/app/apps/voice_worker/src"

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install --no-cache-dir \
    fastapi==0.141.1 \
    pydantic==2.13.5 \
    sqlalchemy==2.0.54 \
    asyncpg==0.31.0 \
    psycopg[binary]==3.3.6 \
    structlog==25.5.0 \
    livekit==1.1.13 \
    livekit-agents==1.6.7 \
    livekit-plugins-google==1.6.7 \
    python-dotenv==1.2.4 \
    uvicorn[standard]>=0.34.0 \
    httpx>=0.28.0

COPY packages/ packages/
COPY apps/voice_worker/ apps/voice_worker/

EXPOSE 8001

CMD ["python", "-m", "voice_worker.main", "start"]
