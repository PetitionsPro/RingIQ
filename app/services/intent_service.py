"""Intent service for LLM-based intent detection with structured output.

Detects user intents and extracts slots from transcripts using LLM
with structured JSON output for reliable parsing.
"""

import json
import re
from dataclasses import dataclass
from typing import Any

import dateparser
from dateparser.search import search_dates
from agno.agent import Agent
from agno.models.openai import OpenAIChat

from app.config import settings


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
    """Service for LLM-based intent detection and slot extraction."""
    
    def __init__(self):
        """Initialize the intent service with OpenAI LLM agent."""
        self._agent = None
        if settings.OPENAI_API_KEY:
            try:
                self._agent = Agent(
                    model=OpenAIChat(
                        id=settings.OPENAI_MODEL_ID,
                        api_key=settings.OPENAI_API_KEY
                    ),
                    description="Intent detection agent for voice booking system",
                    instructions=[
                        "You are an intent classifier for a voice booking system.",
                        "Analyze user transcripts and identify their intent.",
                        "Extract relevant information like service type, location, dates, and times.",
                        "Always respond with valid JSON only, no additional text.",
                    ],
                    markdown=False,
                )
    
            except Exception as e:
                print(f"Warning: Failed to initialize OpenAI agent: {e}")
                self._agent = None
    
    async def detect_intent_and_slots(
        self,
        transcript: str,
        session_state: dict[str, Any]
    ) -> IntentResult:
        """LLM-based intent detection with structured output.
        
        Uses OpenAI GPT to classify intent and extract slots from user transcript.
        
        Args:
            transcript: User transcript text
            session_state: Current session state for context
            
        Returns:
            IntentResult with detected intent, slots, and confidence
            
        """
        if not self._agent:
            # Fallback to rules if LLM not available
            return self._detect_with_rules(transcript, session_state)
        
        try:
            # Use LLM for intent detection
            result = await self._detect_with_llm(transcript, session_state)
            return result
        except Exception as e:
            print(f"LLM intent detection failed: {e}, falling back to rules")
            return self._detect_with_rules(transcript, session_state)
    
    async def _detect_with_llm(
        self,
        transcript: str,
        session_state: dict[str, Any]
    ) -> IntentResult:
        """Detect intent using OpenAI LLM with structured output.
        
        Args:
            transcript: User transcript text
            session_state: Current session state for context
            
        Returns:
            IntentResult with detected intent, slots, and confidence
        """
        current_stage = session_state.get("flow_stage", "intent_identification")
        existing_slots = session_state.get("slots", {})
        
        prompt = f"""Analyze this user message and classify the intent.

User message: "{transcript}"

Current conversation stage: {current_stage}
Existing context: {json.dumps(existing_slots, indent=2)}

Classify the intent as one of:
- "search": User wants to find a contractor (plumber, electrician, etc.)
- "quote": User wants pricing information
- "hold": User wants to reserve/hold a contractor
- "confirmation": User confirms a booking (says "confirm", "yes", "go ahead")
- "cancellation": User wants to cancel (says "cancel", "stop", "nevermind")
- "status": User asks about booking status
- "unknown": Intent is unclear

Extract these slots if present:
- specialization: Service type (plumbing, electrical, carpentry, painting)
- area: Location/city name
- scheduled_phrase: Any date/time mentioned
- contractor_id: If referring to a specific contractor

Respond with ONLY valid JSON in this exact format:
{{
  "intent": "search",
  "confidence": 0.95,
  "slots": {{
    "specialization": "plumbing",
    "area": "Brooklyn"
  }}
}}"""

        response = await self._agent.arun(prompt)
        response_text = response.content.strip()
        
        # Try to parse JSON from response
        try:
            # Remove markdown code blocks if present
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0].strip()
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0].strip()
            
            result_data = json.loads(response_text)
            
            intent = result_data.get("intent", "unknown")
            confidence = float(result_data.get("confidence", 0.7))
            slots = result_data.get("slots", {})
            
            # Post-process schedule slots with dateparser
            if "scheduled_phrase" in slots or any(
                keyword in transcript.lower() 
                for keyword in ["today", "tomorrow", "next", "am", "pm", "at", "on"]
            ):
                schedule_slots = self._extract_schedule_slot(transcript)
                slots.update(schedule_slots)
            
            # Map specialization to specialization_id
            if "specialization" in slots:
                spec_map = {
                    "plumbing": "plumbing",
                    "electrical": "electrical",
                    "carpentry": "carpentry",
                    "painting": "painting",
                }
                spec = slots["specialization"].lower()
                for key, value in spec_map.items():
                    if key in spec:
                        slots["specialization_id"] = value
                        slots["specialization"] = value
                        break
            
            return IntentResult(
                intent=intent,
                slots=slots,
                confidence=confidence
            )
            
        except (json.JSONDecodeError, ValueError, KeyError) as e:
            print(f"Failed to parse LLM response: {e}")
            print(f"Response was: {response_text}")
            # Fallback to rules
            return self._detect_with_rules(transcript, session_state)
    
    def _detect_with_rules(
        self,
        transcript: str,
        session_state: dict[str, Any]
    ) -> IntentResult:
        """Fallback rule-based detection when LLM is unavailable.
        
        Args:
            transcript: User transcript text
            session_state: Current session state for context
            
        Returns:
            IntentResult with detected intent, slots, and confidence
        """
        transcript_lower = transcript.lower()
        slots = self._extract_schedule_slot(transcript)
        
        # Simple keyword matching as fallback
        if any(word in transcript_lower for word in ["confirm", "yes confirm", "go ahead"]):
            return IntentResult(intent="confirmation", slots=slots, confidence=0.95)
        
        if any(word in transcript_lower for word in ["cancel", "stop", "nevermind"]):
            return IntentResult(intent="cancellation", slots=slots, confidence=0.95)
        
        if any(word in transcript_lower for word in ["hold", "reserve"]):
            return IntentResult(intent="hold", slots=slots, confidence=0.8)
        
        if any(word in transcript_lower for word in ["how much", "cost", "price", "quote"]):
            return IntentResult(intent="quote", slots=slots, confidence=0.85)
        
        if any(word in transcript_lower for word in ["find", "need", "want", "looking for"]):
            slots.update(self._extract_search_slots(transcript))
            return IntentResult(intent="search", slots=slots, confidence=0.6)
        
        return IntentResult(intent="unknown", slots=slots, confidence=0.3)
    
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
