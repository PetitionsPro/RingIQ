"""Integration tests for audio API routes.

Tests the /chat/audio endpoint with various scenarios including success cases,
validation errors, session locking, and Deepgram API errors.
"""

import io
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.booking_service import SessionLockedException
from app.services.deepgram_service import DeepgramError
from app.dependencies import get_audit_repo, get_deepgram_service, get_booking_service


# Create mock audit repository
def get_mock_audit_repo():
    """Create a mock audit repository for testing."""
    mock_repo = MagicMock()
    mock_repo.create_audit_log = AsyncMock()
    return mock_repo


# Override the audit repo dependency globally
app.dependency_overrides[get_audit_repo] = get_mock_audit_repo


# Create test client
client = TestClient(app, raise_server_exceptions=False)


def create_mock_audio_file(content: bytes = b"fake audio data") -> io.BytesIO:
    """Create a mock audio file for testing."""
    return io.BytesIO(content)


@pytest.mark.asyncio
async def test_audio_endpoint_success():
    """Test successful audio request flow with mock audio file.
    
    Requirements: 2.1, 2.2, 2.3, 2.4
    """
    # Mock Deepgram transcribe response
    mock_transcribe = AsyncMock(return_value=("I need a plumber in Brooklyn", "asr-request-123"))
    
    # Mock Deepgram synthesize_stream response
    async def mock_audio_generator():
        yield b"audio_chunk_1"
        yield b"audio_chunk_2"
        yield b"audio_chunk_3"
    
    mock_synthesize = AsyncMock(return_value=(mock_audio_generator(), "tts-request-456"))
    
    # Mock BookingService.handle_chat_message response
    mock_booking_response = {
        "trace_id": "test-trace-123",
        "reply_text": "I can help you find a plumber in Brooklyn. What type of plumbing work do you need?",
        "session_state": {}
    }
    
    # Setup mocks
    mock_deepgram_service = MagicMock()
    mock_deepgram_service.transcribe = mock_transcribe
    mock_deepgram_service.synthesize_stream = mock_synthesize
    
    mock_booking_service = MagicMock()
    mock_booking_service.handle_chat_message = AsyncMock(return_value=mock_booking_response)
    
    # Override dependencies
    app.dependency_overrides[get_deepgram_service] = lambda: mock_deepgram_service
    app.dependency_overrides[get_booking_service] = lambda: mock_booking_service
    
    try:
        # Create test audio file
        audio_file = create_mock_audio_file()
        
        # Make request
        response = client.post(
            "/chat/audio",
            files={"audio": ("test.wav", audio_file, "audio/wav")},
            data={
                "session_id": "test-session-123",
                "user_id": "test-user-456"
            }
        )
        
        # Verify response
        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert "X-Trace-Id" in response.headers
        assert response.headers["X-Transcript"] == "I need a plumber in Brooklyn"
        assert "plumber" in response.headers["X-Reply-Text"].lower()
        assert response.headers["X-Deepgram-Request-Id"] == "asr:asr-request-123,tts:tts-request-456"
        
        # Verify audio content
        audio_content = response.content
        assert b"audio_chunk_1" in audio_content
        assert b"audio_chunk_2" in audio_content
        assert b"audio_chunk_3" in audio_content
        
        # Verify service calls
        mock_transcribe.assert_called_once()
        mock_booking_service.handle_chat_message.assert_called_once()
        mock_synthesize.assert_called_once()
    finally:
        # Clean up overrides
        app.dependency_overrides.pop(get_deepgram_service, None)
        app.dependency_overrides.pop(get_booking_service, None)


