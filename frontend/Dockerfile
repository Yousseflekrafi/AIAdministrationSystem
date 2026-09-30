# syntax=docker/dockerfile:1
FROM node:22-alpine AS base
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# ---- development: Vite dev server with HMR (source mounted as a volume) ----
FROM base AS development
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev"]

# ---- production build: static assets served by nginx ----
FROM base AS build
COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS production
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
