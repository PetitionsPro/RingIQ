"""Intent service for hybrid rules-first + LLM fallback intent detection.

Detects user intents and extracts slots from transcripts using regex patterns
with LLM fallback for low-confidence results.
"""

import re
from dataclasses import dataclass
from typing import Any

import dateparser
from dateparser.search import search_dates


@dataclass
class IntentResult:
    """Result of intent detection.
    
    Attributes:
        intent: Detected intent name
        slots: Extracted slot values
        confidence: Confidence score (0.0 to 1.0)
    """
    intent: str
    slots: dict[str, Any]
    confidence: float


class IntentService:
    """Service for intent detection and slot extraction."""
    
    # Intent patterns with regex
    CONFIRMATION_PATTERN = re.compile(
        r'\b(confirm|yes,?\s*confirm|go\s*ahead)\b',
        re.IGNORECASE
    )
    
    CANCELLATION_PATTERN = re.compile(
        r'\b(cancel|stop|nevermind|never\s*mind)\b',
        re.IGNORECASE
    )
    
    SEARCH_PATTERN = re.compile(
        r'\b(find|search|looking\s*for|need|want)\b',
        re.IGNORECASE
    )
    
    QUOTE_PATTERN = re.compile(
        r'\b(how\s*much|cost|price|quote)\b',
        re.IGNORECASE
    )

    HOLD_PATTERN = re.compile(
        r"\b(hold|reserve|put\s*(?:me\s*)?on\s*hold|lock\s*(?:it|that))\b",
        re.IGNORECASE,
    )
    
    async def detect_intent_and_slots(
        self,
        transcript: str,
        session_state: dict[str, Any]
    ) -> IntentResult:
        """Hybrid rules-first + LLM fallback intent detection.
        
        Applies keyword and regex rules before invoking LLM-based detection.
        Uses LLM fallback only when rule-based detection produces low confidence.
        
        Args:
            transcript: User transcript text
            session_state: Current session state for context
            
        Returns:
            IntentResult with detected intent, slots, and confidence
            
        Requirements: 11.1, 11.2, 11.3, 11.4, 11.5
        """
        # Try rules-first approach
        result = self._detect_with_rules(transcript, session_state)
        
        # If confidence is low, use LLM fallback
        if result.confidence < 0.7:
            # TODO: Implement LLM fallback when Agno integration is ready
            # For now, return the rules-based result
            pass
        
        return result
    
    def _detect_with_rules(
        self,
        transcript: str,
        session_state: dict[str, Any]
    ) -> IntentResult:
        """Detect intent using regex patterns and keyword matching.
        
        Args:
            transcript: User transcript text
            session_state: Current session state for context
            
        Returns:
            IntentResult with detected intent, slots, and confidence
        """
        slots = self._extract_schedule_slot(transcript)
        
        # Check for confirmation intent
        if self.CONFIRMATION_PATTERN.search(transcript):
            return IntentResult(
                intent="confirmation",
                slots=slots,
                confidence=0.95
            )
        
        # Check for cancellation intent
        if self.CANCELLATION_PATTERN.search(transcript):
            return IntentResult(
                intent="cancellation",
                slots=slots,
                confidence=0.95
            )
        
        # Check for quote intent
        if self.QUOTE_PATTERN.search(transcript):
            return IntentResult(
                intent="quote",
                slots=slots,
                confidence=0.85
            )

        # Check for hold intent requests
        if self.HOLD_PATTERN.search(transcript):
            return IntentResult(
                intent="hold",
                slots=slots,
                confidence=0.8,
            )
        
        # Check for search intent and extract slots
        if self.SEARCH_PATTERN.search(transcript):
            # Try to extract specialization and area
            slots = self._extract_search_slots(transcript)
            return IntentResult(
                intent="search",
                slots=slots,
                confidence=0.8 if slots else 0.6
            )
        
        # Default to unknown intent with low confidence
        return IntentResult(
            intent="unknown",
            slots=slots,
            confidence=0.3
        )
    
    def _extract_search_slots(self, transcript: str) -> dict[str, Any]:
        """Extract specialization and area from search transcript.
        
        Args:
            transcript: User transcript text
            
        Returns:
            Dictionary with extracted slots (specialization, area)
        """
        slots = {}
        transcript_lower = transcript.lower()
        
        # Common specializations
        specializations = {
            "plumber": "plumbing",
            "plumbing": "plumbing",
            "electrician": "electrical",
            "electrical": "electrical",
            "carpenter": "carpentry",
            "carpentry": "carpentry",
            "painter": "painting",
            "painting": "painting",
        }
        
        for keyword, spec_id in specializations.items():
            if keyword in transcript_lower:
                slots["specialization"] = spec_id
                break
        
        # Try to extract location/area
        # Look for patterns like "in [location]" or "near [location]"
        location_match = re.search(
            r'\b(?:in|near|around)\s+([a-zA-Z]+(?:\s+[a-zA-Z]+)*)',
            transcript,
            re.IGNORECASE
        )
        if location_match:
            area = location_match.group(1).strip()
            if area:
                slots["area"] = area
        
        slots.update(self._extract_schedule_slot(transcript))

        return slots

    def _extract_schedule_slot(self, transcript: str) -> dict[str, Any]:
        """Attempt to normalize schedule information from transcript text."""

        if not self._contains_schedule_hint(transcript):
            return {}

        parsed_dt = dateparser.parse(
            transcript,
            settings={
                "PREFER_DATES_FROM": "future",
                "RETURN_AS_TIMEZONE_AWARE": True,
            },
        )

        matched_phrase = transcript.strip()

        if parsed_dt is None:
            matches = search_dates(
                transcript,
                settings={
                    "PREFER_DATES_FROM": "future",
                    "RETURN_AS_TIMEZONE_AWARE": True,
                },
            )
            if not matches:
                return {}

            matched_phrase, parsed_dt = matches[0]

        if parsed_dt is None:
            return {}

        return {
            "scheduled_phrase": matched_phrase.strip(),
            "scheduled_start_iso": parsed_dt.isoformat(),
            "scheduled_date": parsed_dt.strftime("%Y-%m-%d"),
            "scheduled_time": parsed_dt.strftime("%H:%M"),
        }

    @staticmethod
    def _contains_schedule_hint(transcript: str) -> bool:
        """Simple heuristic to determine if schedule details might be included."""

        lowered = transcript.lower()
        keywords = (
            "today",
            "tomorrow",
            "next",
            "am",
            "pm",
            "morning",
            "afternoon",
            "evening",
            "tonight",
            "this ",
            " on ",
            " at ",
        )
        if any(keyword in lowered for keyword in keywords):
            return True

        digit_time_pattern = re.compile(r"\b\d{1,2}(:\d{2})?\s*(am|pm)?\b", re.IGNORECASE)
        return bool(digit_time_pattern.search(transcript))
    
    def missing_slots_for_intent(
        self,
        intent: str,
        session_state: dict[str, Any]
    ) -> list[str]:
        """Check for missing required slots for an intent.
        
        Args:
            intent: Intent name
            session_state: Current session state
            
        Returns:
            List of missing slot names
            
        Requirements: 11.4, 11.5
        """
        slots = session_state.get("slots", {})
        missing = []
        
        if intent == "search":
            if not slots.get("specialization"):
                missing.append("specialization")
            if not slots.get("area"):
                missing.append("area")
        
        elif intent == "quote":
            if not slots.get("contractor_id"):
                missing.append("contractor_id")
            if not slots.get("specialization_id"):
                missing.append("specialization_id")
            if not slots.get("quantity"):
                missing.append("quantity")
        
        elif intent == "hold":
            if not slots.get("contractor_id"):
                missing.append("contractor_id")
        
        elif intent == "confirmation":
            if not slots.get("hold_token"):
                missing.append("hold_token")
        
        return missing
    
    def generate_clarifying_question(
        self,
        missing_slots: list[str]
    ) -> str:
        """Generate question to fill missing slots.
        
        Args:
            missing_slots: List of missing slot names
            
        Returns:
            Clarifying question string
            
        Requirements: 11.4, 11.5
        """
        if not missing_slots:
            return ""
        
        # Map slot names to user-friendly questions
        questions = {
            "specialization": "What type of service do you need?",
            "area": "What area are you located in?",
            "contractor_id": "Which contractor would you like to select?",
            "specialization_id": "What service are you interested in?",
            "quantity": "How many hours do you need?",
            "hold_token": "I don't have an active hold. Would you like to search for contractors first?",
        }
        
        # Return question for first missing slot
        first_missing = missing_slots[0]
        return questions.get(first_missing, f"Could you provide {first_missing}?")