@pytest.mark.asyncio
async def test_audio_endpoint_missing_session_id():
    """Test missing session_id returns 400.
    
    Requirements: 2.2, 2.5
    """
    # Create test audio file
    audio_file = create_mock_audio_file()
    
    # Make request without session_id
    response = client.post(
        "/chat/audio",
        files={"audio": ("test.wav", audio_file, "audio/wav")},
        data={}  # No session_id
    )
    
    # Verify response - FastAPI returns 422 for missing required form fields
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_audio_endpoint_empty_session_id():
    """Test empty session_id returns 400.
    
    Requirements: 2.2, 2.5
    """
    # Create test audio file
    audio_file = create_mock_audio_file()
    
    # Make request with empty session_id
    response = client.post(
        "/chat/audio",
        files={"audio": ("test.wav", audio_file, "audio/wav")},
        data={"session_id": "   "}  # Empty/whitespace session_id
    )
    
    # Verify response
    assert response.status_code == 400
    data = response.json()
    assert "session_id is required" in data["error"]


@pytest.mark.asyncio
async def test_audio_endpoint_missing_audio_file():
    """Test missing audio file returns 400.
    
    Requirements: 2.2, 2.5
    """
    # Make request without audio file
    response = client.post(
        "/chat/audio",
        data={"session_id": "test-session-123"}
    )
    
    # Verify response
    assert response.status_code == 422  # FastAPI validation error for missing file


@pytest.mark.asyncio
async def test_audio_endpoint_invalid_audio_format():
    """Test invalid audio format returns 400.
    
    Requirements: 2.5
    """
    # Create test file with invalid content type
    audio_file = create_mock_audio_file()
    
    # Make request with invalid content type
    response = client.post(
        "/chat/audio",
        files={"audio": ("test.txt", audio_file, "text/plain")},
        data={"session_id": "test-session-123"}
    )
    
    # Verify response
    assert response.status_code == 400
    data = response.json()
    assert "Unsupported audio format" in data["error"]


@pytest.mark.asyncio
async def test_audio_endpoint_empty_audio_file():
    """Test empty audio file returns 400.
    
    Requirements: 2.5
    """
    # Create empty audio file
    audio_file = create_mock_audio_file(content=b"")
    
    # Make request
    response = client.post(
        "/chat/audio",
        files={"audio": ("test.wav", audio_file, "audio/wav")},
        data={"session_id": "test-session-123"}
    )
    
    # Verify response
    assert response.status_code == 400
    data = response.json()
    assert "Audio file is empty" in data["error"]


@pytest.mark.asyncio
async def test_audio_endpoint_audio_file_too_large():
    """Test audio file exceeding size limit returns 400.
    
    Requirements: 2.5
    """
    # Create large audio file (> 10MB)
    large_content = b"x" * (11 * 1024 * 1024)  # 11MB
    audio_file = create_mock_audio_file(content=large_content)
    
    # Make request
    response = client.post(
        "/chat/audio",
        files={"audio": ("test.wav", audio_file, "audio/wav")},
        data={"session_id": "test-session-123"}
    )
    
    # Verify response
    assert response.status_code == 400
    data = response.json()
    assert "Audio file too large" in data["error"]


@pytest.mark.asyncio
async def test_audio_endpoint_session_locked():
    """Test session locked returns 409.
    
    Requirements: 2.5
    """
    # Mock Deepgram transcribe response
    mock_transcribe = AsyncMock(return_value=("Test transcript", "asr-request-123"))
    
    # Mock BookingService to raise SessionLockedException
    mock_handle_chat = AsyncMock(side_effect=SessionLockedException("Session is locked"))
    
    with patch("app.api.audio_routes.get_deepgram_service") as mock_get_deepgram, \
         patch("app.api.audio_routes.get_booking_service") as mock_get_booking:
        
        # Setup mocks
        mock_deepgram_service = MagicMock()
        mock_deepgram_service.transcribe = mock_transcribe
        mock_get_deepgram.return_value = mock_deepgram_service
        
        mock_booking_service = MagicMock()
        mock_booking_service.handle_chat_message = mock_handle_chat
        mock_get_booking.return_value = mock_booking_service
        
        # Create test audio file
        audio_file = create_mock_audio_file()
        
        # Make request
        response = client.post(
            "/chat/audio",
            files={"audio": ("test.wav", audio_file, "audio/wav")},
            data={"session_id": "test-session-123"}
        )
        
        # Verify response
        assert response.status_code == 409
        data = response.json()
        assert "trace_id" in data
        assert "Session is busy" in data["error"]
        assert data["error_type"] == "SessionLockedException"


