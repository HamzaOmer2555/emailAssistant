# ---- Stage 1: Build ----
FROM node:20-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci --silent

# VITE_API_URL defaults to "" so all API calls use a relative path.
# The k8s Ingress (or nginx reverse proxy) routes /auth /email /chat to the backend.
# Override at build time for non-k8s deployments:
#   docker build --build-arg VITE_API_URL=http://backend:8000 .
ARG VITE_API_URL=""
ENV VITE_API_URL=$VITE_API_URL

COPY . .
RUN npm run build

# ---- Stage 2: Serve ----
FROM nginx:1.27-alpine AS runtime

# Copy compiled SPA assets
COPY --from=builder /app/dist /usr/share/nginx/html

# Default nginx config for SPA routing (also used as fallback outside k8s).
# In k8s, k8s/frontend/configmap.yaml mounts an identical config at:
#   /etc/nginx/conf.d/default.conf  (overrides this file via subPath volumeMount)
RUN printf '\
server {\n\
    listen 80;\n\
    root /usr/share/nginx/html;\n\
    index index.html;\n\
\n\
    add_header X-Content-Type-Options "nosniff" always;\n\
    add_header X-Frame-Options "DENY" always;\n\
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;\n\
\n\
    location / {\n\
        try_files $uri $uri/ /index.html;\n\
    }\n\
\n\
    location ~* \\.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2|ttf|eot)$ {\n\
        expires 1y;\n\
        add_header Cache-Control "public, immutable";\n\
    }\n\
\n\
    location = /index.html {\n\
        add_header Cache-Control "no-store, no-cache";\n\
    }\n\
}\n' > /etc/nginx/conf.d/default.conf

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
