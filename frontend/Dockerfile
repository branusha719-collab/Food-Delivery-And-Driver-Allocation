# Builds both React apps and serves them with Nginx.
#   port 8080: customer and driver app      port 8081: restaurant and admin dashboard
FROM node:22-alpine AS customer
WORKDIR /app
COPY package*.json ./
RUN npm ci --no-audit --no-fund
COPY index.html vite.config.js ./
COPY public ./public
COPY src ./src
ARG VITE_DELIVERY_FEE=3.5
ENV VITE_BACKEND=fastapi VITE_DELIVERY_FEE=$VITE_DELIVERY_FEE
RUN npm run build

FROM node:22-alpine AS dashboard
WORKDIR /app
COPY dashboard/package*.json ./
RUN npm ci --no-audit --no-fund
COPY dashboard/ ./
ENV VITE_ENABLE_AUTH=true VITE_ENABLE_AUDIT=true
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY nginx/api.inc /etc/nginx/api.inc
COPY --from=customer /app/dist /usr/share/nginx/customer
COPY --from=dashboard /app/dist /usr/share/nginx/dashboard
EXPOSE 8080 8081
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD wget -qO /dev/null http://127.0.0.1:8080/ && wget -qO /dev/null http://127.0.0.1:8081/
