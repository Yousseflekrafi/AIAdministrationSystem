# syntax=docker/dockerfile:1
# Overridable so builds can use an internal mirror or a base image with a corporate CA.
ARG NODE_IMAGE=node:22-alpine
FROM ${NODE_IMAGE} AS base
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund \
    && sha256sum package-lock.json | cut -d' ' -f1 > node_modules/.aap-lock-hash

# ---- development: Vite dev server with HMR (source mounted as a volume) ----
FROM base AS development
COPY . .
EXPOSE 5173
# Reinstalls when package-lock.json no longer matches the node_modules volume.
# The script is baked into the image outside /app (which is bind-mounted from the
# host) and Windows CRLF line endings are stripped, so a Windows checkout can never
# break container startup.
COPY docker-entrypoint.sh /usr/local/bin/aap-entrypoint
RUN sed -i 's/\r$//' /usr/local/bin/aap-entrypoint && chmod +x /usr/local/bin/aap-entrypoint
ENTRYPOINT ["/usr/local/bin/aap-entrypoint"]
CMD ["npm", "run", "dev"]

# ---- production build: static assets served by nginx ----
FROM base AS build
COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS production
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
