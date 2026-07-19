FROM python:3.12-slim

WORKDIR /app

# Base requirements only need SQLite (bundled with Python) — no extra
# system packages required. Pass --build-arg WITH_POSTGRES=1 to also
# install requirements-postgres.txt (asyncpg needs libpq to build).
ARG WITH_POSTGRES=0

COPY requirements.txt requirements-postgres.txt ./
RUN if [ "$WITH_POSTGRES" = "1" ]; then \
        apt-get update && apt-get install -y --no-install-recommends libpq-dev gcc \
        && rm -rf /var/lib/apt/lists/* \
        && pip install --no-cache-dir -r requirements-postgres.txt; \
    else \
        pip install --no-cache-dir -r requirements.txt; \
    fi

COPY . .

CMD ["python", "bot.py"]
