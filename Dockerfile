FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PORT=7860

WORKDIR /app

# Dependências de sistema para FFmpeg e Chromium (Playwright)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt \
    && mkdir -p /ms-playwright \
    && python -m playwright install chromium --with-deps \
    && chmod -R a+rX /ms-playwright

COPY . .

# Hugging Face Spaces executa containers como usuário não-root (UID 1000)
RUN useradd -m -u 1000 user \
    && mkdir -p /app/cache/apify /app/cache/videos \
    && chown -R user:user /app /ms-playwright

USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

EXPOSE 7860

CMD ["sh", "-c", "python -m streamlit run dashboard/app.py --server.headless true --server.address 0.0.0.0 --server.port ${PORT:-7860} --server.enableCORS false --server.enableXsrfProtection false"]