@pytest.mark.asyncio
async def test_audio_endpoint_transcribe_error():
    """Test Deepgram transcribe error returns 500.
    
    Requirements: 2.5
    """
    # Mock Deepgram transcribe to raise DeepgramError
    mock_transcribe = AsyncMock(side_effect=DeepgramError("ASR API failed"))
    
    with patch("app.api.audio_routes.get_deepgram_service") as mock_get_deepgram:
        
        # Setup mock
        mock_deepgram_service = MagicMock()
        mock_deepgram_service.transcribe = mock_transcribe
        mock_get_deepgram.return_value = mock_deepgram_service
        
        # Create test audio file
        audio_file = create_mock_audio_file()
        
        # Make request
        response = client.post(
            "/chat/audio",
            files={"audio": ("test.wav", audio_file, "audio/wav")},
            data={"session_id": "test-session-123"}
        )
        
        # Verify response
        assert response.status_code == 500
        data = response.json()
        assert "trace_id" in data
        assert "Audio processing failed" in data["error"]
        assert "ASR API failed" in data["error"]
        assert data["error_type"] == "DeepgramError"


@pytest.mark.asyncio
async def test_audio_endpoint_synthesize_error():
    """Test Deepgram synthesize error returns 500.
    
    Requirements: 2.5
    """
    # Mock Deepgram transcribe response
    mock_transcribe = AsyncMock(return_value=("Test transcript", "asr-request-123"))
    
    # Mock Deepgram synthesize_stream to raise DeepgramError
    mock_synthesize = AsyncMock(side_effect=DeepgramError("TTS API failed"))
    
    # Mock BookingService.handle_chat_message response
    mock_booking_response = {
        "trace_id": "test-trace-123",
        "reply_text": "Test response",
        "session_state": {}
    }
    
    with patch("app.api.audio_routes.get_deepgram_service") as mock_get_deepgram, \
         patch("app.api.audio_routes.get_booking_service") as mock_get_booking:
        
        # Setup mocks
        mock_deepgram_service = MagicMock()
        mock_deepgram_service.transcribe = mock_transcribe
        mock_deepgram_service.synthesize_stream = mock_synthesize
        mock_get_deepgram.return_value = mock_deepgram_service
        
        mock_booking_service = MagicMock()
        mock_booking_service.handle_chat_message = AsyncMock(return_value=mock_booking_response)
        mock_get_booking.return_value = mock_booking_service
        
        # Create test audio file
        audio_file = create_mock_audio_file()
        
        # Make request
        response = client.post(
            "/chat/audio",
            files={"audio": ("test.wav", audio_file, "audio/wav")},
            data={"session_id": "test-session-123"}
        )
        
        # Verify response
        assert response.status_code == 500
        data = response.json()
        assert "trace_id" in data
        assert "Audio processing failed" in data["error"]
        assert "TTS API failed" in data["error"]
        assert data["error_type"] == "DeepgramError"


@pytest.mark.asyncio
async def test_audio_endpoint_booking_service_error():
    """Test BookingService error returns 500.
    
    Requirements: 2.5
    """
    # Mock Deepgram transcribe response
    mock_transcribe = AsyncMock(return_value=("Test transcript", "asr-request-123"))
    
    # Mock BookingService to raise generic exception
    mock_handle_chat = AsyncMock(side_effect=Exception("Database connection failed"))
    
    with patch("app.api.audio_routes.get_deepgram_service") as mock_get_deepgram, \
         patch("app.api.audio_routes.get_booking_service") as mock_get_booking:
        
        # Setup mocks
        mock_deepgram_service = MagicMock()
        mock_deepgram_service.transcribe = mock_transcribe
        mock_get_deepgram.return_value = mock_deepgram_service
        
        mock_booking_service = MagicMock()
        mock_booking_service.handle_chat_message = mock_handle_chat
        mock_get_booking.return_value = mock_booking_service
        
        # Create test audio file
        audio_file = create_mock_audio_file()
        
        # Make request
        response = client.post(
            "/chat/audio",
            files={"audio": ("test.wav", audio_file, "audio/wav")},
            data={"session_id": "test-session-123"}
        )
        
        # Verify response
        assert response.status_code == 500
        data = response.json()
        assert "trace_id" in data
        assert "Internal server error" in data["error"]


