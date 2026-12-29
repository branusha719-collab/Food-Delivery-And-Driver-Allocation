# Shared by both apps: forwards API calls to the FastAPI container.
client_max_body_size 5m;
server_tokens off;
add_header X-Content-Type-Options nosniff always;
add_header X-Frame-Options SAMEORIGIN always;
add_header Referrer-Policy strict-origin-when-cross-origin always;

gzip on;
gzip_types text/css application/javascript application/json image/svg+xml;

# Look the address up again after a restart, so a new api container is found.
resolver 127.0.0.11 valid=10s;
set $api http://api:8000;

proxy_set_header Host $http_host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;

location /api/ {
    proxy_pass $api;
    proxy_read_timeout 120s;   # simulations take a while
}

location /restaurants/ {
    proxy_pass $api;
}

location /ws/ {
    proxy_pass $api;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $http_host;
    proxy_read_timeout 1h;
    access_log off;            # the URL contains the login token
}

# Built files have a hash in their name, so they can be cached for good.
location /assets/ {
    expires 1y;
    try_files $uri =404;
}

location / {
    try_files $uri /index.html;
}
