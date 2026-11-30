FROM node:22-alpine AS build

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine

# Defaults keep `docker compose up` working unchanged. Railway overrides these
# at runtime: PORT comes from Railway, BACKEND_UPSTREAM should be set to the
# backend service's private DNS name (backend.railway.internal:8000).
ENV PORT=80 \
    BACKEND_UPSTREAM=backend:8000

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/templates/default.conf.template
EXPOSE 80
