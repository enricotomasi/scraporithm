FROM python:3.12-slim AS backend
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.lock ./
COPY scripts/install.sh scripts/
RUN bash scripts/install.sh --server-only \
    && mkdir -p /data /run/scraporithm \
    && chown -R 10001:10001 /data /run/scraporithm \
    && chmod -R a+rX /app
COPY engine engine
COPY runner runner
COPY server server
RUN chmod -R a+rX engine runner server
USER 10001:10001
ENV SCRAP_DB=/data/scraporithm.sqlite3 SCRAP_TMP=/run/scraporithm PYTHONDONTWRITEBYTECODE=1
EXPOSE 8765
CMD ["/app/.venv/bin/uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8765"]

FROM node:24-alpine AS web-build
WORKDIR /app
COPY client/package.json client/package-lock.json ./
RUN npm ci
COPY client/ ./
RUN npm run build

FROM caddy:2-alpine AS web
COPY --from=web-build /app/dist /srv
COPY deploy/Caddyfile /etc/caddy/Caddyfile
