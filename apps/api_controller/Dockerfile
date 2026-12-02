FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app/packages/domain/src:/app/packages/protocol/src:/app/packages/event_schemas/src:/app/packages/provider_adapters/src:/app/packages/speech_policy/src:/app/packages/observability/src:/app/apps/api_controller/src"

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
    alembic==1.20.0 \
    structlog==25.5.0 \
    uvicorn[standard]>=0.34.0 \
    httpx>=0.28.0

COPY packages/ packages/
COPY apps/api_controller/ apps/api_controller/
COPY alembic.ini .
COPY database/migrations/ database/migrations/

EXPOSE 8000

CMD ["uvicorn", "api_controller.main:app", "--host", "0.0.0.0", "--port", "8000"]
