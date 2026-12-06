FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app:/app/backend" \
    PIP_NO_CACHE_DIR=1 \
    HF_HUB_OFFLINE=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN grep -vE '^(nvidia-|cuda-|triton)' requirements.txt | grep -vE '^\s*torch==' > /tmp/requirements-cpu.txt \
    && pip install --upgrade pip \
    && pip install --extra-index-url https://download.pytorch.org/whl/cpu torch==2.14.1 \
    && pip install -r /tmp/requirements-cpu.txt \
    && rm -f /tmp/requirements-cpu.txt

COPY alembic.ini pyproject.toml README.md SUBMISSION.md ./
COPY backend ./backend
COPY ml ./ml
COPY sample_data ./sample_data
COPY scripts ./scripts
COPY docs ./docs

# Ensure lightweight TF-IDF baseline artifact exists offline without remote downloads
RUN if [ ! -f /app/ml/models/baseline_tfidf_logreg.joblib ]; then python -m ml.training.train_baseline; fi
RUN chmod +x /app/scripts/docker-entrypoint.sh

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

ENTRYPOINT ["/app/scripts/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
