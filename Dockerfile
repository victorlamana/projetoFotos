FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Instala ferramentas de mídia e metadados:
# - libimage-exiftool-perl fornece o binário `exiftool`
# - ffmpeg fornece `ffmpeg` e `ffprobe`
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        libimage-exiftool-perl \
        ffmpeg \
        tzdata && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONPATH=/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY tests/ ./tests/

ENTRYPOINT ["python", "-m", "src.main"]
