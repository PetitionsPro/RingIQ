"""Unit tests for DeepgramService.

Tests ASR transcription and TTS synthesis with mocked Deepgram API responses.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.deepgram_service import DeepgramError, DeepgramService


@pytest.fixture
def deepgram_service() -> DeepgramService:
    """Create DeepgramService instance with test API key."""
    return DeepgramService(api_key="test-api-key")


@pytest.mark.asyncio
async def test_transcribe_success(deepgram_service: DeepgramService) -> None:
    """Test successful audio transcription."""
    # Mock response structure
    mock_response = MagicMock()
    mock_response.results.channels = [MagicMock()]
    mock_response.results.channels[0].alternatives = [MagicMock()]
    mock_response.results.channels[0].alternatives[0].transcript = "Hello world"
    mock_response.metadata.request_id = "test-request-123"
    
    # Mock the Deepgram client
    with patch.object(
        deepgram_service.client.listen.v1.media,
        "transcribe_file",
        new_callable=AsyncMock,
        return_value=mock_response
    ):
        audio_data = b"fake audio data"
        transcript, request_id = await deepgram_service.transcribe(audio_data)
        
        assert transcript == "Hello world"
        assert request_id == "test-request-123"


@pytest.mark.asyncio
async def test_transcribe_api_error(deepgram_service: DeepgramService) -> None:
    """Test transcription handles API errors."""
    # Mock API error
    with patch.object(
        deepgram_service.client.listen.v1.media,
        "transcribe_file",
        new_callable=AsyncMock,
        side_effect=Exception("API connection failed")
    ):
        audio_data = b"fake audio data"
        
        with pytest.raises(DeepgramError) as exc_info:
            await deepgram_service.transcribe(audio_data)
        
        assert "Transcription failed" in str(exc_info.value)
        assert "API connection failed" in str(exc_info.value)


@pytest.mark.asyncio
async def test_transcribe_with_custom_params(deepgram_service: DeepgramService) -> None:
    """Test transcription with custom model and language parameters."""
    mock_response = MagicMock()
    mock_response.results.channels = [MagicMock()]
    mock_response.results.channels[0].alternatives = [MagicMock()]
    mock_response.results.channels[0].alternatives[0].transcript = "Custom test"
    mock_response.metadata.request_id = "custom-request-456"
    
    with patch.object(
        deepgram_service.client.listen.v1.media,
        "transcribe_file",
        new_callable=AsyncMock,
        return_value=mock_response
    ) as mock_transcribe:
        audio_data = b"fake audio data"
        transcript, request_id = await deepgram_service.transcribe(
            audio_data,
            model="nova-3",
            language="es-ES"
        )
        
        assert transcript == "Custom test"
        assert request_id == "custom-request-456"
        assert mock_transcribe.called


@pytest.mark.asyncio
async def test_synthesize_stream_success(deepgram_service: DeepgramService) -> None:
    """Test successful TTS audio streaming."""
    # Create async generator for audio chunks
    async def mock_audio_iterator():
        yield b"chunk1"
        yield b"chunk2"
        yield b"chunk3"
    
    with patch.object(
        deepgram_service.client.speak.v1.audio,
        "generate",
        return_value=mock_audio_iterator()
    ):
        text = "Hello, this is a test"
        audio_generator, request_id = deepgram_service.synthesize_stream(text)
        
        # SDK 5.x doesn't provide request_id for streaming
        assert request_id == "unknown"
        
        # Collect chunks from generator
        chunks = []
        async for chunk in audio_generator:
            chunks.append(chunk)
        
        assert len(chunks) == 3
        assert chunks[0] == b"chunk1"
        assert chunks[1] == b"chunk2"
        assert chunks[2] == b"chunk3"


@pytest.mark.asyncio
async def test_synthesize_stream_api_error(deepgram_service: DeepgramService) -> None:
    """Test TTS synthesis handles API errors."""
    with patch.object(
        deepgram_service.client.speak.v1.audio,
        "generate",
        side_effect=Exception("TTS API error")
    ):
        text = "Test text"
        
        with pytest.raises(DeepgramError) as exc_info:
            deepgram_service.synthesize_stream(text)
        
        assert "TTS synthesis failed" in str(exc_info.value)
        assert "TTS API error" in str(exc_info.value)


@pytest.mark.asyncio
async def test_synthesize_stream_error_during_iteration(deepgram_service: DeepgramService) -> None:
    """Test TTS handles errors during audio chunk iteration."""
    # Create async generator that raises error
    async def mock_audio_iterator_with_error():
        yield b"chunk1"
        raise Exception("Streaming error")
    
    with patch.object(
        deepgram_service.client.speak.v1.audio,
        "generate",
        return_value=mock_audio_iterator_with_error()
    ):
        text = "Test text"
        audio_generator, request_id = deepgram_service.synthesize_stream(text)
        
        assert request_id == "unknown"
        
        # Try to consume generator - should raise DeepgramError
        with pytest.raises(DeepgramError) as exc_info:
            async for chunk in audio_generator:
                pass
        
        assert "Audio streaming failed" in str(exc_info.value)


@pytest.mark.asyncio
async def test_synthesize_stream_with_custom_params(deepgram_service: DeepgramService) -> None:
    """Test TTS synthesis with custom parameters."""
    async def mock_audio_iterator():
        yield b"audio_data"
    
    with patch.object(
        deepgram_service.client.speak.v1.audio,
        "generate",
        return_value=mock_audio_iterator()
    ) as mock_generate:
        text = "Custom parameters test"
        audio_generator, request_id = deepgram_service.synthesize_stream(
            text,
            model="aura-zeus-en",
            encoding="opus",
            sample_rate=48000
        )
        
        assert request_id == "unknown"
        assert mock_generate.called
        
        # Consume generator
        chunks = [chunk async for chunk in audio_generator]
        assert len(chunks) == 1


@pytest.mark.asyncio
async def test_synthesize_stream_no_request_id(deepgram_service: DeepgramService) -> None:
    """Test TTS always returns 'unknown' for request_id in SDK 5.x."""
    async def mock_audio_iterator():
        yield b"chunk"
    
    with patch.object(
        deepgram_service.client.speak.v1.audio,
        "generate",
        return_value=mock_audio_iterator()
    ):
        text = "Test"
        audio_generator, request_id = deepgram_service.synthesize_stream(text)
        
        # SDK 5.x doesn't provide request_id for streaming
        assert request_id == "unknown"
        
        # Generator should still work
        chunks = [chunk async for chunk in audio_generator]
        assert len(chunks) == 1
