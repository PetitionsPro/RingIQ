# Voice Booking MVP

A voice-driven booking system for home-services contractors.

## Project Structure

```
.
├── backend/           # Backend API and services (FastAPI)
├── frontend/          # Frontend application (coming soon)
├── docs/              # Documentation
├── .git/              # Git repository
├── .github/           # GitHub configuration
├── .kiro/             # Kiro IDE configuration
└── README.md          # This file
```

## Frontend

A simple push-to-talk web interface for voice interactions. See [frontend/README.md](frontend/README.md) for details.

**Quick Start:**
```bash
cd frontend
python -m http.server 3000
```
Then open http://localhost:3000 in your browser.

## Backend

The backend is a FastAPI-based system with the following features:

## Features

- Voice-driven booking interface
- Redis-based distributed locking and session management
- PostgreSQL for persistent data storage
- Agno agent framework for conversational AI
- Idempotent operations and conflict prevention
- AgentOps observability for workflow tracking and debugging

## Prerequisites

- Docker and Docker Compose
- Python 3.11+ (for local development)

## Quick Start

### Complete System (Backend + Frontend)

1. **Start Backend**
   ```bash
   cd backend
   cp .env.example .env
   # Edit .env and add your API keys (DEEPGRAM_API_KEY, OPENAI_API_KEY, etc.)
   docker compose up -d
   ```

2. **Start Frontend**
   ```bash
   cd frontend
   python -m http.server 3000
   ```

3. **Open Browser**
   - Frontend UI: http://localhost:3000
   - API Docs: http://localhost:8000/docs

4. **Try It Out**
   - Press and hold the microphone button
   - Say "I need a plumber in Brooklyn"
   - Release and listen to the response!

**New to the project?** See [frontend/QUICKSTART.md](frontend/QUICKSTART.md) for detailed setup.

For backend-only setup and development, see [backend/README.md](backend/README.md).

## Backend Setup with Docker

Navigate to the backend directory:
```bash
cd backend
```

Then follow these steps:

1. **Clone the repository and navigate to the project directory**

2. **Copy environment variables**
   ```bash
   cp .env.example .env
   ```
   
   Edit `.env` and configure any required API keys (AGNO_CONFIG, AGENTOPS_API_KEY, DEEPGRAM_KEY, GOOGLE_TTS_KEY)

3. **Start all services with Docker Compose**
   ```bash
   docker compose up -d
   ```
   
   This will:
   - Start PostgreSQL with automatic schema initialization and seed from `migrations/001_schema.sql` and `migrations/002_seed_data.sql`
   - Start Redis with health checks
   - Build and start the FastAPI application
   - Wait for database and Redis to be healthy before starting the app

4. **Verify services are running**
   ```bash
   docker compose ps
   ```
   
   All services should show status "Up (healthy)"

5. **Check application logs**
   ```bash
   docker compose logs -f app
   ```

6. **Access the API**
   - API: http://localhost:8000
   - API Docs (Swagger): http://localhost:8000/docs
   - Health Check: http://localhost:8000/health

7. **Test the chat endpoint**
   ```bash
   curl -X POST http://localhost:8000/chat/message \
     -H "Content-Type: application/json" \
     -d '{
       "session_id": "test-session-1",
       "transcript": "I need a plumber in Brooklyn",
       "user_id": "user-123"
     }'
   ```

## Database reset and seed

If you need to reset the database to a clean state and seed minimal data (users, contractors, specializations, and rates), use the provided script. It will:

- Drop and recreate all tables and constraints (safe to run repeatedly)
- Seed default users, contractors, specializations, and contractor-specializations

With Docker (recommended):

```bash
docker compose run --rm app python scripts/reset_and_seed_db.py
```

Locally (without Docker, ensure PostgreSQL is running and DB_URL is set):

```bash
export DB_URL=postgresql://voiceai:voiceai@localhost:5432/voiceai
python scripts/reset_and_seed_db.py
```

When should you run it?

- Fresh setup with empty volumes: you do not need to run it. Postgres automatically applies `migrations/001_schema.sql` and `migrations/002_seed_data.sql` on first boot because the `migrations/` folder is mounted into the Postgres init directory.
- Resetting or demo prep: run it any time after Postgres is healthy to wipe existing data and reseed a known baseline.
- Full clean reset: run `docker compose down -v` to remove volumes (wipes data), then `docker compose up -d` and optionally run the script again if you want to guarantee a consistent baseline.

Order of operations (safe defaults):

