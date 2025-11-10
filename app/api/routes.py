"""API routes for voice booking system.

Provides HTTP endpoints for chat message handling.
"""

import logging
from uuid import uuid4
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.services.booking_service import BookingService, SessionLockedException
from app.dependencies import get_booking_service, get_agent_service
from app.services.agent_service import AgentService


# Configure structured logging
logger = logging.getLogger(__name__)


# Request/Response models
class ChatRequest(BaseModel):
    """Request model for chat message endpoint.
    
    Attributes:
        session_id: Unique session identifier
        transcript: User's voice transcript text
        user_id: Optional user UUID
    """
    session_id: str
    transcript: str
    user_id: str | None = None


class ChatResponse(BaseModel):
    """Response model for chat message endpoint.
    
    Attributes:
        trace_id: Unique trace identifier for this request
        reply_text: Agent's response text (TTS-optimized)
    """
    trace_id: str
    reply_text: str


# Create router
router = APIRouter()


@router.post("/chat/message", response_model=ChatResponse)
async def chat_message(
    req: ChatRequest,
    booking_service: BookingService = Depends(get_booking_service),
    agent_service: AgentService = Depends(get_agent_service)
) -> ChatResponse:
    """Handle chat message from voice interface.
    
    Delegates to BookingService for orchestration including:
    - Session locking
    - Intent detection
    - Agent execution
    - State management
    - Audit logging
    
    Args:
        req: Chat request with session_id, transcript, and optional user_id
        booking_service: Injected booking service
        agent: Injected Agno BookingAgent
        
    Returns:
        ChatResponse with trace_id and reply_text
        
    Raises:
        HTTPException: 409 if session is locked, 500 for server errors
        
    Requirements: 14.1, 14.2, 14.3, 14.4, 14.5
    """
    # Generate unique trace ID for this request
    trace_id = str(uuid4())
    
    # Log incoming request
    logger.info(
        "chat_message_received",
        extra={
            "trace_id": trace_id,
            "session_id": req.session_id,
            "user_id": req.user_id,
            "transcript_length": len(req.transcript)
        }
    )
    
    try:
        # Delegate to booking service
        result = await booking_service.handle_chat_message(
            session_id=req.session_id,
            transcript=req.transcript,
            user_id=req.user_id,
            trace_id=trace_id,
            agent_service=agent_service
        )
        
        # Log successful response
        logger.info(
            "chat_message_success",
            extra={
                "trace_id": trace_id,
                "session_id": req.session_id,
                "reply_length": len(result["reply_text"])
            }
        )
        
        return ChatResponse(
            trace_id=trace_id,
            reply_text=result["reply_text"]
        )
    
    except SessionLockedException as e:
        # Session is busy - return 409 Conflict
        logger.warning(
            "session_locked",
            extra={
                "trace_id": trace_id,
                "session_id": req.session_id,
                "error": str(e)
            }
        )
        
        return JSONResponse(
            status_code=409,
            content={
                "trace_id": trace_id,
                "error": "Session is busy, please try again"
            }
        )
    
    except Exception as e:
        # Internal server error
        logger.error(
            "chat_message_error",
            extra={
                "trace_id": trace_id,
                "session_id": req.session_id,
                "error_type": type(e).__name__,
                "error": str(e)
            },
            exc_info=True
        )
        
        return JSONResponse(
            status_code=500,
            content={
                "trace_id": trace_id,
                "error": "Internal server error"
            }
        )
