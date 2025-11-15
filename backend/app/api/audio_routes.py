"""Audio API routes for voice booking system.

Provides HTTP endpoints for audio chat with ASR and streaming TTS.
"""

import logging
import time
from uuid import uuid4
from typing import Optional
import unicodedata

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from app.services.booking_service import BookingService, SessionLockedException
from app.services.deepgram_service import DeepgramService, DeepgramError
from app.repositories.audit_repository import AuditRepository
from app.dependencies import get_booking_service, get_deepgram_service, get_audit_repo
from app.tracing import trace_operation, add_span_attributes


# Configure structured logging
logger = logging.getLogger(__name__)


# Create router
router = APIRouter()


def sanitize_header_value(value: str) -> str:
    """Sanitize string for use in HTTP headers.
    
    HTTP headers must be ASCII/latin-1 compatible. This function:
    - Replaces Unicode characters with ASCII equivalents
    - Removes characters that can't be encoded
    
    Args:
        value: String to sanitize
        
    Returns:
        ASCII-safe string suitable for HTTP headers
    """
    if not value:
        return ""
    
    # Normalize Unicode characters to closest ASCII equivalent
    # NFD = decompose, then filter out combining marks
    normalized = unicodedata.normalize('NFKD', value)
    
    # Encode to ASCII, replacing unencodable characters
    ascii_bytes = normalized.encode('ascii', errors='replace')
    
    # Decode back to string, replacing ? with -
    result = ascii_bytes.decode('ascii').replace('?', '-')
    
    return result