```bash
# Start infra
docker compose up -d postgres redis

# Wait until healthy
docker compose ps

# Run seed as a one-off (optional if this is the first boot of a fresh volume)
docker compose run --rm app python scripts/reset_and_seed_db.py

# Start the app (if not already running)
docker compose up -d app
```

Should this run inside Dockerfile or always on app start?

- Recommended: Do not bake seeding into the Dockerfile or the app’s startup. Seeding is environment/state specific and should be an explicit, one-off operation.
- Optional: You can add a transient Compose service to run the seed script when you need it.

Example optional Compose service (add to `docker-compose.yml`):

```yaml
   db-seed:
      build:
         context: .
         dockerfile: Dockerfile
      depends_on:
         postgres:
            condition: service_healthy
      environment:
         DB_URL: postgresql://voiceai:voiceai@postgres:5432/voiceai
      command: python scripts/reset_and_seed_db.py
      restart: "no"
      profiles: ["seed"]
```

Run it on demand with:

```bash
docker compose --profile seed up db-seed --build --abort-on-container-exit
```

After seeding, you can run a quick smoke scenario to validate end-to-end booking:

```bash
docker compose run --rm app python scripts/smoke_kitchen_boston.py
```

## Managing Services

```bash
# Stop all services
docker-compose down

# Stop and remove volumes (WARNING: deletes all data)
docker-compose down -v

# Restart a specific service
docker-compose restart app

# View service status
docker-compose ps

# Follow logs for all services
docker-compose logs -f

# Follow logs for specific service
docker-compose logs -f app

# Execute command in running container
docker-compose exec app python -c "print('Hello')"

# Rebuild and restart after code changes
docker-compose up -d --build app
```

## Local Development (without Docker)

Navigate to the backend directory first:
```bash
cd backend
```

1. **Create and activate virtual environment**
   ```bash
   # Windows
   py -m venv venv
   .\venv\Scripts\Activate.ps1
   
   # Linux/Mac
   python3 -m venv venv
   source venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Start PostgreSQL and Redis with Docker**
   ```bash
   docker-compose up -d postgres redis
   ```
   
   Wait for services to be healthy:
   ```bash
   docker-compose ps
   ```

4. **Set up environment variables**
   ```bash
   # Copy .env.example to .env and configure
   cp .env.example .env
   ```
   
   For local development, use:
   ```
   DB_URL=postgresql://voiceai:voiceai@localhost:5432/voiceai
   REDIS_URL=redis://localhost:6379/0
   ```

5. **Run database migrations**
   ```bash
   # Windows (using docker-compose exec)
   docker compose exec postgres psql -U voiceai -d voiceai -f /docker-entrypoint-initdb.d/001_schema.sql
   
   # Or with psql installed locally
   psql postgresql://voiceai:voiceai@localhost:5432/voiceai -f migrations/001_schema.sql
   ```

   Alternatively, use the Python reset-and-seed script after Postgres is up (creates schema and seeds data in one step):
   ```bash
   export DB_URL=postgresql://voiceai:voiceai@localhost:5432/voiceai
   python scripts/reset_and_seed_db.py
   ```

6. **Run the application**
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
   
   The `--reload` flag enables auto-reload on code changes

7. **Verify the application**
   ```bash
   curl http://localhost:8000/health
   ```

## Running Tests

```bash
# Run all tests
pytest app/tests/

# Run specific test file
pytest app/tests/test_redis_helpers.py

# Run with verbose output
pytest app/tests/ -v

