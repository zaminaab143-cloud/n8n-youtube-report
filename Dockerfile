FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    YTSC_HOME=/data \
    YTSC_PUBLIC_DEPLOY=true \
    YTSC_ACCOUNT_MODE=true \
    YTSC_COOKIE_SECURE=true \
    XDG_CACHE_HOME=/data/cache \
    HF_HOME=/data/cache/huggingface \
    YTSC_TRANSCRIBER=mock

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system studio && useradd --system --gid studio --home-dir /app studio \
    && mkdir -p /app /data && chown -R studio:studio /app /data
WORKDIR /app
COPY --chown=studio:studio . /app
ARG YTSC_EXTRAS=server
RUN pip install --no-cache-dir ".[${YTSC_EXTRAS}]" && chmod 700 /data
USER studio
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"
CMD ["gunicorn", "--bind=0.0.0.0:8000", "--workers=1", "--threads=4", "--timeout=3600", "--access-logfile=-", "--error-logfile=-", "ytsc.wsgi:app"]
