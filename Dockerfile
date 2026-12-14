# syntax=docker/dockerfile:1
FROM python:3.11-slim

# uv from PyPI (same version that wrote uv.lock); ghcr.io is unreachable on the dev machine
RUN pip install --no-cache-dir uv==0.13.11

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONPATH=/app/app:/app \
    PATH="/app/.venv/bin:$PATH" \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_PORT=8501

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends wget && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev

COPY app ./app
COPY seed ./seed
COPY sources.yaml ./
COPY .streamlit ./.streamlit

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD wget -qO- http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app/kmu_rag/ui/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501"]