# Run with coverage
pytest app/tests/ --cov=app
```

## Troubleshooting

### Database Connection Issues

If you see database connection errors:

1. **Check if PostgreSQL is running**
   ```bash
   docker-compose ps postgres
   ```

2. **Check PostgreSQL logs**
   ```bash
   docker-compose logs postgres
   ```

3. **Verify database credentials in .env match docker-compose.yml**

4. **Test connection manually**
   ```bash
   docker-compose exec postgres psql -U voiceai -d voiceai -c "SELECT 1;"
   ```

### Redis Connection Issues

1. **Check if Redis is running**
   ```bash
   docker-compose ps redis
   ```

2. **Test Redis connection**
   ```bash
   docker-compose exec redis redis-cli ping
   ```

### Application Won't Start

1. **Check application logs**
   ```bash
   docker-compose logs app
   ```

2. **Rebuild the container**
   ```bash
   docker-compose build app
   docker-compose up -d app
   ```

3. **Check for port conflicts**
   ```bash
   # Windows
   netstat -ano | findstr :8000
   
   # Linux/Mac
   lsof -i :8000
   ```

### Migrations Not Applied

If tables are missing:

1. **Check if migrations ran**
   ```bash
   docker-compose exec postgres psql -U voiceai -d voiceai -c "\dt"
   ```

2. **Manually run migrations**
   ```bash
   docker compose exec postgres psql -U voiceai -d voiceai -f /docker-entrypoint-initdb.d/001_schema.sql
   docker compose exec postgres psql -U voiceai -d voiceai -f /docker-entrypoint-initdb.d/002_seed_data.sql
   # Or run: docker compose run --rm app python scripts/reset_and_seed_db.py
   ```

### Session Lock Timeout

If you see "Session busy" errors frequently:

1. **Check LOCK_TTL_MS in .env** (default: 5000ms)
2. **Verify Redis is responding quickly**
3. **Check application logs for stuck operations**

## Observability

The system includes **LangSmith** integration for comprehensive LLM tracing and monitoring using OpenTelemetry.

**Quick Start**: See [LANGSMITH_INTEGRATION_COMPLETE.md](LANGSMITH_INTEGRATION_COMPLETE.md)

**Features**:
- Automatic tracing of all Agno agent LLM calls
- Full prompt and response logging
- Token usage and cost tracking
- Performance metrics and latency analysis
- Error tracking with full context
- Industry-standard OpenTelemetry instrumentation

**Setup**: Add your LangSmith API key to `.env`:
```bash
LANGSMITH_API_KEY=your-key-here
LANGSMITH_PROJECT=voice-booking-mvp
```

View traces at [https://smith.langchain.com/](https://smith.langchain.com/)

## Architecture

The application follows a clean layered architecture:

- **API Layer** (`app/api/`) - HTTP endpoints and request/response handling
- **Service Layer** (`app/services/`) - Business logic and orchestration
- **Repository Layer** (`app/repositories/`) - Data access and persistence
- **Agent Layer** (`app/agent/`) - AI agent and tools
- **Infrastructure** - Database, Redis, configuration

### Key Design Principles

1. **Safety First**: Idempotent operations, distributed locks, and database constraints prevent double-booking and race conditions
2. **Hybrid Intelligence**: Rules-first intent detection with LLM fallback optimizes cost and latency
3. **Dual-Layer State**: Redis for fast ephemeral state, Postgres for durable audit trail
4. **Tool-Based Architecture**: Agent delegates to specialized tools with structured JSON interfaces
5. **Observability**: Comprehensive audit logging with trace_id propagation

## Project Structure

```
.
├── app/
│   ├── api/                    # API routes and HTTP handling
│   │   └── routes.py           # FastAPI endpoints
│   ├── services/               # Business logic layer
│   │   ├── session_service.py  # Session state management
│   │   ├── intent_service.py   # Intent detection (rules + LLM)
│   │   ├── contractor_service.py # Contractor search and quotes
│   │   ├── hold_service.py     # Hold creation and cancellation
│   │   └── booking_service.py  # Booking confirmation and orchestration
│   ├── repositories/           # Data access layer
│   │   ├── contractor_repository.py # Contractor queries
│   │   ├── booking_repository.py    # Booking queries
│   │   ├── hold_repository.py       # Hold queries
│   │   ├── idempotency_repository.py # Idempotency cache
│   │   └── audit_repository.py      # Audit logging
│   ├── agent/                  # AI agent and tools
│   │   ├── agent_setup.py      # Agent configuration
│   │   └── tools/              # Agent tools
│   │       ├── provider_tool.py    # Provider search
│   │       ├── quote_tool.py       # Quote calculation
│   │       ├── hold_tool.py        # Hold management
│   │       └── booking_tool.py     # Booking confirmation
│   ├── tests/                  # Test suite
│   ├── main.py                 # FastAPI application entry point
│   ├── config.py               # Configuration management
│   ├── db.py                   # Database connection pool
│   ├── redis_helpers.py        # Redis primitives (locks, holds)
│   └── dependencies.py         # Dependency injection
├── migrations/                 # Database migrations
│   ├── 001_schema.sql          # Schema definition
│   └── 002_seed_data.sql       # Seed data
├── docker-compose.yml          # Docker services configuration
├── Dockerfile                  # Application container
└── requirements.txt            # Python dependencies
```

## Environment Variables

See `.env.example` for all available configuration options.

## API Endpoints

### POST /chat/message

Process a voice transcript and return the agent's response.

**Request Body:**
```json
{
  "session_id": "string (required)",
  "transcript": "string (required)",
  "user_id": "string (optional)"
}
```

**Response:**
```json
{
  "trace_id": "uuid",
  "reply_text": "string"
}
```

**Status Codes:**
- `200` - Success
- `409` - Session busy (concurrent request for same session)
- `500` - Internal server error

**Example:**
```bash
curl -X POST http://localhost:8000/chat/message \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "session-123",
    "transcript": "Find me a plumber in Manhattan",
    "user_id": "user-456"
  }'
