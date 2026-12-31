# Builds from the monorepo root (APP_DIR=frontend) or from the exported repository (APP_DIR=.).
# NEXT_PUBLIC_* values are compiled into the bundle: pass them as build args.
FROM node:22-bookworm-slim AS base
ARG APP_DIR=.
ARG PNPM_FILTER=""
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH NEXT_TELEMETRY_DISABLED=1 COREPACK_ENABLE_DOWNLOAD_PROMPT=0 COREPACK_HOME=/opt/corepack
RUN corepack enable && corepack prepare pnpm@10.34.9 --activate
WORKDIR /repo
RUN mkdir -p /pnpm && chown -R node:node /repo /pnpm /opt/corepack
USER node

FROM base AS deps
# A plain install on purpose: `pnpm fetch` + `--offline` left shared packages unable to resolve.
COPY --chown=node:node . .
RUN pnpm install --frozen-lockfile ${PNPM_FILTER:+--filter "$PNPM_FILTER"}

FROM deps AS dev
ENV APP_DIR=${APP_DIR}
EXPOSE 3000
CMD ["sh", "-c", "cd \"$APP_DIR\" && pnpm dev --hostname 0.0.0.0 --port 3000"]

FROM deps AS build
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_SITE_URL=http://localhost:3000
ARG NEXT_PUBLIC_PLAY_STORE_URL=""
ARG NEXT_PUBLIC_MAP_STYLE_URL=""
ARG NEXT_PUBLIC_LEGAL_REVIEWED=""
ARG NEXT_PUBLIC_LEGAL_UPDATED=""
ARG NEXT_PUBLIC_PRIVACY_EMAIL=""
ARG REKEBO_ROOT_DOMAIN=""
RUN for v in $(env | grep -E '^(NEXT_PUBLIC_|REKEBO_)[A-Z_]+=$' | cut -d= -f1); do unset "$v"; done; \
    cd "$APP_DIR" && pnpm build && mkdir -p public

FROM node:22-bookworm-slim AS prod
ARG APP_DIR=.
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build --chown=node:node /repo/${APP_DIR}/.next/standalone ./
COPY --from=build --chown=node:node /repo/${APP_DIR}/.next/static ./${APP_DIR}/.next/static
COPY --from=build --chown=node:node /repo/${APP_DIR}/public ./${APP_DIR}/public
WORKDIR /app/${APP_DIR}
# The root filesystem is read-only in production and the app's path differs between the monorepo
# and the exported repository, so the cache is a link into /tmp that works for both.
RUN rm -rf .next/cache && ln -s /tmp/next-cache .next/cache
USER node
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=4s --retries=5 \
  CMD ["node", "-e", "fetch('http://127.0.0.1:3000/manifest.webmanifest').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"]
CMD ["sh", "-c", "mkdir -p /tmp/next-cache && exec node server.js"]
