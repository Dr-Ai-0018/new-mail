# KB Mail production deployment package

This package targets a single Debian host. It preserves the separately managed
Stalwart Compose project, its data, its mail ports, and its management API. It
creates a separate KB Mail project at `/opt/kbmail`.

## Network contract

| Component | Reachability |
| --- | --- |
| Host Nginx | The only public HTTPS listener for `${PUBLIC_APP_HOST}` |
| KB Mail frontend | `127.0.0.1:18080` only |
| KB Mail backend | `127.0.0.1:8000` only |
| PostgreSQL / Redis | Standard `kbmail-internal` bridge only; no host ports |
| Stalwart management API | Existing `stalwart_stalwart-net` Docker network only, as `http://stalwart:8080` |

The existing Stalwart JMAP/management endpoint is out of scope for this
deployment.

`kbmail-internal` is a name retained for deployment compatibility, not a Docker
`internal: true` network. It must remain a standard bridge so Docker installs
the frontend/backend loopback port publishes. PostgreSQL and Redis remain
host-private because neither service declares `ports`.

## First deployment sequence

Do not run these commands until DNS and the production secrets have been
prepared. Every command assumes the host directory is `/opt/kbmail` and that
the checked-out revision has been reviewed.

```bash
cd /opt/kbmail
export PUBLIC_APP_HOST='mail.example.com' # Replace with the public KB Mail hostname.
case "$PUBLIC_APP_HOST" in
  ''|*[!A-Za-z0-9.-]*) echo 'PUBLIC_APP_HOST must be a DNS hostname' >&2; exit 2 ;;
esac
bootstrap_config="$(mktemp)"
site_config="$(mktemp)"
trap 'rm -f "$bootstrap_config" "$site_config"' EXIT

# Replace only the deployment placeholder. Nginx variables such as $host and
# $request_uri remain unchanged.
sed "s|\${PUBLIC_APP_HOST}|${PUBLIC_APP_HOST}|g" deploy/nginx/kbmail-bootstrap.conf.template > "$bootstrap_config"
sed "s|\${PUBLIC_APP_HOST}|${PUBLIC_APP_HOST}|g" deploy/nginx/kbmail.conf.template > "$site_config"

sudo install -d -m 0755 /var/www/kbmail-acme
sudo install -m 0644 "$bootstrap_config" "/etc/nginx/sites-available/${PUBLIC_APP_HOST}"
sudo ln -s "/etc/nginx/sites-available/${PUBLIC_APP_HOST}" "/etc/nginx/sites-enabled/${PUBLIC_APP_HOST}"
sudo nginx -t && sudo systemctl reload nginx

# Verify public DNS reaches this server before continuing. Webroot mode avoids
# modifying unrelated Nginx sites.
sudo certbot certonly --webroot -w /var/www/kbmail-acme -d "$PUBLIC_APP_HOST"
sudo install -m 0644 "$site_config" "/etc/nginx/sites-available/${PUBLIC_APP_HOST}"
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

During internal beta, KB Mail's PostgreSQL and Redis data are disposable. A
full reset is allowed only from the KB Mail project and only with the explicit
project files:

```bash
cd /opt/kbmail
docker compose --env-file .env.production -f docker-compose.prod.yml down -v
```

This command may remove only KB Mail's `postgres_data` and `redis_data` volumes.
It must never be run from the Stalwart project or against its Compose file. The
Stalwart project, mail data, Principals, `.env.production`, and the offline
`AES_KEY` backup are always outside the reset boundary.
