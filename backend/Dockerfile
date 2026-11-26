# Loka backend — MiroFish Flask + camel-oasis pipeline
# Python 3.11 is the only version we test against; 3.13 has known
# compatibility issues with the camel-ai/tokenizers wheel chain.

FROM python:3.11-slim

# Build deps for PyMuPDF + tokenizers + a few other native wheels.
# The pango/gdk-pixbuf/fonts block is WeasyPrint's native rendering stack
# (server-side report PDF); fonts-noto-cjk keeps legacy Chinese-language
# reports from printing as tofu boxes.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    ffmpeg \
    git \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libpangoft2-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    shared-mime-info \
    fonts-dejavu \
    fonts-noto-cjk \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first so docker layer caching kicks in.
#
# Two optimizations for slow/China networks:
#   1. Install a CPU-only torch BEFORE the rest. camel-oasis pulls torch
#      transitively, and the default PyPI torch drags in ~4GB of NVIDIA
#      CUDA wheels we never use (all LLM calls go over the API; no local
#      GPU). Pre-installing the CPU build from PyTorch's cpu index makes
#      pip treat the torch requirement as already satisfied, so the CUDA
#      packages are never downloaded.
#   2. Route the remaining installs through a fast PyPI mirror.
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu \
        torch \
 && pip install --no-cache-dir \
        -i https://pypi.tuna.tsinghua.edu.cn/simple \
        -r /app/backend/requirements.txt \
 && python -m playwright install --with-deps chromium

# Copy the rest of the backend + the project-root locales/ folder that
# backend/app/utils/locale.py loads at import time.
COPY backend/ /app/backend/
COPY locales/ /app/locales/

ENV PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    FLASK_HOST=0.0.0.0 \
    PORT=5001

EXPOSE 5001

# uploads/ holds per-project state; mount it as a volume in compose so
# user data survives container restarts. On Render this is bound to a
# Persistent Disk (see render.yaml).
VOLUME ["/app/backend/uploads"]

WORKDIR /app/backend

# Production WSGI server.
#
# Why these flags:
#   --workers 1                  workflow_executor uses in-process dicts
#                                (_RUNS / _DAG_CACHE / _RESUME_EVENTS) so
#                                multiple workers would split state.
#   --worker-class gthread       allows the executor's daemon threads to
#                                keep running while gunicorn handles HTTP.
#   --threads 8                  concurrent request handling.
#   --timeout 600                long-running endpoints (e.g. workflow
#                                kickoff) need >30s default.
#   --graceful-timeout 600       give the executor's background threads
#                                time to checkpoint on SIGTERM.
#   --access-logfile -           log to stdout for Render / docker logs.
#
# On Render, $PORT is injected (usually 10000); locally it falls back
# to 5001 so docker-compose still works.
CMD gunicorn \
      --bind 0.0.0.0:${PORT:-5001} \
      --workers 1 \
      --worker-class gthread \
      --threads 8 \
      --timeout 600 \
      --graceful-timeout 600 \
      --access-logfile - \
      --error-logfile - \
      "app:create_app()"
