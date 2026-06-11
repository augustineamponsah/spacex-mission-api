# Mission Task Manager 🚀

A production-style REST API for managing SpaceX mission tasks — built with **FastAPI**, **PostgreSQL**, and **Redis**, integrated with the public **SpaceX API**, secured with **JWT authentication**, and fully **Dockerised**.

Create and track tasks against real SpaceX launches, with live launch data pulled from the SpaceX API and cached in Redis to keep response times low.

## Features

- **Full CRUD task management** — create, read, update, and delete mission tasks tied to real SpaceX launches
- **Live SpaceX data** — fetches launch and rocket details from the public SpaceX API (v3)
- **Redis caching** — external API responses are cached, cutting repeat-request latency dramatically
- **JWT authentication** — register/login flow with token-protected endpoints
- **PostgreSQL + SQLAlchemy** — relational persistence with proper models and schemas
- **Pydantic validation** — typed request/response schemas on every endpoint
- **Test suite** — pytest coverage of the core task endpoints
- **Docker support** — one command spins up the API, PostgreSQL, and Redis together

## Tech Stack

| Layer | Technology |
|---|---|
| API framework | FastAPI (Python 3.12) |
| Database | PostgreSQL + SQLAlchemy |
| Caching | Redis |
| Auth | JWT (OAuth2 password flow) |
| External data | SpaceX REST API v3 |
| Testing | pytest |
| Containerisation | Docker + Docker Compose |

## Project Structure

```
mission-task-manager/
├── main.py            # App entrypoint
├── routes.py          # API endpoints
├── models.py          # SQLAlchemy models
├── schemas.py         # Pydantic schemas
├── database.py        # DB session/engine setup
├── spacex.py          # SpaceX API client
├── cache.py           # Redis caching layer
├── config.py          # Settings & environment config
├── conftest.py        # Test fixtures
├── test_tasks.py      # Endpoint tests
├── docs/
│   └── MissionTaskManager.postman_collection.json
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

## Quick Start (Docker — recommended)

```bash
git clone https://github.com/YOUR_USERNAME/mission-task-manager.git
cd mission-task-manager
cp .env.example .env        # fill in your own values
docker compose up --build
```

The API is now running at **http://localhost:8000** — interactive docs at **http://localhost:8000/docs**.

## Quick Start (local)

Requires Python 3.12+, PostgreSQL, and Redis running locally.

```bash
python -m venv venv
venv\Scripts\activate        # Windows (use source venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
cp .env.example .env         # fill in your own values
uvicorn main:app --reload
```

## Environment Variables

Copy `.env.example` to `.env` and set:

```
DATABASE_URL=postgresql://user:password@localhost:5432/missions
REDIS_URL=redis://localhost:6379
SECRET_KEY=your-secret-key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

## Example Requests

**Register and log in:**

```bash
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "astro", "password": "secure123"}'

curl -X POST http://localhost:8000/auth/login \
  -d "username=astro&password=secure123"
```

**Create a task (authenticated):**

```bash
curl -X POST http://localhost:8000/tasks \
  -H "Authorization: Bearer <your_token>" \
  -H "Content-Type: application/json" \
  -d '{"title": "Prep payload checklist", "flight_number": 65, "status": "pending"}'
```

**Get launch details (cached via Redis):**

```bash
curl http://localhost:8000/launches/65
```

A full **Postman collection** with every endpoint is included in [`docs/`](docs/).

## Running Tests

```bash
pytest -v
```

## What I Learned Building This

- Designing a layered FastAPI application with clear separation between routes, models, schemas, and external services
- Implementing a Redis caching strategy for third-party API calls and measuring the latency improvement
- Securing endpoints with JWT and the OAuth2 password flow
- Writing endpoint tests with pytest fixtures and a test database
- Containerising a multi-service application (API + PostgreSQL + Redis) with Docker Compose

## Roadmap

- [ ] Migrate SpaceX integration from v3 to v4 of their API
- [ ] Add Alembic migrations
- [ ] CI pipeline with GitHub Actions (lint + tests)
- [ ] Rate limiting on public endpoints

---

Built by **Augustine Amponsah** — [LinkedIn](www.linkedin.com/in/augustine-a-a8142b19b) · [GitHub](https://github.com/augustineamponsah/)
