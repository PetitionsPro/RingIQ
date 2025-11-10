# Quick Start Guide

Get the Voice Booking MVP running in under 5 minutes!

## Prerequisites

- Docker and Docker Compose installed
- Git (to clone the repository)

## Steps

### 1. Clone and Setup

```bash
# Clone the repository
git clone <repository-url>
cd voice-booking-mvp

# Copy environment file
cp .env.example .env
```

### 2. Start Services

```bash
# Start all services (PostgreSQL, Redis, and the app)
docker-compose up -d
```

This command will:
- Download required Docker images
- Build the application container
- Start PostgreSQL with automatic schema initialization
- Start Redis
- Start the FastAPI application
- Wait for all health checks to pass

### 3. Verify Everything is Running

```bash
# Check service status
docker-compose ps

# All services should show "Up (healthy)"
```

Expected output:
```
NAME                IMAGE                  STATUS
voiceai-app         voiceai-app            Up (healthy)
voiceai-postgres    postgres:15-alpine     Up (healthy)
voiceai-redis       redis:7-alpine         Up (healthy)
```

### 4. Test the API

```bash
# Check health endpoint
curl http://localhost:8000/health

# Test chat endpoint
curl -X POST http://localhost:8000/chat/message \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "test-session-1",
    "transcript": "I need a plumber in Brooklyn",
    "user_id": "user-123"
  }'
```

### 5. Explore the API

Open your browser and visit:
- **API Documentation**: http://localhost:8000/docs
- **Alternative Docs**: http://localhost:8000/redoc

## What's Next?

### View Logs

```bash
# View all logs
docker-compose logs -f

# View app logs only
docker-compose logs -f app
```

### Access Database

```bash
# Connect to PostgreSQL
docker-compose exec postgres psql -U voiceai -d voiceai

# Run a query
docker-compose exec postgres psql -U voiceai -d voiceai -c "SELECT * FROM contractors LIMIT 5;"
```

### Access Redis

```bash
# Connect to Redis CLI
docker-compose exec redis redis-cli

# Check keys
docker-compose exec redis redis-cli KEYS "*"
```

### Stop Services

```bash
# Stop all services
docker-compose down

# Stop and remove all data (WARNING: deletes database)
docker-compose down -v
```

## Troubleshooting

### Port Already in Use

If you see "port is already allocated" errors:

```bash
# Check what's using the port
# Windows
netstat -ano | findstr :8000

# Linux/Mac
lsof -i :8000

# Change the port in docker-compose.yml
# Edit the ports section for the app service:
ports:
  - "8001:8000"  # Use 8001 instead of 8000
```

### Services Not Healthy

If services show "unhealthy" status:

```bash
# Check logs for errors
docker-compose logs postgres
docker-compose logs redis
docker-compose logs app

# Restart services
docker-compose restart
```

### Database Connection Errors

```bash
# Verify PostgreSQL is running
docker-compose ps postgres

# Check PostgreSQL logs
docker-compose logs postgres

# Manually test connection
docker-compose exec postgres psql -U voiceai -d voiceai -c "SELECT 1;"
```

## Example Conversation Flow

Here's a complete booking flow you can test:

```bash
# 1. Search for contractors
curl -X POST http://localhost:8000/chat/message \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "demo-session",
    "transcript": "Find me a plumber in Brooklyn"
  }'

# 2. Get a quote
curl -X POST http://localhost:8000/chat/message \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "demo-session",
    "transcript": "How much for 2 hours?"
  }'

# 3. Hold a contractor
curl -X POST http://localhost:8000/chat/message \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "demo-session",
    "transcript": "Hold the first contractor"
  }'

# 4. Confirm booking
curl -X POST http://localhost:8000/chat/message \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "demo-session",
    "transcript": "Yes, confirm the booking"
  }'
```

## Next Steps

- Read the full [README.md](README.md) for detailed documentation
- Check [DEPLOYMENT.md](DEPLOYMENT.md) for production deployment
- Review [dev-commands.md](dev-commands.md) for development commands
- Explore the API at http://localhost:8000/docs

## Need Help?

- Check the [Troubleshooting section in README.md](README.md#troubleshooting)
- Review application logs: `docker-compose logs -f app`
- Check service health: `docker-compose ps`