@router.post("/chat/audio")
async def chat_audio(
    audio: UploadFile = File(...),
    session_id: str = Form(...),
    user_id: Optional[str] = Form(None),
    booking_service: BookingService = Depends(get_booking_service),
    deepgram_service: DeepgramService = Depends(get_deepgram_service),
    audit_repo: AuditRepository = Depends(get_audit_repo),
) -> StreamingResponse:
    """Handle audio chat request with streaming audio response.
    
    Request:
        - multipart/form-data
        - audio: audio file (WAV, MP3, WebM, Opus)
        - session_id: session identifier
        - user_id: optional user identifier
        
    Response:
        - Streaming audio/wav with chunked transfer encoding
        - Headers include X-Trace-Id, X-Transcript, X-Reply-Text, X-Deepgram-Request-Id
        
    Status Codes:
        - 200: Success with streaming audio
        - 400: Invalid audio format or missing parameters
        - 409: Session locked
        - 500: Internal error (ASR, TTS, or booking service failure)
        
    Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3, 2.4, 2.5
    """
    # Generate unique trace ID for this request
    trace_id = str(uuid4())
    
    # Log incoming request
    logger.info(
        "audio_request_received",
        extra={
            "trace_id": trace_id,
            "session_id": session_id,
            "user_id": user_id,
            "audio_filename": audio.filename,
            "audio_content_type": audio.content_type,
        }
    )
    
    try:
        # Validate session_id
        if not session_id or not session_id.strip():
            logger.warning(
                "missing_session_id",
                extra={
                    "trace_id": trace_id,
                }
            )
            return JSONResponse(
                status_code=400,
                content={
                    "trace_id": trace_id,
                    "error": "session_id is required"
                }
            )
        
        # Validate audio file is provided
        if not audio or not audio.filename:
            logger.warning(
                "missing_audio_file",
                extra={
                    "trace_id": trace_id,
                    "session_id": session_id,
                }
            )
            return JSONResponse(
                status_code=400,
                content={
                    "trace_id": trace_id,
                    "error": "Audio file is required"
                }
            )
        
        # Validate audio content type
        valid_audio_types = [
            "audio/wav",
            "audio/wave",
            "audio/x-wav",
            "audio/mpeg",
            "audio/mp3",
            "audio/webm",
            "audio/ogg",
            "audio/opus",
            "audio/flac",
            "audio/x-m4a",
            "audio/mp4",
        ]
        
        if audio.content_type and audio.content_type not in valid_audio_types:
            logger.warning(
                "invalid_audio_format",
                extra={
                    "trace_id": trace_id,
                    "session_id": session_id,
                    "content_type": audio.content_type,
                }
            )
            return JSONResponse(
                status_code=400,
                content={
                    "trace_id": trace_id,
                    "error": f"Unsupported audio format: {audio.content_type}. Supported formats: WAV, MP3, WebM, Opus, FLAC, M4A"
                }
            )
        
        # Read audio file
        audio_data = await audio.read()
        
        # Validate audio data is not empty
        if not audio_data:
            logger.warning(
                "empty_audio_file",
                extra={
                    "trace_id": trace_id,
                    "session_id": session_id,
                }
            )
            return JSONResponse(
                status_code=400,
                content={
                    "trace_id": trace_id,
                    "error": "Audio file is empty"
                }
            )
        
        # Validate audio file size (max 10MB)
        max_size_bytes = 10 * 1024 * 1024  # 10MB
        if len(audio_data) > max_size_bytes:
            logger.warning(
                "audio_file_too_large",
                extra={
                    "trace_id": trace_id,
                    "session_id": session_id,
                    "size_bytes": len(audio_data),
                    "max_size_bytes": max_size_bytes,
                }
            )
            return JSONResponse(
                status_code=400,
                content={
                    "trace_id": trace_id,
                    "error": f"Audio file too large. Maximum size: {max_size_bytes // (1024 * 1024)}MB"
                }
            )
        
        # Add trace attributes for the request
        add_span_attributes(
            session_id=session_id,
            user_id=user_id or "anonymous",
            audio_size_bytes=len(audio_data),
            audio_format=audio.content_type or "unknown"
        )
        
        # Transcribe audio using Deepgram
        logger.info(
            "audio_transcribe_start",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "audio_size_bytes": len(audio_data),
                "audio_format": audio.content_type,
            }
        )
        
        # Log audio_transcribe_start event to audit table
        await audit_repo.create_audit_log(
            trace_id=trace_id,
            session_id=session_id,
            event_type="audio_transcribe_start",
            payload={
                "audio_size_bytes": len(audio_data),
                "audio_format": audio.content_type or "unknown",
            }
        )
        
        transcribe_start_time = time.time()
        with trace_operation("deepgram.transcribe", {
            "audio_size_bytes": len(audio_data),
            "audio_format": audio.content_type or "unknown"
        }):
            transcript, asr_request_id = await deepgram_service.transcribe(audio_data)
        transcribe_duration_ms = int((time.time() - transcribe_start_time) * 1000)
        
        logger.info(
            "audio_transcribe_complete",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "transcript": transcript,
                "deepgram_request_id": asr_request_id,
            }
        )
        
        # Log audio_transcribe_complete event to audit table
        await audit_repo.create_audit_log(
            trace_id=trace_id,
            session_id=session_id,
            event_type="audio_transcribe_complete",
            payload={
                "transcript": transcript,
                "duration_ms": transcribe_duration_ms,
                "deepgram_request_id": asr_request_id,
            }
        )
        
        # Process transcript through booking service (orchestrator)
        logger.info(
            "orchestrator_start",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "transcript": transcript,
            }
        )
        
        orchestrator_start_time = time.time()
        with trace_operation("orchestrator.handle_message", {
            "transcript": transcript,
            "transcript_length": len(transcript)
        }):
            result = await booking_service.handle_chat_message(
                session_id=session_id,
                transcript=transcript,
                user_id=user_id,
                trace_id=trace_id,
            )
        orchestrator_duration_ms = int((time.time() - orchestrator_start_time) * 1000)
        
        reply_text = result["reply_text"]
        
        logger.info(
            "orchestrator_complete",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "duration_ms": orchestrator_duration_ms,
                "reply_text": reply_text,
            }
        )
        
        # Log orchestrator_complete event to audit table
        await audit_repo.create_audit_log(
            trace_id=trace_id,
            session_id=session_id,
            event_type="orchestrator_complete",
            payload={
                "duration_ms": orchestrator_duration_ms,
                "reply_text": reply_text,
            }
        )
        
        # Synthesize audio response using Deepgram TTS
        logger.info(
            "audio_synthesize_start",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "text_length": len(reply_text),
            }
        )
        
        # Log audio_synthesize_start event to audit table
        await audit_repo.create_audit_log(
            trace_id=trace_id,
            session_id=session_id,
            event_type="audio_synthesize_start",
            payload={
                "text_length": len(reply_text),
            }
        )
        
        synthesize_start_time = time.time()
        with trace_operation("deepgram.synthesize", {
            "text_length": len(reply_text)
        }):
            audio_generator, tts_request_id = deepgram_service.synthesize_stream(reply_text)
        
        # Create streaming response with audio chunks
        async def stream_audio():
            """Stream audio chunks and log completion."""
            chunks_sent = 0
            try:
                async for chunk in audio_generator:
                    chunks_sent += 1
                    yield chunk
                
                synthesize_duration_ms = int((time.time() - synthesize_start_time) * 1000)
                
                logger.info(
                    "audio_synthesize_complete",
                    extra={
                        "trace_id": trace_id,
                        "session_id": session_id,
                        "chunks_sent": chunks_sent,
                        "deepgram_request_id": tts_request_id,
                    }
                )
                
                # Log audio_synthesize_complete event to audit table
                await audit_repo.create_audit_log(
                    trace_id=trace_id,
                    session_id=session_id,
                    event_type="audio_synthesize_complete",
                    payload={
                        "chunks_sent": chunks_sent,
                        "duration_ms": synthesize_duration_ms,
                        "deepgram_request_id": tts_request_id,
                    }
                )
            except Exception as e:
                logger.error(
                    "audio_streaming_error",
                    extra={
                        "trace_id": trace_id,
                        "session_id": session_id,
                        "error_type": type(e).__name__,
                        "error": str(e),
                        "chunks_sent": chunks_sent,
                    },
                    exc_info=True
                )
                raise
        
        return StreamingResponse(
            stream_audio(),
            media_type="audio/wav",
            headers={
                "X-Trace-Id": trace_id,
                "X-Transcript": sanitize_header_value(transcript),
                "X-Reply-Text": sanitize_header_value(reply_text),
                "X-Deepgram-Request-Id": f"asr:{asr_request_id},tts:{tts_request_id}",
                "X-Timing-STT-Ms": str(transcribe_duration_ms),
                "X-Timing-Orchestrator-Ms": str(orchestrator_duration_ms),
                "X-Timing-TTS-Ms": str(int((time.time() - synthesize_start_time) * 1000)),
                "Content-Disposition": f"inline; filename=response_{trace_id}.wav",
            }
        )
    
    except SessionLockedException as e:
        # Session is busy - return 409 Conflict
        # Note: Session lock is automatically released by BookingService in its finally block
        logger.warning(
            "session_locked",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "error": str(e)
            }
        )
        
        return JSONResponse(
            status_code=409,
            content={
                "trace_id": trace_id,
                "error": "Session is busy, please try again",
                "error_type": "SessionLockedException"
            }
        )
    
    except DeepgramError as e:
        # Deepgram API error (ASR or TTS failure)
        # Note: If error occurs after lock acquisition, BookingService releases lock in finally block
        logger.error(
            "audio_error",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "error_type": "DeepgramError",
                "error": str(e),
                "operation": "audio_processing"
            },
            exc_info=True
        )
        
        # Log audio_error event to audit table
        error_payload = {
            "error_type": "DeepgramError",
            "message": str(e),
            "operation": "audio_processing",
        }
        
        # Include Deepgram request_id if available
        if hasattr(e, 'request_id') and e.request_id:
            error_payload["deepgram_request_id"] = e.request_id
        
        await audit_repo.create_audit_log(
            trace_id=trace_id,
            session_id=session_id,
            event_type="audio_error",
            payload=error_payload
        )
        
        return JSONResponse(
            status_code=500,
            content={
                "trace_id": trace_id,
                "error": f"Audio processing failed: {str(e)}",
                "error_type": "DeepgramError"
            }
        )
    
    except ValueError as e:
        # Validation errors from services
        logger.warning(
            "audio_validation_error",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "error": str(e),
            }
        )
        
        return JSONResponse(
            status_code=400,
            content={
                "trace_id": trace_id,
                "error": str(e),
                "error_type": "ValueError"
            }
        )
    
    except Exception as e:
        # Internal server error
        # Note: If error occurs after lock acquisition, BookingService releases lock in finally block
        logger.error(
            "audio_error",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "error_type": type(e).__name__,
                "error": str(e),
                "operation": "audio_processing"
            },
            exc_info=True
        )
        
        # Log audio_error event to audit table
        await audit_repo.create_audit_log(
            trace_id=trace_id,
            session_id=session_id,
            event_type="audio_error",
            payload={
                "error_type": type(e).__name__,
                "message": str(e),
                "operation": "audio_processing",
            }
        )
        
        return JSONResponse(
            status_code=500,
            content={
                "trace_id": trace_id,
                "error": "Internal server error",
                "error_type": type(e).__name__
            }
        )
