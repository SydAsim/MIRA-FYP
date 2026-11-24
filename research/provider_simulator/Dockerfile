FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app/packages/observability/src:/app/research/provider_simulator/src"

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
    uvicorn[standard]>=0.34.0 \
    httpx>=0.28.0

COPY packages/observability/ packages/observability/
COPY research/provider_simulator/ research/provider_simulator/

EXPOSE 8010

CMD ["uvicorn", "provider_simulator.main:app", "--host", "0.0.0.0", "--port", "8010"]
