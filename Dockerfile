FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependências de sistema para FFmpeg e Chromium (Playwright)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt \
    && python -m playwright install chromium --with-deps

COPY . .

RUN mkdir -p /app/cache/apify /app/cache/videos

EXPOSE 8501

CMD ["sh", "-c", "python -m streamlit run dashboard/app.py --server.headless true --server.address 0.0.0.0 --server.port ${PORT:-8501}"]
