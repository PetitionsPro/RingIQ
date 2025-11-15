"""FastAPI application entry point for Voice Booking MVP.

Main application setup with startup/shutdown lifecycle management.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import routes, audio_routes
from app.dependencies import get_db, get_redis
from app.config import settings
from app.tracing import setup_tracing, instrument_fastapi

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize OpenTelemetry tracing - MUST be done before creating agents
setup_tracing()

# LangSmith Agno instrumentation - MUST be initialized before creating agents
try:
    from openinference.instrumentation.agno import AgnoInstrumentor
    
    if settings.LANGSMITH_API_KEY:
        # Start instrumenting Agno BEFORE any agents are created
        AgnoInstrumentor().instrument()
        logger.info(f"Agno instrumentation initialized (Project: {settings.LANGSMITH_PROJECT})")
except ImportError:
    logger.info("Agno instrumentation packages not installed.")
except Exception as e:
    logger.warning(f"Agno instrumentation failed: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle (startup and shutdown).
    
    Args:
        app: FastAPI application instance
        
    Yields:
        Control to the application
    """
    # Startup
    logger.info("Starting Voice Booking API...")
    
    # Initialize database connection pool
    db = get_db()
    await db.init()
    logger.info("Database connection pool initialized")
    
    # Test Redis connection
    redis = get_redis()
    await redis.ping()
    logger.info("Redis connection verified")
    
    logger.info("Application startup complete")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Voice Booking API...")
    
    # Close database connection pool
    await db.close()
    logger.info("Database connection pool closed")
    
    # Close Redis connection
    await redis.close()
    logger.info("Redis connection closed")
    
    logger.info("Application shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="Voice Booking API",
    description="Voice-driven booking system for home-services contractors",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],  # Frontend URLs
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Trace-Id", "X-Transcript", "X-Reply-Text", "X-Deepgram-Request-Id", 
                    "X-Timing-STT-Ms", "X-Timing-Orchestrator-Ms", "X-Timing-TTS-Ms"]
)

# Instrument FastAPI with OpenTelemetry
instrument_fastapi(app)

# Register API routes
app.include_router(routes.router)
app.include_router(audio_routes.router)


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with API information.
    
    Returns:
        Dictionary with API name and version
    """
    return {
        "name": "Voice Booking API",
        "version": "1.0.0",
        "status": "running"
    }


# Health check endpoint
@app.get("/health")
async def health():
    """Health check endpoint for monitoring.
    
    Returns:
        Dictionary with health status
    """
    return {
        "status": "healthy",
        "service": "voice-booking-api"
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=True
    )
