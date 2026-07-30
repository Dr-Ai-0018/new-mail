# KB Mail production deployment package

This package targets the inspected single Debian host. It preserves the
existing Stalwart Compose project at `/opt/stalwart`, its data, its mail ports,
and its loopback-only management API. It creates a separate KB Mail project at
`/opt/kbmail`.

## Network contract

| Component | Reachability |
| --- | --- |
| Host Nginx | The only public HTTPS listener for `mail.example.com` |
| KB Mail frontend | `127.0.0.1:18080` only |
| KB Mail backend | `127.0.0.1:8000` only |
| PostgreSQL / Redis | `kbmail-internal` Docker network only; no host ports |
| Stalwart management API | Existing `stalwart_stalwart-net` Docker network only, as `http://stalwart:8080` |

`mailad.example.com` is the existing Stalwart JMAP/management proxy and is
out of scope for this deployment.

## First deployment sequence

Do not run these commands until DNS and the production secrets have been
prepared. Every command assumes the host directory is `/opt/kbmail` and that
the checked-out revision has been reviewed.

```bash
cd /opt/kbmail
sudo install -d -m 0755 /var/www/kbmail-acme
sudo install -m 0644 deploy/nginx/mail.example.com.bootstrap.conf /etc/nginx/sites-available/mail.example.com
sudo ln -s /etc/nginx/sites-available/mail.example.com /etc/nginx/sites-enabled/mail.example.com
sudo nginx -t && sudo systemctl reload nginx

# Verify public DNS reaches this server before continuing. Webroot mode avoids
# modifying unrelated Nginx sites.
sudo certbot certonly --webroot -w /var/www/kbmail-acme -d mail.example.com
sudo install -m 0644 deploy/nginx/mail.example.com.conf /etc/nginx/sites-available/mail.example.com
sudo nginx -t && sudo systemctl reload nginx

docker compose --env-file .env.production -f docker-compose.prod.yml config --quiet
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build postgres redis
docker compose --env-file .env.production -f docker-compose.prod.yml --profile ops run --rm --build migrate
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build backend frontend
```

After the application is healthy, run `preflight` and `inspect` before the
interactive `bind-admin` step. `bind-admin` is deliberately not scripted here:
the operator must type the local-login and existing JMAP credentials in an
interactive TTY, and neither credential belongs in `.env.production`.

## Secret handling

Start from `production.env.example`, create `/opt/kbmail/.env.production` with
mode `0600`, and use URL-safe randomly generated values. `POSTGRES_PASSWORD`
and the password embedded in `DATABASE_URL` must represent the same value.
`MAIL_DOMAIN` is the existing mailbox domain, not the front-end hostname.

Never use the Stalwart container's data/configuration as a source for copying
credentials. Keep the Stalwart management credential, JMAP credential, and
KB Mail login password separate.

## Rollback boundary

If application startup or smoke validation fails, stop only the KB Mail
frontend/backend containers and keep PostgreSQL, Redis, `.env.production`, and
the AES key intact for diagnosis. Do not use `docker compose down -v`, do not
remove named volumes, and do not modify the `/opt/stalwart` project as part of
a KB Mail rollback.
