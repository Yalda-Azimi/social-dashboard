# EduBridge Consulting Platform

Educational consulting platform with Flutter mobile app and FastAPI backend.

## Architecture

- **Backend**: FastAPI (Python 3.12+) with PostgreSQL, SQLAlchemy 2.0, Alembic migrations
- **Mobile**: Flutter 3.x (Android/iOS) with Riverpod state management
- **Auth**: JWT with access/refresh tokens, RBAC (Admin, Consultant, Student, Parent)
- **Features**: Scheduling, Daily Study Reports, Parent Portal, Notifications, Direct Messaging

## Quick Start (Development)

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your settings
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Mobile (Android)
```bash
cd mobile
flutter pub get
# For device with USB debugging:
adb reverse tcp:8000 tcp:8000
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000/api/v1
# For emulator:
flutter run
```

## Production Deployment

### Prerequisites
- Docker & Docker Compose
- PostgreSQL 16+
- Domain with SSL certificate
- Strong JWT secret (32+ chars): `openssl rand -base64 48`

### Environment Variables (Production)
```bash
# Required
JWT_SECRET=your-32-char-minimum-secret
DATABASE_URL=postgresql+psycopg://user:pass@host:5432/edubridge
CORS_ORIGINS=https://your-app-domain.com
TRUSTED_HOSTS=api.your-domain.com

# Recommended
ENVIRONMENT=production
DEBUG=false
SEED_DEMO_DATA=false
RATE_LIMIT_ENABLED=true
LOG_LEVEL=INFO
LOG_FORMAT=json
```

### Deploy with Docker Compose
```bash
# Create .env.production with production values
cp backend/.env.production.example .env.production
# Edit .env.production with your secrets

docker-compose --env-file .env.production up -d --build

# Run migrations
docker-compose exec backend alembic upgrade head
```

### Mobile Release Build
```bash
cd mobile

# Android (Play Store)
flutter build appbundle --dart-define=API_BASE_URL=https://api.your-domain.com/api/v1

# iOS (App Store) - requires macOS + Xcode
flutter build ios --dart-define=API_BASE_URL=https://api.your-domain.com/api/v1 --release
```

## Key Features

### Role-Based Access
| Role | Capabilities |
|------|-------------|
| Admin | Full system access, user management, analytics |
| Consultant | Student management, scheduling, reports, messaging |
| Student | Daily reports, appointments, messaging consultant |
| Parent | View children's reports, appointments, messaging |

### Security
- JWT tokens with short expiry (30min access, 14d refresh)
- Rate limiting on auth/sensitive endpoints
- CORS & Trusted Hosts configuration
- Security headers (HSTS, CSP, X-Frame-Options)
- Cleartext HTTP disabled in release builds
- ProGuard/R8 obfuscation for Android release

### Scheduling Engine
- Consultant availability windows (recurring + specific dates)
- Blocked periods
- Conflict-free booking with partial unique index
- Change requests with approval workflow
- Timezone-aware (default Asia/Tehran, configurable)

### Daily Reports
- Submission deadline: 03:00 next day (configurable)
- Backfill window: 7 days (configurable)
- Automated missing report detection
- Consultant private notes
- Subject breakdown with study minutes

## API Documentation
- Development: `http://localhost:8000/docs`
- Production: Disabled by default

## Health Checks
- `GET /health` - Application + database status
- Docker HEALTHCHECK configured for both services

## Testing
```bash
# Backend
cd backend && .venv/bin/python -m pytest -q

# Mobile
cd mobile && flutter test && flutter analyze
```

## Project Structure
```
├── backend/
│   ├── app/
│   │   ├── api/           # FastAPI routes
│   │   ├── core/          # Config, database, errors, deps
│   │   ├── middleware/    # Custom middleware
│   │   ├── models/        # SQLAlchemy models
│   │   ├── repositories/  # Data access layer
│   │   ├── schemas/       # Pydantic schemas
│   │   └── services/      # Business logic
│   ├── alembic/           # Migrations
│   ├── tests/             # Pytest suite
│   ├── Dockerfile
│   ├── docker-entrypoint.sh
│   └── requirements.txt
├── mobile/
│   ├── lib/
│   │   ├── core/          # API, router, session, theme, i18n
│   │   └── ui/            # Pages, widgets
│   ├── android/           # Android config
│   └── test/              # Widget tests
├── docker-compose.yml
├── .dockerignore
└── .gitignore
```

## License
Proprietary - All rights reserved.
