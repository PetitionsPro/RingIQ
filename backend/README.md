# Voice Booking Backend

FastAPI-based backend system for voice-driven booking of home-services contractors.

## Quick Start

1. **Copy environment variables**
   ```bash
   cp .env.example .env
   ```
   
   Edit `.env` and configure any required API keys

2. **Start all services with Docker Compose**
   ```bash
   docker compose up -d
   ```

3. **Access the API**
   - API: http://localhost:8000
   - API Docs (Swagger): http://localhost:8000/docs
   - Health Check: http://localhost:8000/health

For detailed setup instructions, troubleshooting, and deployment guides, see the [main README](../README.md).

## Project Structure

```
backend/
├── app/                        # Application code
│   ├── api/                    # API routes and HTTP handling
│   ├── services/               # Business logic layer
│   ├── repositories/           # Data access layer
│   ├── agents/                 # AI agents
│   ├── workflows/              # Workflow orchestration
│   ├── agentos/                # AgentOS integration
│   ├── conversation/           # Conversation management
│   ├── main.py                 # FastAPI application entry point
│   ├── config.py               # Configuration management
│   ├── db.py                   # Database connection pool
│   └── redis_helpers.py        # Redis primitives
├── migrations/                 # Database migrations
├── scripts/                    # Utility scripts
├── tests/                      # Test suite
├── docker-compose.yml          # Docker services configuration
├── Dockerfile                  # Application container
├── requirements.txt            # Python dependencies
└── .env                        # Environment variables (not in git)
```

## Development

### Running Tests
```bash
pytest tests/
```

### Database Reset
```bash
docker compose run --rm app python scripts/reset_and_seed_db.py
```

### Viewing Logs
```bash
docker compose logs -f app
```

## API Endpoints

### POST /chat/message
Process a text message and return the agent's response.

### POST /chat/audio
Process audio input and return streaming audio response. See [Audio Testing Guide](../docs/AUDIO_TESTING.md) for detailed testing instructions.

### GET /health
Health check endpoint that verifies connectivity to PostgreSQL and Redis.

For complete API documentation, visit http://localhost:8000/docs after starting the services.
