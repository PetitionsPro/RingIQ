# Deployment Guide

This guide covers deploying the Voice Booking MVP in various environments.

## Table of Contents

- [Docker Compose Deployment](#docker-compose-deployment)
- [Cloud Deployment](#cloud-deployment)
- [Kubernetes Deployment](#kubernetes-deployment)
- [Monitoring and Observability](#monitoring-and-observability)
- [Backup and Recovery](#backup-and-recovery)

## Docker Compose Deployment

### Development Environment

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

### Production Environment

1. **Prepare environment**
   ```bash
   # Create production env file
   cp .env.example .env.prod
   
   # Edit with production values
   nano .env.prod
   ```

2. **Deploy with production overrides**
   ```bash
   docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   ```

3. **Run migrations**
   ```bash
   docker-compose exec postgres psql -U voiceai -d voiceai -f /docker-entrypoint-initdb.d/001_schema.sql
   docker-compose exec postgres psql -U voiceai -d voiceai -f /docker-entrypoint-initdb.d/002_seed_data.sql
   ```

4. **Verify health**
   ```bash
   curl http://localhost:8000/health
   ```

### Scaling

Scale the application horizontally:

```bash
docker-compose up -d --scale app=3
```

Note: You'll need a load balancer (nginx, traefik) in front of multiple app instances.

## Cloud Deployment

### AWS ECS

1. **Build and push Docker image**
   ```bash
   aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <account-id>.dkr.ecr.us-east-1.amazonaws.com
   
   docker build -t voice-booking-app .
   docker tag voice-booking-app:latest <account-id>.dkr.ecr.us-east-1.amazonaws.com/voice-booking-app:latest
   docker push <account-id>.dkr.ecr.us-east-1.amazonaws.com/voice-booking-app:latest
   ```

2. **Create RDS PostgreSQL instance**
   - Engine: PostgreSQL 15
   - Instance class: db.t3.medium (or larger)
   - Storage: 20GB SSD
   - Enable automated backups

3. **Create ElastiCache Redis cluster**
   - Engine: Redis 7.x
   - Node type: cache.t3.micro (or larger)
   - Enable automatic failover

4. **Create ECS Task Definition**
   ```json
   {
     "family": "voice-booking-app",
     "containerDefinitions": [
       {
         "name": "app",
         "image": "<account-id>.dkr.ecr.us-east-1.amazonaws.com/voice-booking-app:latest",
         "memory": 512,
         "cpu": 256,
         "essential": true,
         "portMappings": [
           {
             "containerPort": 8000,
             "protocol": "tcp"
           }
         ],
         "environment": [
           {"name": "DB_URL", "value": "postgresql://..."},
           {"name": "REDIS_URL", "value": "redis://..."}
         ],
         "healthCheck": {
           "command": ["CMD-SHELL", "curl -f http://localhost:8000/health || exit 1"],
           "interval": 30,
           "timeout": 5,
           "retries": 3
         }
       }
     ]
   }
   ```

5. **Create ECS Service with ALB**

### Google Cloud Run

1. **Build and push to GCR**
   ```bash
   gcloud builds submit --tag gcr.io/<project-id>/voice-booking-app
   ```

2. **Deploy to Cloud Run**
   ```bash
   gcloud run deploy voice-booking-app \
     --image gcr.io/<project-id>/voice-booking-app \
     --platform managed \
     --region us-central1 \
     --set-env-vars DB_URL=postgresql://...,REDIS_URL=redis://... \
     --allow-unauthenticated
   ```

3. **Use Cloud SQL and Memorystore**
   - Create Cloud SQL PostgreSQL instance
   - Create Memorystore Redis instance
   - Configure VPC connector for Cloud Run

### Azure Container Instances

1. **Build and push to ACR**
   ```bash
   az acr build --registry <registry-name> --image voice-booking-app:latest .
   ```

2. **Deploy container**
   ```bash
   az container create \
     --resource-group <resource-group> \
     --name voice-booking-app \
     --image <registry-name>.azurecr.io/voice-booking-app:latest \
     --dns-name-label voice-booking \
     --ports 8000 \
     --environment-variables \
       DB_URL=postgresql://... \
       REDIS_URL=redis://...
   ```

## Kubernetes Deployment

### Prerequisites

- Kubernetes cluster (EKS, GKE, AKS, or local minikube)
- kubectl configured
- Helm (optional)

### Basic Deployment

1. **Create namespace**
   ```bash
   kubectl create namespace voice-booking
   ```

2. **Create secrets**
   ```bash
   kubectl create secret generic voice-booking-secrets \
     --from-literal=db-url=postgresql://... \
     --from-literal=redis-url=redis://... \
     --from-literal=agno-config=... \
     -n voice-booking
   ```

3. **Deploy PostgreSQL (using Helm)**
   ```bash
   helm install postgres bitnami/postgresql \
     --set auth.username=voiceai \
     --set auth.password=<password> \
     --set auth.database=voiceai \
     -n voice-booking
   ```

4. **Deploy Redis (using Helm)**
   ```bash
   helm install redis bitnami/redis \
     --set auth.password=<password> \
     -n voice-booking
   ```

5. **Deploy application**
   ```yaml
   # deployment.yaml
   apiVersion: apps/v1
   kind: Deployment
   metadata:
     name: voice-booking-app
     namespace: voice-booking
   spec:
     replicas: 3
     selector:
       matchLabels:
         app: voice-booking-app
     template:
       metadata:
         labels:
           app: voice-booking-app
       spec:
         containers:
         - name: app
           image: <your-registry>/voice-booking-app:latest
           ports:
           - containerPort: 8000
           env:
           - name: DB_URL
             valueFrom:
               secretKeyRef:
                 name: voice-booking-secrets
                 key: db-url
           - name: REDIS_URL
             valueFrom:
               secretKeyRef:
                 name: voice-booking-secrets
                 key: redis-url
           livenessProbe:
             httpGet:
               path: /health
               port: 8000
             initialDelaySeconds: 30
             periodSeconds: 10
           readinessProbe:
             httpGet:
               path: /health
               port: 8000
             initialDelaySeconds: 10
             periodSeconds: 5
           resources:
             requests:
               memory: "256Mi"
               cpu: "250m"
             limits:
               memory: "512Mi"
               cpu: "500m"
   ---
   apiVersion: v1
   kind: Service
   metadata:
     name: voice-booking-app
     namespace: voice-booking
   spec:
     selector:
       app: voice-booking-app
     ports:
     - protocol: TCP
       port: 80
       targetPort: 8000
     type: LoadBalancer
   ```

   ```bash
   kubectl apply -f deployment.yaml
   ```

## Monitoring and Observability

### Health Checks

The application exposes a `/health` endpoint that checks:
- PostgreSQL connectivity
- Redis connectivity

### Logging

Application logs are written to stdout/stderr in JSON format with:
- `trace_id`: Request tracking
- `session_id`: Session tracking
- `event_type`: Event classification
- `timestamp`: ISO 8601 timestamp

### Metrics (Future Enhancement)

Consider adding Prometheus metrics:
- Request count and latency
- Database query performance
- Redis operation latency
- Agent tool execution time
- Session lock wait time

### Distributed Tracing

All operations include `trace_id` for end-to-end tracing. Consider integrating:
- Jaeger
- Zipkin
- AWS X-Ray
- Google Cloud Trace

## Backup and Recovery

### PostgreSQL Backups

**Automated backups with pg_dump:**

```bash
# Backup
docker-compose exec postgres pg_dump -U voiceai voiceai > backup_$(date +%Y%m%d_%H%M%S).sql

# Restore
docker-compose exec -T postgres psql -U voiceai voiceai < backup_20231115_120000.sql
```

**Continuous archiving (WAL):**

Configure in PostgreSQL:
```
wal_level = replica
archive_mode = on
archive_command = 'cp %p /path/to/archive/%f'
```

### Redis Backups

Redis persistence is configured with AOF (Append-Only File):

```bash
# Manual backup
docker-compose exec redis redis-cli BGSAVE

# Copy RDB file
docker cp voiceai-redis:/data/dump.rdb ./redis-backup.rdb
```

### Disaster Recovery

1. **Database restoration**
   ```bash
   # Stop application
   docker-compose stop app
   
   # Restore database
   docker-compose exec -T postgres psql -U voiceai voiceai < backup.sql
   
   # Restart application
   docker-compose start app
   ```

2. **Redis restoration**
   ```bash
   # Stop Redis
   docker-compose stop redis
   
   # Copy backup
   docker cp redis-backup.rdb voiceai-redis:/data/dump.rdb
   
   # Start Redis
   docker-compose start redis
   ```

## Security Considerations

1. **Use strong passwords** for PostgreSQL and Redis
2. **Enable SSL/TLS** for all connections
3. **Use secrets management** (AWS Secrets Manager, HashiCorp Vault)
4. **Implement rate limiting** at the API gateway level
5. **Enable audit logging** for compliance
6. **Regular security updates** for base images
7. **Network isolation** using VPCs and security groups
8. **API authentication** (JWT, OAuth2)

## Performance Tuning

### PostgreSQL

```sql
-- Increase connection pool
max_connections = 100

-- Tune memory
shared_buffers = 256MB
effective_cache_size = 1GB
work_mem = 16MB
```

### Redis

```
maxmemory 512mb
maxmemory-policy allkeys-lru
```

### Application

- Adjust `LOCK_TTL_MS` based on average request duration
- Adjust `HOLD_TTL_SECS` based on user behavior
- Use connection pooling (already configured in `app/db.py`)
- Scale horizontally with multiple app instances

## Troubleshooting

See [README.md](README.md#troubleshooting) for common issues and solutions.
