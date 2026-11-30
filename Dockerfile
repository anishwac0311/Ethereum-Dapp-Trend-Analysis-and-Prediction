# Ethereum DApp dashboard: the combined site, the dataset explorer and the data + model APIs,
# with the curated dataset baked in. One container, one port (8000).
#
#   docker build -t dapp-dashboard .
#   docker run -p 8000:8000 dapp-dashboard        # then open http://localhost:8000
#
# Deployment options (ECS, AMI) are in DEPLOY.md.

# ---- 1. build the React dataset explorer, served at /explorer/ ----
FROM node:22-slim AS explorer
WORKDIR /src
COPY dashboard/frontend/package.json dashboard/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY dashboard/frontend/ ./
RUN npm run build:explorer

# ---- 2. runtime: FastAPI + DuckDB over the curated CSVs ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DAPP_ROOT=/app \
    SITE_DIR=/app/site \
    EXPLORER_DIR=/app/explorer \
    DASH_WATCH=0 \
    PORT=8000
WORKDIR /app

COPY dashboard/backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# the curated dataset (a key contribution of the project): v2 is what the site uses, v1 is kept for the explorer's comparison
COPY dapp_data/ /app/dapp_data/
COPY dapp_data_v2/ /app/dapp_data_v2/
COPY dashboard/backend/ /app/backend/
COPY demo/site/ /app/site/
COPY --from=explorer /src/dist /app/explorer

RUN useradd --system --uid 10001 app && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)" || exit 1

WORKDIR /app/backend
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
