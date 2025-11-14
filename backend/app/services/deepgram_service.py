"""Deepgram service for ASR and TTS operations.

Provides transcription (ASR) and text-to-speech (TTS) streaming capabilities
using the Deepgram API.
"""

from __future__ import annotations

from typing import AsyncIterator

from deepgram import AsyncDeepgramClient


class DeepgramError(Exception):
    """Raised when Deepgram API operations fail."""


class DeepgramService:
    """Service for Deepgram ASR and TTS operations."""
    
    def __init__(self, api_key: str):
        """Initialize with Deepgram API key.
        
        Args:
            api_key: Deepgram API key for authentication
        """
        self.client = AsyncDeepgramClient(api_key=api_key)
    
    async def transcribe(
        self,
        audio_data: bytes,
        *,
        model: str = "nova-2",
        language: str = "en-US",
    ) -> tuple[str, str]:
        """Transcribe audio to text using Deepgram ASR.
        
        Args:
            audio_data: Raw audio bytes
            model: Deepgram model (default: nova-2)
            language: Language code (default: en-US)
            
        Returns:
            Tuple of (transcribed text, deepgram request_id)
            
        Raises:
            DeepgramError: If transcription fails
        """
        try:
            response = await self.client.listen.v1.media.transcribe_file(
                request=audio_data,
                model=model,
                language=language
            )
            
            # Extract transcript from response
            transcript = response.results.channels[0].alternatives[0].transcript
            
            # Extract request_id for correlation with Deepgram Console
            request_id = response.metadata.request_id
            
            return transcript, request_id
            
        except Exception as e:
            raise DeepgramError(f"Transcription failed: {str(e)}") from e
    
    def synthesize_stream(
        self,
        text: str,
        *,
        model: str = "aura-asteria-en",
        encoding: str = "linear16",
        sample_rate: int = 24000,
    ) -> tuple[AsyncIterator[bytes], str]:
        """Stream TTS audio chunks from Deepgram.
        
        Args:
            text: Text to synthesize
            model: Deepgram TTS model (default: aura-asteria-en)
            encoding: Audio encoding (default: linear16)
            sample_rate: Sample rate in Hz (default: 24000)
            
        Returns:
            Tuple of (audio chunk iterator, deepgram request_id)
            
        Raises:
            DeepgramError: If synthesis fails
        """
        try:
            # generate() returns AsyncIterator[bytes] directly in SDK 5.x
            audio_iterator = self.client.speak.v1.audio.generate(
                text=text,
                model=model,
                encoding=encoding,
                sample_rate=sample_rate
            )
            
            # SDK 5.x doesn't provide request_id for streaming TTS
            # We'll use "unknown" as a placeholder
            request_id = "unknown"
            
            async def audio_generator() -> AsyncIterator[bytes]:
                """Generate audio chunks from Deepgram response."""
                try:
                    async for chunk in audio_iterator:
                        yield chunk
                except Exception as e:
                    raise DeepgramError(f"Audio streaming failed: {str(e)}") from e
            
            return audio_generator(), request_id
            
        except DeepgramError:
            raise
        except Exception as e:
            raise DeepgramError(f"TTS synthesis failed: {str(e)}") from e
