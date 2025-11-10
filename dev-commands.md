# Development Commands Quick Reference

## Virtual Environment

### Activate Virtual Environment
```bash
# Windows PowerShell
.\venv\Scripts\Activate.ps1

# Windows CMD
.\venv\Scripts\activate.bat

# Linux/Mac
source venv/bin/activate
```

### Deactivate Virtual Environment
```bash
deactivate
```

## Testing

### Run Database Connection Test
```bash
python test_db_connection.py
```

### Run Quick Verification
```bash
python verify_db.py
```

### Run All Tests (when available)
```bash
pytest app/tests/
```

## Docker Services

### Start All Services
```bash
docker-compose up -d
```

### Start Only Database and Redis
```bash
docker-compose up -d postgres redis
```

### Stop All Services
```bash
docker-compose down
```

### Stop and Remove Volumes (WARNING: Deletes all data)
```bash
docker-compose down -v
```

### View Service Logs
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f app
docker-compose logs -f postgres
docker-compose logs -f redis
```

### Check Service Status
```bash
# Using docker-compose
docker-compose ps

# Using docker
docker ps --filter "name=voiceai"
```

### Rebuild Services
```bash
# Rebuild all
docker-compose build

# Rebuild specific service
docker-compose build app

# Rebuild and restart
docker-compose up -d --build
```

### Restart Services
```bash
# Restart all
docker-compose restart

# Restart specific service
docker-compose restart app
```

### Execute Commands in Containers
```bash
# App container
docker-compose exec app bash

# Postgres container
docker-compose exec postgres bash

# Redis container
docker-compose exec redis sh
```

### Production Deployment
```bash
# Start with production overrides
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# View production config
docker-compose -f docker-compose.yml -f docker-compose.prod.yml config
```

## Database

### Connect to PostgreSQL
```bash
docker exec -it voiceai-postgres psql -U voiceai -d voiceai
```

### Run SQL Query
```bash
docker exec voiceai-postgres psql -U voiceai -d voiceai -c "SELECT * FROM contractors LIMIT 5;"
```

### Run Migration
```bash
docker exec voiceai-postgres psql -U voiceai -d voiceai -f /docker-entrypoint-initdb.d/001_schema.sql
```

## Redis

### Connect to Redis CLI
```bash
docker exec -it voiceai-redis redis-cli
```

### Check Redis Keys
```bash
docker exec voiceai-redis redis-cli KEYS "*"
```

## Application

### Run Application Locally
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Check Application Health (when running)
```bash
curl http://localhost:8000/health
```

### View API Documentation (when running)
Open browser: http://localhost:8000/docs

## Dependencies

### Install New Package
```bash
pip install <package-name>
pip freeze > requirements.txt
```

### Update All Packages
```bash
pip install --upgrade -r requirements.txt
```
