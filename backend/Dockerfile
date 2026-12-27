FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SUPRASTRO_WEB_MODE=true \
    BHARAT_JYOTISHA_DATA_DIR=/app/runtime_data \
    PORT=8000

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY backend/app /app/app
COPY backend/run_server.py /app/run_server.py
COPY backend/data/ephe /app/data/ephe
COPY Indian_Jyotisha_Knowledge_Base_v1.txt /app/Indian_Jyotisha_Knowledge_Base_v1.txt
COPY LICENSE_AND_EPHEMERIS.md /app/LICENSE_AND_EPHEMERIS.md

RUN useradd -m -u 10001 suprastro \
    && mkdir -p /app/runtime_data \
    && chown -R suprastro:suprastro /app

USER suprastro

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
