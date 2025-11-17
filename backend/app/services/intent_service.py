"""Intent service for LLM-based intent detection with structured output.

Detects user intents and extracts slots from transcripts using LLM
with structured JSON output for reliable parsing.
"""

import json
import re
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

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
        # Only initialize LLM if explicitly enabled
        if settings.USE_LLM_INTENT_DETECTION and settings.OPENAI_API_KEY:
            try:
                self._agent = Agent(
                    model=OpenAIChat(
                        id=settings.OPENAI_MODEL_ID,
                        api_key=settings.OPENAI_API_KEY,
                        timeout=10.0,  # Total request timeout
                        max_retries=1,  # Fail fast on errors
                    ),
                    description="Intent detection agent for voice booking system",
                    instructions=[
                        "You are an intent classifier for a voice booking system.",
                        "Analyze the user's message and conversation context to determine their intent.",
                        "Extract relevant slot values from the message.",
                        "Respond with JSON only, no explanation.",
                    ],
                    markdown=False,
                    # Performance optimizations
                    use_json_mode=True,  # Force JSON output without strict schema
                    cache_session=True,  # Cache session in memory for faster access
                    resolve_in_context=False,  # Skip variable resolution (not using templates)
                    telemetry=False,  # Disable telemetry to reduce overhead
                )
    
            except Exception as e:
                print(f"Warning: Failed to initialize OpenAI agent: {e}")
                self._agent = None
    
    async def detect_intent_and_slots(
        self,
        transcript: str,
        session_state: dict[str, Any]
    ) -> IntentResult:
        """Intent detection with LLM or rule-based fallback.
        
        Uses OpenAI GPT to classify intent and extract slots from user transcript.
        Falls back to rules if LLM is disabled or unavailable.
        
        Args:
            transcript: User transcript text
            session_state: Current session state for context
            
        Returns:
            IntentResult with detected intent, slots, and confidence
            
        """
        # If LLM is disabled, use rules only
        if not settings.USE_LLM_INTENT_DETECTION:
            result = self._detect_with_rules(transcript, session_state)
            print(f"[Intent] Rule-based detection (LLM disabled): {result.intent} (confidence: {result.confidence})")
            return result
        
        # If LLM is not available, fallback to rules
        if not self._agent:
            result = self._detect_with_rules(transcript, session_state)
            print(f"[Intent] Rule-based detection (LLM unavailable): {result.intent} (confidence: {result.confidence})")
            return result
        
        # Use LLM for all intent detection (default behavior)
        try:
            result = await self._detect_with_llm(transcript, session_state)
            print(f"[Intent] LLM detection: {result.intent} (confidence: {result.confidence}, slots: {list(result.slots.keys())})")
            return result
        except Exception as e:
            print(f"[Intent] LLM detection failed: {e}, falling back to rules")
            result = self._detect_with_rules(transcript, session_state)
            print(f"[Intent] Fallback to rules: {result.intent} (confidence: {result.confidence})")
            return result
    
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
        # OPTIMIZATION: Include conversation history and stage for context
        existing_slots = session_state.get("slots", {})
        current_stage = session_state.get("flow_stage", "discovery")
        conversation_history = session_state.get("_conversation_history", [])
        
        # Only include relevant slots (not full session state)
        context_slots = {
            k: v for k, v in existing_slots.items() 
            if k in ["specialization", "area", "contractor_id"]
        }
        
        # Format conversation history (last 2 exchanges only for brevity)
        history_text = ""
        if conversation_history:
            recent_history = conversation_history[-4:]  # Last 2 exchanges (4 messages)
            history_lines = []
            for msg in recent_history:
                role = "AI" if msg["role"] == "assistant" else "User"
                # Truncate long messages to reduce token count
                content = msg['content'][:100] + "..." if len(msg['content']) > 100 else msg['content']
                history_lines.append(f"{role}: {content}")
            history_text = "\n".join(history_lines)
        
        prompt = f"""Classify the user's intent and extract slot values.

Conversation History:
{history_text if history_text else "No previous messages"}

Current Stage: {current_stage}
Existing Slots: {json.dumps(context_slots) if context_slots else "{}"}

User Message: "{transcript}"

Available Intents:
- greeting: User is greeting or saying hello
- search: User wants to find contractors for a service
- quote: User wants pricing information
- hold: User wants to reserve a contractor
- confirmation: User is confirming a booking
- cancellation: User wants to cancel
- status: User wants to check booking status
- unknown: Intent is unclear

Slots to Extract:
- specialization: Service type (plumbing, electrical, kitchen-remodeling, bathroom-remodeling, roofing, deck-building, flooring, etc.)
- area: City name (Austin, San Antonio, New York, Chicago, Seattle, Denver, Miami, Boston, Phoenix)
- scheduled_phrase: Any date/time mentioned
- contractor_id: Contractor reference
- quantity: Number of hours/units
- unit: Time unit (hours, days)
- booking_ref: Booking reference number"""

        response = await self._agent.arun(prompt)
        response_text = response.content.strip()
        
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
            # Only try to parse schedule if we don't already have a normalized time
            # and the transcript contains clear schedule hints or LLM hinted at a phrase
            if (
                "scheduled_start_iso" not in slots
                and ("scheduled_phrase" in slots or self._contains_schedule_hint(transcript))
            ):
                schedule_slots = self._extract_schedule_slot(transcript, session_state)
                slots.update(schedule_slots)
            
            # Normalize and validate area/location values
            if "area" in slots and isinstance(slots["area"], str):
                normalized_area = self._normalize_area(str(slots["area"]))
                # Validate against known contractor locations from database
                valid_locations = {
                    "austin": "Austin",
                    "san antonio": "San Antonio",
                    "new york": "New York",
                    "chicago": "Chicago",
                    "seattle": "Seattle",
                    "denver": "Denver",
                    "miami": "Miami",
                    "boston": "Boston",
                    "phoenix": "Phoenix",
                }
                # Try to match normalized area to valid locations
                matched_location = valid_locations.get(normalized_area.lower())
                if matched_location:
                    slots["area"] = matched_location
                else:
                    # Keep the normalized area even if not in our list
                    # (user might be in a nearby area)
                    slots["area"] = normalized_area
            
            # Normalize quantity to integer
            if "quantity" in slots:
                try:
                    slots["quantity"] = int(slots["quantity"])
                except (ValueError, TypeError):
                    # If LLM returned non-numeric, try to extract from transcript
                    import re
                    match = re.search(r'\b(\d+)\s*(hour|hr|day)', transcript.lower())
                    if match:
                        slots["quantity"] = int(match.group(1))
                        slots["unit"] = "hours" if "hour" in match.group(2) or "hr" in match.group(2) else "days"
            
            # Default unit to hours if quantity present but no unit
            if "quantity" in slots and "unit" not in slots:
                slots["unit"] = "hours"

            # Map specialization to specialization_id (matches database specializations table)
            if "specialization" in slots:
                # Known specializations and common variants mapped to canonical IDs
                # These IDs must match the 'id' column in the specializations table
                spec_map = {
                    # Trades
                    "plumbing": "plumbing",
                    "plumber": "plumbing",
                    "pipe": "plumbing",
                    "leak": "plumbing",
                    "drain": "plumbing",
                    "faucet": "plumbing",
                    "sink": "plumbing",
                    "toilet": "plumbing",
                    
                    "electrical": "electrical",
                    "electrician": "electrical",
                    "wiring": "electrical",
                    "outlet": "electrical",
                    "circuit": "electrical",
                    "breaker": "electrical",
                    
                    # Remodeling
                    "kitchen remodeling": "kitchen-remodeling",
                    "kitchen remodel": "kitchen-remodeling",
                    "kitchen": "kitchen-remodeling",
                    "kitchen renovation": "kitchen-remodeling",
                    
                    "bathroom remodeling": "bathroom-remodeling",
                    "bathroom remodel": "bathroom-remodeling",
                    "bathroom": "bathroom-remodeling",
                    "bathroom renovation": "bathroom-remodeling",
                    
                    "basement finishing": "basement-finishing",
                    "basement": "basement-finishing",
                    "basement remodel": "basement-finishing",
                    
                    "flip": "flip-rehab",
                    "rehab": "flip-rehab",
                    "flip and rehab": "flip-rehab",
                    "renovation": "flip-rehab",
                    
                    # Exterior
                    "exterior": "exterior-work",
                    "exterior work": "exterior-work",
                    "siding": "exterior-work",
                    
                    "roofing": "roofing",
                    "roof": "roofing",
                    "shingles": "roofing",
                    
                    "deck": "deck-building",
                    "deck building": "deck-building",
                    "patio": "deck-building",
                    
                    "stone veneer": "stone-veneer",
                    "stone": "stone-veneer",
                    "veneer": "stone-veneer",
                    
                    # Interior
                    "painting": "indoor-painting",
                    "painter": "indoor-painting",
                    "paint": "indoor-painting",
                    "indoor painting": "indoor-painting",
                    
                    "flooring": "flooring",
                    "floor": "flooring",
                    "hardwood": "flooring",
                    "tile": "flooring",
                    "carpet": "flooring",
                }
                spec = str(slots["specialization"]).lower().strip()
                # Try exact key first, then substring contains fallback
                canonical = spec_map.get(spec)
                if not canonical:
                    for key, value in spec_map.items():
                        if key in spec:
                            canonical = value
                            break
                if canonical:
                    slots["specialization_id"] = canonical
                    # Keep the human term but also store normalized specialization for downstream
                    slots["specialization"] = canonical
            
            # Keyword-based override for critical intents to reduce LLM misclassification
            lowered = transcript.lower()
            if any(word in lowered for word in ["hold", "reserve"]):
                intent = "hold"
            elif any(word in lowered for word in ["confirm", "go ahead", "please confirm"]):
                intent = "confirmation"
            # Detect greetings (simple patterns)
            elif self._is_greeting(transcript):
                intent = "greeting"

            return IntentResult(intent=intent, slots=slots, confidence=confidence)
            
        except (json.JSONDecodeError, ValueError, KeyError) as e:
            print(f"Failed to parse LLM response: {e}")
            # Fallback to rules
            return self._detect_with_rules(transcript, session_state)
    
    def _is_simple_intent(self, transcript: str) -> bool:
        """Check if transcript has clear intent keywords (fast path).
        
        Returns True if we can confidently detect intent without LLM.
        """
        transcript_lower = transcript.lower().strip()
        
        # Very short responses are usually simple
        if len(transcript_lower.split()) <= 3:
            return True
        
        # Clear confirmation/cancellation keywords
        simple_keywords = [
            "yes", "yeah", "yup", "sure", "ok", "okay", "confirm", "go ahead",
            "no", "nope", "cancel", "stop", "nevermind",
            "hold", "reserve", "book it", "book for", "schedule it", "schedule for",
            "status", "check", "what's my",
        ]
        
        return any(keyword in transcript_lower for keyword in simple_keywords)
    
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
        slots = self._extract_schedule_slot(transcript, session_state)
        
        # Log for debugging
        existing_slots = session_state.get("slots", {})
        print(f"[Rules] Transcript: '{transcript}'")
        print(f"[Rules] Existing slots: {existing_slots}")

        # Check for greetings first
        if self._is_greeting(transcript):
            return IntentResult(intent="greeting", slots=slots, confidence=0.95)

        # Simple keyword matching as fallback
        if any(word in transcript_lower for word in ["confirm", "yes confirm", "go ahead", "book it", "book for", "schedule it", "schedule for"]):
            return IntentResult(intent="confirmation", slots=slots, confidence=0.95)

        if any(word in transcript_lower for word in ["cancel", "stop", "nevermind"]):
            return IntentResult(intent="cancellation", slots=slots, confidence=0.95)

        if any(word in transcript_lower for word in ["hold", "reserve"]):
            return IntentResult(intent="hold", slots=slots, confidence=0.8)

        if any(word in transcript_lower for word in ["how much", "cost", "price", "quote"]):
            return IntentResult(intent="quote", slots=slots, confidence=0.85)

        if any(word in transcript_lower for word in ["find", "need", "want", "looking for"]):
            slots.update(self._extract_search_slots(transcript, session_state))
            return IntentResult(intent="search", slots=slots, confidence=0.6)
        
        # Check if user is providing location information (context-aware)
        # This handles responses like "I am in Austin" or "I'm located in Austin"
        if any(word in transcript_lower for word in [" in ", " near ", " around ", "located in", "located near", "i'm in", "i am in"]):
            # Extract location
            search_slots = self._extract_search_slots(transcript, session_state)
            slots.update(search_slots)
            print(f"[Rules] Location keywords found, extracted slots: {search_slots}")
            # If we have existing specialization in session, this is continuing search
            existing_spec = (session_state.get("slots", {}) or {}).get("specialization_id")
            if existing_spec:
                print(f"[Rules] Found existing specialization: {existing_spec}, intent=search")
                return IntentResult(intent="search", slots=slots, confidence=0.8)
            # Otherwise, might be providing location for first time
            if slots.get("area"):
                print(f"[Rules] Found area: {slots.get('area')}, intent=search")
                return IntentResult(intent="search", slots=slots, confidence=0.7)

        print(f"[Rules] No intent matched, returning unknown with slots: {slots}")
        return IntentResult(intent="unknown", slots=slots, confidence=0.3)
    
    def _extract_search_slots(self, transcript: str, session_state: dict[str, Any] | None = None) -> dict[str, Any]:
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
            # trades
            "plumber": "plumbing",
            "plumbing": "plumbing",
            "electrician": "electrical",
            "electrical": "electrical",
            "carpenter": "carpentry",
            "carpentry": "carpentry",
            "painter": "painting",
            "painting": "painting",
            # remodeling and others
            "kitchen remodeling": "kitchen-remodeling",
            "kitchen remodel": "kitchen-remodeling",
            "kitchen": "kitchen-remodeling",
            "bathroom remodeling": "bathroom-remodeling",
            "bathroom": "bathroom-remodeling",
            "basement finishing": "basement-finishing",
            "basement": "basement-finishing",
            "exterior": "exterior-work",
            "exterior work": "exterior-work",
            "roofing": "roofing",
            "deck": "deck-building",
            "deck building": "deck-building",
            "flooring": "flooring",
            "stone veneer": "stone-veneer",
        }
        
        for keyword, spec_id in specializations.items():
            if keyword in transcript_lower:
                # Store both a normalized specialization label and its id used by DB
                slots["specialization"] = spec_id
                slots["specialization_id"] = spec_id
                break
        
        # Try to extract location/area with multiple patterns
        # Pattern 1: "in [location]", "near [location]", "around [location]"
        location_match = re.search(
            r'\b(?:in|near|around|at)\s+([a-zA-Z]+(?:\s+[a-zA-Z]+)*)',
            transcript,
            re.IGNORECASE
        )
        if location_match:
            area = location_match.group(1).strip()
            if area and len(area) > 2:  # Avoid single letters
                slots["area"] = self._normalize_area(area)
        
        # Pattern 2: "located in [location]", "I'm in [location]", "I am in [location]"
        if not slots.get("area"):
            location_match = re.search(
                r'\b(?:located|living|staying|based)\s+(?:in|near|at)\s+([a-zA-Z]+(?:\s+[a-zA-Z]+)*)',
                transcript,
                re.IGNORECASE
            )
            if location_match:
                area = location_match.group(1).strip()
                if area and len(area) > 2:
                    slots["area"] = self._normalize_area(area)
        
        # Pattern 3: "I'm in [location]", "I am in [location]"
        if not slots.get("area"):
            location_match = re.search(
                r'\b(?:i\'m|i\s+am)\s+(?:in|at|near)\s+([a-zA-Z]+(?:\s+[a-zA-Z]+)*)',
                transcript,
                re.IGNORECASE
            )
            if location_match:
                area = location_match.group(1).strip()
                if area and len(area) > 2:
                    slots["area"] = self._normalize_area(area)

        # Schedule parsing happens at detection level with timezone awareness
        return slots

    @staticmethod
    def _normalize_area(area: str) -> str:
        """Normalize user-provided area/location text.

        - Strips leading/trailing whitespace
        - Removes trailing punctuation like periods/commas/exclamation
        - Collapses multiple inner spaces
        """
        # Trim whitespace
        cleaned = area.strip()
        # Remove trailing punctuation
        cleaned = re.sub(r"[\s\.,!?:;]+$", "", cleaned)
        # Collapse multiple spaces
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned

    @staticmethod
    def _resolve_us_timezone(session_state: dict[str, Any] | None, transcript: str) -> str:
        """Resolve a US timezone from area context or transcript; default to Eastern.

        This covers common cities from our seed roster and typical demo flows.
        """
        default_tz = "America/New_York"
        city_map = {
            "austin": "America/Chicago",
            "san antonio": "America/Chicago",
            "boston": "America/New_York",
            "new york": "America/New_York",
            "miami": "America/New_York",
            "chicago": "America/Chicago",
            "denver": "America/Denver",
            "phoenix": "America/Phoenix",
            "seattle": "America/Los_Angeles",
            "los angeles": "America/Los_Angeles",
        }
        area = None
        if session_state:
            area = (session_state.get("slots", {}) or {}).get("area")
        if not area:
            m = re.search(r"\b(?:in|near|around)\s+([a-zA-Z]+(?:\s+[a-zA-Z]+)*)", transcript, re.IGNORECASE)
            if m:
                area = m.group(1)
        if area:
            key = str(area).strip().lower()
            if key in city_map:
                return city_map[key]
        return default_tz

    def _extract_schedule_slot(self, transcript: str, session_state: dict[str, Any] | None = None) -> dict[str, Any]:
        """Attempt to normalize schedule information from transcript text."""

        if not self._contains_schedule_hint(transcript):
            return {}

        # Collect all matches and prefer the most informative one (with explicit time)
        tz_key = self._resolve_us_timezone(session_state, transcript)
        matches = search_dates(
            transcript,
            settings={
                "PREFER_DATES_FROM": "future",
                "RETURN_AS_TIMEZONE_AWARE": True,
                "TIMEZONE": tz_key,
            },
        ) or []

        def _has_explicit_time(phrase: str) -> bool:
            # Detect explicit clock times like 10am, 7:30 pm, 14:00
            return bool(
                re.search(r"\b\d{1,2}(:\d{2})?\s*(am|pm)\b", phrase, re.IGNORECASE)
                or re.search(r"\b\d{1,2}:\d{2}\b", phrase)
            )

        best_phrase = None
        best_dt = None
        # Score matches: explicit time > part-of-day > others; tie-break by longer phrase
        best_score = -1
        for phrase, dt in matches:
            score = 0
            lowered = phrase.lower()
            if _has_explicit_time(phrase):
                score += 2
            if any(k in lowered for k in ["morning", "afternoon", "evening", "tonight"]):
                score += 1
            # Prefer longer, more specific phrases
            score += min(len(phrase) // 10, 2)
            if score > best_score:
                best_score = score
                best_phrase = phrase
                best_dt = dt

        if best_dt is not None:
            matched_phrase, parsed_dt = best_phrase, best_dt
        else:
            parsed_dt = dateparser.parse(
                transcript,
                settings={
                    "PREFER_DATES_FROM": "future",
                    "RETURN_AS_TIMEZONE_AWARE": True,
                    "TIMEZONE": tz_key,
                },
            )
            if parsed_dt is None:
                return {}
            matched_phrase = transcript.strip()

        # Filter out low-signal matches like single words ('on') with no date/time semantics
        phrase = matched_phrase.strip()
        informative = (
            bool(re.search(r"\d", phrase)) or
            any(token in phrase.lower() for token in [
                "today", "tomorrow", "tonight", "morning", "afternoon", "evening",
                "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
                "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"
            ])
        )
        if not informative:
            return {}

        # If the transcript contains an explicit clock time (e.g., 10am, 7:30 pm, 14:00),
        # force the time component to match that token to avoid inheriting current minutes.
        explicit_time_match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", transcript, re.IGNORECASE)
        explicit_24h_match = re.search(r"\b(\d{1,2}):(\d{2})\b", transcript)

        adjusted_dt = parsed_dt
        if explicit_time_match:
            hour = int(explicit_time_match.group(1))
            minute = int(explicit_time_match.group(2) or 0)
            meridiem = explicit_time_match.group(3).lower()
            if meridiem == "pm" and hour != 12:
                hour += 12
            if meridiem == "am" and hour == 12:
                hour = 0
            adjusted_dt = parsed_dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
        elif explicit_24h_match:
            hour = int(explicit_24h_match.group(1))
            minute = int(explicit_24h_match.group(2))
            adjusted_dt = parsed_dt.replace(hour=hour, minute=minute, second=0, microsecond=0)

        # Localize to resolved US timezone for conversational correctness
        try:
            tz = ZoneInfo(tz_key)
            localized = adjusted_dt.astimezone(tz)
        except Exception:
            localized = adjusted_dt

        return {
            "scheduled_phrase": phrase,
            "scheduled_start_iso": localized.isoformat(),
            "scheduled_date": localized.strftime("%Y-%m-%d"),
            "scheduled_time": localized.strftime("%H:%M"),
        }

    @staticmethod
    def _is_greeting(transcript: str) -> bool:
        """Check if transcript is a greeting.
        
        Args:
            transcript: User transcript text
            
        Returns:
            True if transcript is a greeting
        """
        transcript_lower = transcript.lower().strip()
        
        # Remove punctuation for matching
        cleaned = re.sub(r'[^\w\s]', '', transcript_lower)
        
        # Common greetings
        greetings = {
            "hi", "hello", "hey", "hiya", "howdy",
            "good morning", "good afternoon", "good evening",
            "morning", "afternoon", "evening",
            "greetings", "whats up", "sup", "yo",
            "hi there", "hello there", "hey there",
        }
        
        # Check exact match or starts with greeting
        if cleaned in greetings:
            return True
        
        # Check if starts with greeting (e.g., "hi how are you")
        for greeting in greetings:
            if cleaned.startswith(greeting + " ") or cleaned.startswith(greeting):
                return True
        
        return False

    @staticmethod
    def _contains_schedule_hint(transcript: str) -> bool:
        """Simple heuristic to determine if schedule details might be included."""

        lowered = transcript.lower()
        keywords = (
            "today",
            "tomorrow",
            "next",
            "morning",
            "afternoon",
            "evening",
            "tonight",
            " this ",
            " on ",
            " at ",
        )
        if any(keyword in lowered for keyword in keywords):
            return True

        # Times like 5pm, 7:30 am, 14:00, 9
        digit_time_pattern = re.compile(r"\b\d{1,2}(:\d{2})?\s*(am|pm)\b|\b\d{1,2}:\d{2}\b", re.IGNORECASE)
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
            # Hold stage removed; treat hold intents as confirmation flow
            if not slots.get("contractor_id"):
                missing.append("contractor_id")
        
        elif intent == "confirmation":
            # For booking confirmation we require a contractor, specialization, and a start time
            if not slots.get("contractor_id"):
                missing.append("contractor_id")
            if not (slots.get("specialization_id") or slots.get("specialization")):
                missing.append("specialization_id")
            if not slots.get("scheduled_start_iso"):
                missing.append("scheduled_start_iso")
        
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
            # Booking time questions (use natural phrasing, not field names)
            "scheduled_start_iso": "What day and time should I schedule the work?",
            "scheduled_phrase": "When would you like the work to start?",
        }
        
        # Return question for first missing slot
        first_missing = missing_slots[0]
        return questions.get(first_missing, f"Could you provide {first_missing}?")
