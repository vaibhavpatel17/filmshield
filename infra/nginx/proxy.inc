proxy_pass http://api:8000;
proxy_set_header Host $http_host;
# Overwrite, never append: clients must not be able to choose their own address.
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Forwarded-Proto $scheme;
add_header Content-Security-Policy "default-src 'none'; frame-ancestors 'none'" always;
add_header Referrer-Policy "no-referrer" always;
