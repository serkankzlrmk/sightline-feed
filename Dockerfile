# Two images from one file:
#   docker build --target api -t sightline-feed-api .
#   docker build --target web -t sightline-feed-web .
# The web bundle is plain JavaScript, so it is built on the build machine's own platform
# and only copied into the target platform's image (fast multi-arch builds, no emulation).

# ---- API -----------------------------------------------------------------------------------
FROM python:3.13-slim AS api
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/app ./app
RUN useradd --uid 10001 --no-create-home feed && mkdir /data && chown feed /data
USER feed
ENV FEED_DB_PATH=/data/feed.db FEED_VOTER_SECRET_PATH=/data/voter-secret \
    FEED_SOURCE_DB_PATH=/source/reliefweb.db
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--no-access-log", "--no-server-header"]

# ---- Web: build ----------------------------------------------------------------------------
FROM --platform=$BUILDPLATFORM node:22-slim AS web-build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY web/ ./
RUN npx svelte-kit sync && npm run build && npm prune --omit=dev

# ---- Web -----------------------------------------------------------------------------------
FROM node:22-slim AS web
ENV NODE_ENV=production PORT=3000
WORKDIR /app
COPY --from=web-build /web/package.json ./
COPY --from=web-build /web/node_modules ./node_modules
COPY --from=web-build /web/build ./build
USER node
EXPOSE 3000
CMD ["node", "build"]
