# Pulse-API

> Backend API service for the Pulse application — secure, scalable, and reliable business logic and data access.

![Django](https://img.shields.io/badge/Django-6.0.2-092E20?style=flat&logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/DRF-3.16.1-red?style=flat)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat&logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-12+-336791?style=flat&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-6.0+-DC382D?style=flat&logo=redis&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat)

---

## Table of Contents

- [Overview](#overview)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
  - [Environment Configuration](#environment-configuration)
  - [Database Setup](#database-setup)
- [Running the Application](#running-the-application)
- [Docker Deployment](#docker-deployment)
- [API Modules](#api-modules)
  - [Client Module](#client-module)
  - [Project Module](#project-module)
  - [User Module](#user-module)
  - [Resource Allocation](#resource-allocation)
- [Authentication](#authentication)
- [Async Task Processing](#async-task-processing)
- [API Documentation](#api-documentation)
- [Development](#development)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Changelog](#changelog)

---

## Overview

Pulse-API is a RESTful backend service built with Django and Django REST Framework. It powers the Pulse application with multi-tenant client management, project tracking, resource allocation, and async task processing.

**Key capabilities:**
- Multi-tenant architecture with subscription-tiered resource allocation
- JWT authentication with Google OAuth support
- Auto-scaling resource management (CPU, Memory, Storage, Bandwidth)
- Async task processing via Celery + Redis
- AWS S3 integration for file storage
- Auto-generated OpenAPI documentation

---

## Tech Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Framework | Django | 6.0.2 |
| API Layer | Django REST Framework | 3.16.1 |
| Auth | djangorestframework-simplejwt | 5.5.1 |
| OAuth | google-auth-oauthlib | 1.2.4 |
| Database | PostgreSQL + psycopg | 12+ / 3.3.2 |
| Task Queue | Celery | 5.6.2 |
| Broker | Redis | 7.3.0 |
| Task Scheduler | django-celery-beat | 2.9.0 |
| File Storage | django-storages + boto3 | 1.14.6 / 1.42.74 |
| API Schema | drf-spectacular | 0.29.0 |
| CORS | django-cors-headers | 4.9.0 |

<details>
<summary>Full dependency list</summary>

```
asgiref==3.11.1
attrs==25.4.0
Django==6.0.2
djangorestframework==3.16.1
djangorestframework_simplejwt==5.5.1
drf-spectacular==0.29.0
inflection==0.5.1
jsonschema==4.26.0
jsonschema-specifications==2025.9.1
psycopg==3.3.2
psycopg-binary==3.3.2
PyJWT==2.11.0
python-dotenv==1.2.1
PyYAML==6.0.3
referencing==0.37.0
rpds-py==0.30.0
sqlparse==0.5.5
tzdata==2025.3
uritemplate==4.2.0
django-cors-headers==4.9.0
google-auth==2.48.0
google-auth-oauthlib==1.2.4
django-storages==1.14.6
boto3==1.42.74
celery==5.6.2
redis==7.3.0
django-celery-beat==2.9.0
requests==2.32.5
```
</details>

---

## Project Structure

```
Pulse-API/
├── pulse/                          # Django project configuration
│   ├── settings.py                 # Settings & configuration
│   ├── urls.py                     # Root URL routing
│   ├── celery.py                   # Celery configuration
│   ├── wsgi.py
│   └── asgi.py
│
├── pulse_app/                      # Main application
│   ├── migrations/                 # Database migrations
│   ├── models/                     # Data models
│   │   ├── client.py
│   │   ├── project.py
│   │   ├── user.py
│   │   ├── resource.py
│   │   └── base.py
│   ├── views/                      # API viewsets
│   │   ├── client_views.py
│   │   ├── project_views.py
│   │   ├── user_views.py
│   │   └── resource_views.py
│   ├── serializers/                # DRF serializers
│   ├── permissions/                # Custom permission classes
│   │   ├── is_client_owner.py
│   │   ├── is_project_member.py
│   │   └── is_user_admin.py
│   ├── tasks/                      # Async tasks
│   │   ├── email_tasks.py
│   │   ├── resource_tasks.py
│   │   └── sync_tasks.py
│   ├── utils/                      # Helpers & integrations
│   │   ├── validators.py
│   │   ├── helpers.py
│   │   ├── aws_service.py
│   │   └── currency.py
│   ├── filters/
│   ├── admin.py
│   └── urls.py
│
├── manage.py
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Getting Started

### Prerequisites

- Python 3.12+
- PostgreSQL 12+
- Redis 6.0+
- Docker & Docker Compose *(optional)*

### Installation

**1. Clone the repository**
```bash
git clone https://github.com/Icanio-Pulse/Pulse-API.git
cd Pulse-API
git checkout dev
```

**2. Create and activate a virtual environment**
```bash
python -m venv venv

# macOS/Linux
source venv/bin/activate

# Windows
venv\Scripts\activate
```

**3. Install dependencies**
```bash
pip install -r requirements.txt
```

### Environment Configuration

```bash
cp .env.example .env
```

Edit `.env` with your values:

```env
# Django
DEBUG=True
SECRET_KEY=your-secret-key-here
ALLOWED_HOSTS=localhost,127.0.0.1

# Database
DATABASE_NAME=pulse_db
DATABASE_USER=postgres
DATABASE_PASSWORD=your-password
DATABASE_HOST=localhost
DATABASE_PORT=5432

# Redis
REDIS_URL=redis://localhost:6379/0

# JWT
JWT_SECRET=your-jwt-secret
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_HOURS=1
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

# AWS S3
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
AWS_STORAGE_BUCKET_NAME=pulse-storage
AWS_S3_REGION_NAME=us-east-1

# Google OAuth
GOOGLE_CLIENT_ID=your-google-client-id
GOOGLE_CLIENT_SECRET=your-google-client-secret

# Email
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
```

### Database Setup

```bash
python manage.py migrate
python manage.py createsuperuser

# Optional: load seed data
python manage.py loaddata initial_data
```

---

## Running the Application

Start all required services in separate terminals:

```bash
# Terminal 1 — Redis
redis-server

# Terminal 2 — Celery Worker
celery -A pulse worker -l info

# Terminal 3 — Celery Beat (Scheduler)
celery -A pulse beat -l info

# Terminal 4 — Django Dev Server
python manage.py runserver
```

The API will be available at `http://localhost:8000/api/v1/`

---

## Docker Deployment

**Build and run with a single command:**

```bash
docker-compose up -d
```

This starts: PostgreSQL, Redis, Django API, Celery Worker, and Celery Beat.

<details>
<summary>docker-compose.yml</summary>

```yaml
version: '3.8'

services:
  db:
    image: postgres:15
    environment:
      POSTGRES_DB: pulse_db
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: password
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"

  redis:
    image: redis:7
    ports:
      - "6379:6379"

  api:
    build: .
    command: >
      sh -c "python manage.py migrate &&
             python manage.py runserver 0.0.0.0:8000"
    environment:
      DEBUG: "False"
      DATABASE_NAME: pulse_db
      DATABASE_USER: postgres
      DATABASE_PASSWORD: password
      DATABASE_HOST: db
      REDIS_URL: redis://redis:6379/0
    ports:
      - "8000:8000"
    depends_on:
      - db
      - redis
    volumes:
      - .:/app

  celery_worker:
    build: .
    command: celery -A pulse worker -l info
    environment:
      DATABASE_HOST: db
      REDIS_URL: redis://redis:6379/0
    depends_on:
      - db
      - redis

  celery_beat:
    build: .
    command: celery -A pulse beat -l info
    environment:
      DATABASE_HOST: db
      REDIS_URL: redis://redis:6379/0
    depends_on:
      - db
      - redis

volumes:
  postgres_data:
```
</details>

---

## API Modules

### Client Module

Manages client organizations and their subscription configurations.

**Model fields:** `name`, `email`, `industry`, `currency`, `subscription_tier` (`starter` | `professional` | `enterprise`), `is_active`

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/clients/` | List all clients (paginated) |
| POST | `/api/v1/clients/` | Create a new client |
| GET | `/api/v1/clients/{id}/` | Get client details |
| PUT | `/api/v1/clients/{id}/` | Update client |
| DELETE | `/api/v1/clients/{id}/` | Delete client |
| POST | `/api/v1/clients/{id}/generate-currency/` | Auto-generate currency from client data |

---

### Project Module

Manages projects within clients, including budget and resource allocation.

**Model fields:** `client` (FK), `name`, `description`, `status` (`active` | `inactive` | `archived`), `budget`, `allocated_resources` (JSON), `created_by` (FK)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/projects/` | List all projects |
| POST | `/api/v1/projects/` | Create a new project |
| GET | `/api/v1/projects/{id}/` | Get project details |
| PUT | `/api/v1/projects/{id}/` | Update project |
| DELETE | `/api/v1/projects/{id}/` | Delete project |
| GET | `/api/v1/projects/{id}/resources/` | Get resource allocation |
| POST | `/api/v1/projects/{id}/allocate-resources/` | Allocate resources to project |

---

### User Module

Handles authentication, profiles, and role-based access control.

**Model fields:** `username`, `email`, `client` (FK), `role` (`admin` | `manager` | `developer` | `viewer`), `department`, `phone_number`, `profile_picture`, `is_verified`

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/auth/register/` | Register a new user |
| POST | `/api/v1/auth/login/` | Login and receive JWT tokens |
| POST | `/api/v1/auth/refresh/` | Refresh access token |
| POST | `/api/v1/auth/logout/` | Logout user |
| POST | `/api/v1/auth/google/` | Google OAuth login |
| GET | `/api/v1/users/profile/` | Get current user's profile |
| PUT | `/api/v1/users/profile/` | Update user profile |
| GET | `/api/v1/users/` | List all users *(admin only)* |
| POST | `/api/v1/users/{id}/change-role/` | Change a user's role |

**Role permissions:**

| Role | Access Level |
|------|-------------|
| Admin | Full system access |
| Manager | Project and team management |
| Developer | Development resource access |
| Viewer | Read-only access |

---

### Resource Allocation

Manages compute, storage, network, and API resources across clients and projects.

**Resource tiers:**

| Resource | Starter | Professional | Enterprise |
|----------|---------|--------------|------------|
| CPU | 1 core | 4 cores | Custom |
| Memory | 1 GB | 8 GB | Custom |
| Storage | 10 GB | 100 GB | Unlimited |
| Bandwidth | 50 GB/mo | 500 GB/mo | Unlimited |

**Auto-scaling rules:**
- CPU scales up (+1 core) when usage exceeds 80%
- CPU scales down (-1 core) after 30 minutes below 30% usage
- Storage auto-expands up to the client's tier limit

**Metrics endpoint example:**
```json
GET /api/v1/resources/metrics/

{
  "project_id": "proj-123",
  "cpu_usage": "45%",
  "memory_usage": "60%",
  "storage_usage": "35%",
  "bandwidth_usage": "120 GB/500 GB",
  "api_calls_today": 45000,
  "cost_breakdown": {
    "compute": "$120.00",
    "storage": "$25.00",
    "bandwidth": "$45.00",
    "total_month": "$2850.00"
  }
}
```

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/resources/` | List all resource allocations |
| GET | `/api/v1/resources/{id}/` | Get allocation details |
| POST | `/api/v1/resources/allocate/` | Create new allocation |
| PUT | `/api/v1/resources/{id}/` | Update allocation |
| DELETE | `/api/v1/resources/{id}/` | Remove allocation |
| GET | `/api/v1/resources/{id}/metrics/` | Get usage metrics |
| POST | `/api/v1/resources/{id}/scale/` | Manually trigger scaling |

---

## Authentication

Pulse-API uses **JWT authentication** with optional **Google OAuth**.

**Standard login flow:**

```bash
# 1. Register
POST /api/v1/auth/register/
{ "username": "jane", "email": "jane@example.com", "password": "secure123" }

# 2. Login → receive tokens
POST /api/v1/auth/login/
{ "username": "jane", "password": "secure123" }
# → { "access": "eyJ...", "refresh": "eyJ...", "user": {...} }

# 3. Make authenticated requests
GET /api/v1/projects/
Authorization: Bearer eyJ...

# 4. Refresh when access token expires
POST /api/v1/auth/refresh/
{ "refresh": "eyJ..." }
```

**Google OAuth:**
```bash
POST /api/v1/auth/google/
{ "token": "google_id_token" }
# → { "access": "...", "refresh": "...", "user": {...} }
```

---

## Async Task Processing

Background tasks run via **Celery** with **Redis** as the broker.

**Useful commands:**
```bash
# View active tasks
celery -A pulse inspect active

# View scheduled tasks
celery -A pulse inspect scheduled

# Clear all queued tasks
celery -A pulse purge

# Launch Flower monitoring UI (http://localhost:5555)
pip install flower
celery -A pulse flower
```

**Scheduled tasks (Celery Beat):**

| Task | Schedule |
|------|----------|
| `check_resource_usage` | Every hour |
| `cleanup_sessions` | Daily at 2:00 AM |
| `generate_reports` | Daily at 3:00 AM |

---

## API Documentation

When the server is running, interactive API docs are available at:

| Format | URL |
|--------|-----|
| Swagger UI | `http://localhost:8000/api/schema/swagger-ui/` |
| ReDoc | `http://localhost:8000/api/schema/redoc/` |
| OpenAPI Schema | `http://localhost:8000/api/schema/` |

---

## Development

**Run tests:**
```bash
python manage.py test

# With coverage
pip install coverage
coverage run --source='.' manage.py test
coverage report
coverage html
```

**Lint and format:**
```bash
flake8 pulse_app/
black pulse_app/
mypy pulse_app/
```

**Fixtures:**
```bash
python manage.py dumpdata pulse_app > fixture.json
python manage.py loaddata fixture.json
```

**Test with curl:**
```bash
# Get access token
curl -X POST http://localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"password"}'

# List clients
curl -H "Authorization: Bearer ACCESS_TOKEN" \
  http://localhost:8000/api/v1/clients/
```

---

## Troubleshooting

| Error | Cause | Fix |
|-------|-------|-----|
| `could not translate host name "db"` | Wrong `DATABASE_HOST` | Use `localhost` outside Docker; use service name (`db`) inside |
| `Connection refused from localhost:6379` | Redis not running | Run `redis-server` or start the Redis Docker container |
| `No workers available` | Celery worker not started | Run `celery -A pulse worker -l info` |
| `Token has invalid signature` | JWT access token expired | Call `POST /api/v1/auth/refresh/` with your refresh token |

---

## Contributing

**Branch strategy:**
- `main` — production-ready code
- `dev` — integration branch
- `feature/*` — new features
- `bugfix/*` — bug fixes
- `hotfix/*` — urgent production patches

**Commit format:**
```
<type>(<scope>): <subject>

Types: feat, fix, docs, style, refactor, perf, test, chore
Scope: client, project, user, resource, auth

Examples:
feat(resource): add auto-scaling for CPU allocation
fix(auth): resolve JWT refresh token expiration bug
```

**Pull request process:**
1. Branch off `dev`
2. Write code and tests
3. Push and open a PR against `dev`
4. Ensure all tests pass
5. Request a code review
6. Merge after approval

---

## Changelog

### v1.0.0 — Current
- Initial release: Client, Project, User, and Resource modules
- JWT authentication with Google OAuth
- Resource allocation and auto-scaling
- Async task processing with Celery
- AWS S3 integration
- OpenAPI documentation via drf-spectacular

### Roadmap
- On process ...

---

## Support

- **Docs:** [API Documentation](http://localhost:8000/api/schema/swagger-ui/)
- **Issues:** [GitHub Issues](https://github.com/Icanio-Pulse/Pulse-API/issues)
- **Email:** hubertspencer37@gmail.com
- **Slack:** `#pulse-api-support`

---

*API Version: v1 · Django: 6.0.2 · Python: 3.12+ · Last updated: March 30, 2026*
