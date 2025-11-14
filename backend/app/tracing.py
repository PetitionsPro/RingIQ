"""OpenTelemetry tracing configuration for Voice Booking MVP.

Provides distributed tracing with automatic instrumentation for FastAPI,
database, and Redis operations. Exports traces to OTLP endpoint (LangSmith).
"""

import logging
from contextlib import contextmanager
from typing import Any, Dict

from app.config import settings

logger = logging.getLogger(__name__)

# Try to import OpenTelemetry - gracefully handle if not installed
try:
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.asyncpg import AsyncPGInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    
    TRACING_AVAILABLE = True
except ImportError as e:
    logger.warning(f"OpenTelemetry instrumentation not available: {e}")
    TRACING_AVAILABLE = False
    trace = None
    TracerProvider = None
    BatchSpanProcessor = None
    OTLPSpanExporter = None
    Resource = None
    FastAPIInstrumentor = None
    AsyncPGInstrumentor = None
    RedisInstrumentor = None


def setup_tracing() -> None:
    """Initialize OpenTelemetry tracing with automatic instrumentation.
    
    Sets up:
    - OTLP exporter to Jaeger (local dev) or other OTLP endpoint
    - FastAPI automatic instrumentation
    - AsyncPG database instrumentation
    - Redis instrumentation
    
    Controlled by ENABLE_TRACING environment variable.
    """
    if not TRACING_AVAILABLE:
        logger.info("Tracing disabled: OpenTelemetry packages not installed")
        return
    
    # Skip if tracing is disabled
    if not settings.ENABLE_TRACING:
        logger.info("Tracing disabled: ENABLE_TRACING=False")
        return
    
    try:
        # Create resource with service information
        resource = Resource.create({
            "service.name": "voice-booking-api",
            "service.version": "1.0.0",
            "deployment.environment": "development",
        })
        
        # Create tracer provider
        provider = TracerProvider(resource=resource)
        
        # Configure OTLP exporter (Jaeger or other OTLP-compatible backend)
        otlp_exporter = OTLPSpanExporter(
            endpoint=f"{settings.OTEL_EXPORTER_OTLP_ENDPOINT}/v1/traces",
            timeout=5,
        )
        
        # Add batch span processor
        provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
        
        # Set as global tracer provider
        trace.set_tracer_provider(provider)
        
        # Auto-instrument libraries
        AsyncPGInstrumentor().instrument()
        RedisInstrumentor().instrument()
        
        logger.info(
            "OpenTelemetry tracing initialized",
            extra={
                "endpoint": settings.OTEL_EXPORTER_OTLP_ENDPOINT,
            }
        )
    except Exception as e:
        logger.warning(f"Failed to initialize tracing: {e}. Application will continue without tracing.")


def instrument_fastapi(app) -> None:
    """Instrument FastAPI application with OpenTelemetry.
    
    Args:
        app: FastAPI application instance
    """
    if not TRACING_AVAILABLE or not settings.ENABLE_TRACING:
        return
    
    FastAPIInstrumentor.instrument_app(app)
    logger.info("FastAPI instrumented with OpenTelemetry")


def get_tracer(name: str = __name__):
    """Get a tracer instance for manual instrumentation.
    
    Args:
        name: Tracer name (typically module name)
        
    Returns:
        Tracer instance or None if tracing not available
    """
    if not TRACING_AVAILABLE:
        return None
    return trace.get_tracer(name)


@contextmanager
def trace_operation(operation_name: str, attributes: Dict[str, Any] | None = None):
    """Context manager for tracing custom operations.
    
    Usage:
        with trace_operation("deepgram_transcribe", {"audio_size": 1024}):
            result = await deepgram.transcribe(audio)
    
    Args:
        operation_name: Name of the operation being traced
        attributes: Optional attributes to add to the span
    """
    if not TRACING_AVAILABLE:
        # No-op context manager when tracing not available
        yield None
        return
    
    tracer = get_tracer()
    with tracer.start_as_current_span(operation_name) as span:
        if attributes:
            for key, value in attributes.items():
                span.set_attribute(key, value)
        try:
            yield span
        except Exception as e:
            span.set_attribute("error", True)
            span.set_attribute("error.type", type(e).__name__)
            span.set_attribute("error.message", str(e))
            raise


def add_span_attributes(**attributes: Any) -> None:
    """Add attributes to the current span.
    
    Usage:
        add_span_attributes(user_id="123", session_id="abc")
    
    Args:
        **attributes: Key-value pairs to add as span attributes
    """
    if not TRACING_AVAILABLE:
        return
    
    span = trace.get_current_span()
    if span.is_recording():
        for key, value in attributes.items():
            span.set_attribute(key, value)
