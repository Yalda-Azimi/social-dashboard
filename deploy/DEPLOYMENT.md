# EduBridge production deployment (run on phone without laptop)

This makes the app work anywhere (mobile data/Wi-Fi), with the laptop off.

## What you need
- A small Linux VPS/server with a public IP (Ubuntu/Debian recommended).
- A domain name, e.g. `bluepro.duckdns.org` pointing (DNS A record) to the server IP.
- Ports **80** and **443** open on the server firewall/cloud security group.
- Docker + Docker Compose installed on the server.

## 1) Put the code on the server
Copy this project to the server (git clone or scp). The server only needs the
`backend/`, `deploy/`, and (optionally) repo root files.

## 2) Configure secrets
```bash
cd deploy
cp .env.production.example .env.production
# edit .env.production and set real values
```
Required:
- `JWT_SECRET` — long random (>=32 chars): `openssl rand -base64 48`
- `DB_PASSWORD` — strong password
- `CORS_ORIGINS=https://bluepro.duckdns.org`
- `TRUSTED_HOSTS=bluepro.duckdns.org`

Also edit `deploy/Caddyfile` and replace `bluepro.duckdns.org` with your domain.
Caddy will automatically get/renew HTTPS certificates (Let's Encrypt).

## 3) Start the stack
```bash
cd deploy
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
docker compose -f docker-compose.prod.yml ps
curl -s https://bluepro.duckdns.org/health
```
Migrations run automatically on container start (`alembic upgrade head`).

## 4) Build the phone app against the real server
On your dev machine (this repo):
```bash
cd mobile
flutter build apk --release --dart-define=API_BASE_URL=https://bluepro.duckdns.org/api/v1
# output: build/app/outputs/flutter-apk/app-release.apk
```
Install that APK on the phone. It will work without USB and without the laptop,
as long as the server is up.

For Play Store (recommended): create a real release keystore and configure
`android/key.properties` + signing (see mobile/android/app/build.gradle.kts),
then build an app bundle:
```bash
flutter build appbundle --release --dart-define=API_BASE_URL=https://bluepro.duckdns.org/api/v1
```

## 5) Create the first real admin (production)
Demo seeding is disabled in production. Create the first admin:
```bash
cd deploy
docker compose -f docker-compose.prod.yml --env-file .env.production exec -T backend python - < bootstrap_admin.py
```
Then log in as that admin and create consultant/student/parent accounts (or
issue invitation codes). **Do NOT enable SEED_DEMO_DATA in production.**

## Operations
```bash
# logs
docker compose -f docker-compose.prod.yml logs -f backend
# update
git pull && docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
# backup DB
docker exec edubridge_db pg_dump -U edubridge edubridge > backup.sql
```

## Security checklist (before go-live)
- [ ] Strong `JWT_SECRET` (32+), strong `DB_PASSWORD`
- [ ] `ENVIRONMENT=production`, `SEED_DEMO_DATA=false`
- [ ] `CORS_ORIGINS`/`TRUSTED_HOSTS` set to your real domain only
- [ ] HTTPS working (Caddy) and HTTP->HTTPS
- [ ] `/docs` disabled in prod (it is, by default)
- [ ] DB backups scheduled and restore tested
- [ ] Server firewall: only 22/80/443 exposed; DB not public
- [ ] Rotate demo passwords / no demo accounts in prod
- [ ] Release app signed with your own keystore (not debug key)

## Note about "no laptop"
The app is only "no laptop" when the backend runs on a server that is always on.
A phone cannot host this FastAPI+Postgres backend; deploy the backend to a VPS/cloud.
