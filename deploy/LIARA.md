# Deploy Education backend on Liara (Docker) + Neon DB

This is the easiest always-on (laptop-off) option using an Iranian PaaS. The database is your existing Neon Postgres (already migrated).

## 1) What you do in Liara (I can’t sign up/pay for you)
1. Create a Liara account and a **Docker** app (platform: Docker).
2. Set the app port to **8000** (or set env `PORT=8000`).
3. Deploy this repo’s backend image. Liara can build from a Dockerfile in the repo:
   - Dockerfile: `backend/Dockerfile`
   - Build context: the **repo root** (`.`) — important because the Dockerfile copies `backend/...`
   (If Liara asks for a single context, point it at the repo root and the Dockerfile path above.)
4. Add a **Disk is NOT required** (stateless API). Enable HTTPS/domain (Liara gives a subdomain).

## 2) Environment variables (set in Liara dashboard — do NOT commit secrets)
- `ENVIRONMENT=production`
- `DEBUG=false`
- `SEED_DEMO_DATA=false`
- `RATE_LIMIT_ENABLED=true`
- `LOG_LEVEL=INFO`
- `LOG_FORMAT=json`
- `JWT_SECRET=<long random, 32+ chars>` (generate one; keep secret)
- `DATABASE_URL=<your Neon connection string>` (the `postgresql+psycopg://...neon.tech/...` one) — **secret**
- `CORS_ORIGINS=https://<your-liara-domain>`
- `TRUSTED_HOSTS=<your-liara-domain>` (host only, no scheme)

> The backend runs `alembic upgrade head` on start (see `backend/docker-entrypoint.sh`). Your Neon DB is already on head.

## 3) Verify
- Open `https://<your-liara-domain>/health` → should return `{"status":"ok","database":"ok",...}`
- Then create the first real admin (run once, inside the app container/console) with `deploy/bootstrap_admin.py` (or I can guide you with the exact command once the app is running).

## 4) Point the phone app (I do this)
Send me the final URL (`https://<your-liara-domain>`). I’ll build/install the Education APK with:
`flutter build apk --release --dart-define=API_BASE_URL=https://<your-liara-domain>/api/v1`

## Notes
- `.env` is git-ignored; never commit secrets. Rotate any secrets you pasted in chat.
- If Liara uses a different `$PORT`, the container now respects `$PORT` automatically.
