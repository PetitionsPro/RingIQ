"""FastAPI application entry point for Voice Booking MVP.

Main application setup with startup/shutdown lifecycle management.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import routes
from app.dependencies import get_db, get_redis
from app.config import settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# LangSmith tracing integration - MUST be initialized before creating agents
try:
    from openinference.instrumentation.agno import AgnoInstrumentor
    from opentelemetry import trace as trace_api
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    
    if settings.LANGSMITH_API_KEY:
        # Configure the tracer provider for LangSmith
        headers = {
            "x-api-key": settings.LANGSMITH_API_KEY,
            "Langsmith-Project": settings.LANGSMITH_PROJECT,
        }
        
        tracer_provider = TracerProvider()
        tracer_provider.add_span_processor(
            SimpleSpanProcessor(
                OTLPSpanExporter(
                    endpoint=settings.LANGSMITH_ENDPOINT,
                    headers=headers
                )
            )
        )
        trace_api.set_tracer_provider(tracer_provider=tracer_provider)
        
        # Start instrumenting Agno BEFORE any agents are created
        AgnoInstrumentor().instrument()
        
        logger.info(f"LangSmith tracing initialized (Project: {settings.LANGSMITH_PROJECT})")
    else:
        logger.info("LangSmith API key not configured. Skipping tracing.")
except ImportError:
    logger.info("LangSmith packages not installed.")
except Exception as e:
    logger.warning(f"LangSmith initialization failed: {e}")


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


# Register API routes
app.include_router(routes.router)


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


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=True
    )
