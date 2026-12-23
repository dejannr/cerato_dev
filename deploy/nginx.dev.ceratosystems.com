server {
    listen 80;
    listen [::]:80;
    server_name dev.ceratosystems.com;
    location /.well-known/acme-challenge/ { root /var/www/html; }
    location / { return 301 https://dev.ceratosystems.com$request_uri; }
}
server {
    listen 443 ssl;
    listen [::]:443 ssl;
    server_name dev.ceratosystems.com;
    ssl_certificate /etc/letsencrypt/live/dev.ceratosystems.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/dev.ceratosystems.com/privkey.pem;
    include /etc/letsencrypt/options-ssl-nginx.conf;
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
    client_max_body_size 12m;
    add_header Strict-Transport-Security "max-age=15552000" always;
    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy same-origin always;
    location = /_portal_auth {
        internal;
        proxy_pass http://127.0.0.1:8040/api/auth-check;
        proxy_pass_request_body off;
        proxy_set_header Content-Length '';
        proxy_set_header Cookie $http_cookie;
    }
    location /preview/cerato_lux/ {
        auth_request /_portal_auth;
        proxy_pass http://127.0.0.1:5173/preview/cerato_lux/;
        proxy_http_version 1.1;
        proxy_set_header Host 127.0.0.1:5173;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 120s;
    }
    location /preview-api/cerato_lux/ {
        auth_request /_portal_auth;
        proxy_pass http://127.0.0.1:8000/;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
    }
    location /uploads/ {
        auth_request /_portal_auth;
        proxy_pass http://127.0.0.1:8000/uploads/;
    }
    location = /preview/do_milion {
        auth_request /_portal_auth;
        proxy_pass http://127.0.0.1:3002/preview/do_milion;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 120s;
    }
    location ^~ /preview/do_milion/ {
        auth_request /_portal_auth;
        proxy_pass http://127.0.0.1:3002;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 120s;
    }
    location ~ ^/api/(auth|game|assets|health|leaderboard|daily|admin|profile|bank|attempts|collectibles|guest|kviz)(/|$) {
        auth_request /_portal_auth;
        rewrite ^(.*)$ /preview/do_milion$1 break;
        proxy_pass http://127.0.0.1:3002;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 120s;
    }
    location ~ ^/(admin|banka|dashboard|forgot-password|igrac|kolekcija|kviz|login|offline|pravila|profil|rang-lista|register|reset-password)(/|$) {
        auth_request /_portal_auth;
        rewrite ^(.*)$ /preview/do_milion$1 break;
        proxy_pass http://127.0.0.1:3002;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 120s;
    }
    location ~ ^/(icons|images)(/|$) {
        auth_request /_portal_auth;
        rewrite ^(.*)$ /preview/do_milion$1 break;
        proxy_pass http://127.0.0.1:3002;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
    }
    location / {
        proxy_pass http://127.0.0.1:8040;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 120s;
        proxy_send_timeout 120s;
    }
}