```

### GET /health

Health check endpoint that verifies connectivity to PostgreSQL and Redis.

**Response:**
```json
{
  "status": "healthy",
  "postgres": "ok",
  "redis": "ok"
}
```

**Status Codes:**
- `200` - All services healthy
- `503` - One or more services degraded

## System Behavior

### Session Management
- Each session is locked during processing to prevent race conditions
- Session state is stored in Redis with automatic expiration
- Concurrent requests for the same session return 409 status

### Intent Detection
- Hybrid approach: rules-first for common intents, LLM fallback for complex cases
- Supported intents: search, quote, hold, cancel, confirm, status
- Automatic slot extraction and session state management

### Booking Safety
- **Idempotency**: Duplicate booking requests with same `idem_key` return cached response
- **Hold Mechanism**: Two-phase commit (Redis + Postgres) prevents double-booking
- **Exclusion Constraints**: Database-level prevention of overlapping bookings
- **Explicit Confirmation**: Agent never books without user saying "confirm", "yes confirm", or "go ahead"

### Audit Logging
- All operations logged to Postgres `audits` table
- Every request includes `trace_id` for end-to-end tracking
- Structured logging with JSON payloads for debugging

## Production Deployment

For detailed deployment instructions including cloud platforms (AWS, GCP, Azure) and Kubernetes, see [DEPLOYMENT.md](DEPLOYMENT.md).

### Quick Production Deployment with Docker Compose

1. **Create production environment file**
   ```bash
   cp .env.example .env.prod
   ```
   
   Configure production values:
   ```
   POSTGRES_PASSWORD=<strong-password>
   REDIS_PASSWORD=<strong-password>
   DB_URL=postgresql://voiceai:<strong-password>@postgres:5432/voiceai
   REDIS_URL=redis://:<strong-password>@redis:6379/0
   AGNO_CONFIG=<your-agno-config>
   DEEPGRAM_KEY=<your-deepgram-key>
   GOOGLE_TTS_KEY=<your-google-tts-key>
   ```

2. **Build and start services**
   ```bash
   docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   ```

3. **Run migrations**
   ```bash
   docker-compose exec postgres psql -U voiceai -d voiceai -f /docker-entrypoint-initdb.d/001_schema.sql
   docker-compose exec postgres psql -U voiceai -d voiceai -f /docker-entrypoint-initdb.d/002_seed_data.sql
   ```

4. **Verify deployment**
   ```bash
   curl http://localhost:8000/health
   ```

### Production Considerations

- **Reverse Proxy**: Use nginx or traefik in front of the app service
- **SSL/TLS**: Configure HTTPS certificates
- **Secrets Management**: Use Docker secrets or external secret managers
- **Monitoring**: Add Prometheus metrics and Grafana dashboards
- **Logging**: Configure centralized logging (ELK stack, CloudWatch, etc.)
- **Backups**: Set up automated PostgreSQL backups
- **Scaling**: Use `docker-compose up --scale app=3` for horizontal scaling
- **Resource Limits**: Add memory and CPU limits in docker-compose.prod.yml

### Environment Variables Reference

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DB_URL` | Yes | - | PostgreSQL connection string |
| `REDIS_URL` | Yes | - | Redis connection string |
| `LOCK_TTL_MS` | No | 5000 | Session lock timeout in milliseconds |
| `HOLD_TTL_SECS` | No | 120 | Hold expiration time in seconds |
| `AGNO_CONFIG` | No | - | Agno agent configuration |
| `OPENAI_API_KEY` | Yes | - | OpenAI API key for LLM (GPT-4o-mini) |
| `LANGSMITH_API_KEY` | No | - | LangSmith API key for tracing |
| `LANGSMITH_PROJECT` | No | voice-booking-mvp | LangSmith project name |
| `DEEPGRAM_KEY` | No | - | Deepgram API key for speech-to-text |
| `GOOGLE_TTS_KEY` | No | - | Google TTS API key |
| `APP_HOST` | No | 0.0.0.0 | Application host |
| `APP_PORT` | No | 8000 | Application port |

## License

MIT
