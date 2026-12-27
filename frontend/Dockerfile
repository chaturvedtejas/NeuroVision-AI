# NeuroVision AI — Frontend Dockerfile
# Multi-stage: build with Node, serve with Nginx

FROM node:22-alpine AS builder

WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci --prefer-offline

COPY . .
RUN npm run build

# ── Serve with Nginx ──────────────────────────────────────────────────────────
FROM nginx:1.28-alpine AS final

COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