@pytest.mark.asyncio
async def test_audio_endpoint_with_optional_user_id():
    """Test audio endpoint works without user_id (optional parameter).
    
    Requirements: 2.2
    """
    # Mock Deepgram transcribe response
    mock_transcribe = AsyncMock(return_value=("Test transcript", "asr-request-123"))
    
    # Mock Deepgram synthesize_stream response
    async def mock_audio_generator():
        yield b"audio_chunk"
    
    mock_synthesize = AsyncMock(return_value=(mock_audio_generator(), "tts-request-456"))
    
    # Mock BookingService.handle_chat_message response
    mock_booking_response = {
        "trace_id": "test-trace-123",
        "reply_text": "Test response",
        "session_state": {}
    }
    
    with patch("app.api.audio_routes.get_deepgram_service") as mock_get_deepgram, \
         patch("app.api.audio_routes.get_booking_service") as mock_get_booking:
        
        # Setup mocks
        mock_deepgram_service = MagicMock()
        mock_deepgram_service.transcribe = mock_transcribe
        mock_deepgram_service.synthesize_stream = mock_synthesize
        mock_get_deepgram.return_value = mock_deepgram_service
        
        mock_booking_service = MagicMock()
        mock_booking_service.handle_chat_message = AsyncMock(return_value=mock_booking_response)
        mock_get_booking.return_value = mock_booking_service
        
        # Create test audio file
        audio_file = create_mock_audio_file()
        
        # Make request without user_id
        response = client.post(
            "/chat/audio",
            files={"audio": ("test.wav", audio_file, "audio/wav")},
            data={"session_id": "test-session-123"}  # No user_id
        )
        
        # Verify response
        assert response.status_code == 200
        
        # Verify BookingService was called with user_id=None
        call_args = mock_booking_service.handle_chat_message.call_args
        assert call_args.kwargs["user_id"] is None


@pytest.mark.asyncio
async def test_audio_endpoint_various_audio_formats():
    """Test audio endpoint accepts various valid audio formats.
    
    Requirements: 2.2
    """
    valid_formats = [
        ("audio/wav", "test.wav"),
        ("audio/mpeg", "test.mp3"),
        ("audio/webm", "test.webm"),
        ("audio/ogg", "test.ogg"),
        ("audio/opus", "test.opus"),
    ]
    
    for content_type, filename in valid_formats:
        # Mock Deepgram transcribe response
        mock_transcribe = AsyncMock(return_value=("Test", "asr-123"))
        
        # Mock Deepgram synthesize_stream response
        async def mock_audio_generator():
            yield b"audio"
        
        mock_synthesize = AsyncMock(return_value=(mock_audio_generator(), "tts-456"))
        
        # Mock BookingService response
        mock_booking_response = {
            "trace_id": "test-trace",
            "reply_text": "Response",
            "session_state": {}
        }
        
        with patch("app.api.audio_routes.get_deepgram_service") as mock_get_deepgram, \
             patch("app.api.audio_routes.get_booking_service") as mock_get_booking:
            
            # Setup mocks
            mock_deepgram_service = MagicMock()
            mock_deepgram_service.transcribe = mock_transcribe
            mock_deepgram_service.synthesize_stream = mock_synthesize
            mock_get_deepgram.return_value = mock_deepgram_service
            
            mock_booking_service = MagicMock()
            mock_booking_service.handle_chat_message = AsyncMock(return_value=mock_booking_response)
            mock_get_booking.return_value = mock_booking_service
            
            # Create test audio file
            audio_file = create_mock_audio_file()
            
            # Make request
            response = client.post(
                "/chat/audio",
                files={"audio": (filename, audio_file, content_type)},
                data={"session_id": "test-session-123"}
            )
            
            # Verify response
            assert response.status_code == 200, f"Failed for format {content_type}"
