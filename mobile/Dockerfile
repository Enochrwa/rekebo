# Metro development server and a clean-room `check` target. Android binaries are built by EAS.
# Installs the whole workspace: with a filtered install, shared packages cannot resolve
# @babel/runtime under Jest.
# Builds from the monorepo root (APP_DIR=mobile) or from the exported repository (APP_DIR=.).
FROM node:22-bookworm-slim AS base
ARG APP_DIR=.
ARG PNPM_FILTER=""
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH EXPO_NO_TELEMETRY=1 COREPACK_ENABLE_DOWNLOAD_PROMPT=0 COREPACK_HOME=/opt/corepack
RUN corepack enable && corepack prepare pnpm@10.34.9 --activate
WORKDIR /repo
RUN mkdir -p /pnpm && chown -R node:node /repo /pnpm /opt/corepack
USER node

FROM base AS deps
COPY --chown=node:node pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm fetch
COPY --chown=node:node . .
RUN pnpm install --frozen-lockfile --offline ${PNPM_FILTER:+--filter "$PNPM_FILTER"}

FROM deps AS check
RUN cd "$APP_DIR" && pnpm lint && pnpm typecheck && pnpm test

FROM deps AS dev
ENV APP_DIR=${APP_DIR}
EXPOSE 8081
CMD ["sh", "-c", "cd \"$APP_DIR\" && pnpm exec expo start --lan --port 8081"]
