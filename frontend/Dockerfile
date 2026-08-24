FROM node:22-alpine AS build

WORKDIR /app
# packageManager 字段（frontend/package.json）是 pnpm 版本的唯一真源；
# corepack 在 COPY 进 package.json 之后按该字段取版本，CI 也从同一字段取。
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable

COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .
RUN pnpm build-only

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

# 127.0.0.1, not localhost: nginx listens on IPv4 only (see nginx.conf), while
# localhost also resolves to ::1. busybox wget tries only the first address
# getaddrinfo returns, so localhost here can never succeed.
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
