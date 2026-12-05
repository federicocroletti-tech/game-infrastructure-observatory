# syntax=docker/dockerfile:1
# Builds the Angular app and serves it with unprivileged nginx on port 8080.
# Requests to /api are proxied to the `api` service of docker-compose.yml.

FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/observatory-frontend/browser /usr/share/nginx/html
EXPOSE 8080
