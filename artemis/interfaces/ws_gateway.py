# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""FastAPI WebSocket gateway for Artemis Mobile Mode.

Serves as the single entry-point for phone ↔ cloud communication.
Each connected phone gets its own ``MobileSession`` which wires up a
``WebSocketDeviceDriver`` and runs the Artemis agent graph when the
user issues a voice/text command.

Usage (local dev):
  uvicorn artemis.interfaces.ws_gateway:app --host 0.0.0.0 --port 8000

Usage (Docker):
  CMD ["uvicorn", "artemis.interfaces.ws_gateway:app", "--host", "0.0.0.0", "--port", "8000"]
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import traceback
import uuid
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from artemis.interfaces.web_dashboard import DASHBOARD_HTML
from artemis.utils.logger import get_logger

load_dotenv()
os.environ["ARTEMIS_MOBILE_MODE"] = "1"
logger = get_logger(__name__)

# ────────────────────────────────────────────────────────────────────────────
# Live Web Dashboard State & Broadcast
# ────────────────────────────────────────────────────────────────────────────

_dashboard_clients: set[WebSocket] = set()
_latest_dashboard_state: dict[str, Any] = {
    "device": None,
    "status": "idle",
    "status_message": "Awaiting user voice prompt from mobile floating orb or web controller...",
    "screenshot": None,
    "plan": "No active plan generated yet.",
}


async def broadcast_dashboard(msg: dict[str, Any]) -> None:
    """Broadcast an event payload to all connected Web Dashboard clients."""
    if not _dashboard_clients:
        return
    raw = json.dumps(msg)
    dead = set()
    for ws in list(_dashboard_clients):
        try:
            await ws.send_text(raw)
        except Exception:
            dead.add(ws)
    _dashboard_clients.difference_update(dead)

# ────────────────────────────────────────────────────────────────────────────
# FastAPI application
# ────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="AutoMobius Mobile Gateway",
    description="WebSocket gateway for AutoMobius Cloud ↔ Mobile communication",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ────────────────────────────────────────────────────────────────────────────
# Contextual Voice Speech Generator (Natural responses across all task types)
# ────────────────────────────────────────────────────────────────────────────


def generate_contextual_speech(
    goal: str,
    entities: list[Any] | None = None,
    app_name: str | None = None,
    screen_type: str | None = None,
) -> tuple[str, str]:
    """Generates a natural, conversational voice response and status message tailored
    to the user's specific query and task outcome, replacing generic 'Task is done.'
    """
    clean_goal = (goal or "").strip()
    lower_goal = clean_goal.lower()

    # Extract target subject from user query
    subject = clean_goal
    subject = re.sub(
        r"^(i want to|can you|please|kindly|could you|help me|go to|open up|open)\s+",
        "",
        subject,
        flags=re.IGNORECASE,
    )
    action_match = re.match(
        r"^(buy|order|purchase|search for|search|find|look for|show me|get|play|check|turn on|turn off|switch on|switch off)\s+(a\s+|an\s+|the\s+)?",
        subject,
        flags=re.IGNORECASE,
    )
    store = None
    if action_match:
        subject = subject[action_match.end():].strip()

    store_match = re.search(
        r"\s+(from|on|in|at)\s+(amazon|daraz|booking\.com|booking|airbnb|agoda|skyscanner|expedia|bookme|youtube|spotify|priceoye|chrome|google|netflix|foodpanda|kfc|mcdonalds|subway|dominos|cheezious|whatsapp|play store)\b.*$",
        subject,
        flags=re.IGNORECASE,
    )
    if store_match:
        store = store_match.group(2).capitalize()
        subject = subject[:store_match.start()].strip()

    if not subject and entities:
        first_ent = entities[0]
        if isinstance(first_ent, str) and len(first_ent.strip()) > 2:
            subject = first_ent.strip()
        elif hasattr(first_ent, "name") and len(str(first_ent.name).strip()) > 2:
            subject = str(first_ent.name).strip()

    subject = subject.strip(" .,'\"")
    store_phrase = f" on {store}" if store else ""

    # Priority 0: Handle Cart & Checkout screens directly
    if screen_type == "cart" or any(c in lower_goal for c in ["cart", "view cart", "shopping bag"]):
        if entities and len(entities) > 1:
            speak_msg = f"Here is your cart with multiple items on your screen. Which one do you want to proceed with or buy now? Tell me which one, or say proceed to checkout."
            status_msg = f"Cart displayed with {len(entities)} items."
        elif entities and len(entities) == 1:
            item_name = getattr(entities[0], "name", str(entities[0]))
            speak_msg = f"Here is {item_name} in your cart on your screen. Which one do you want to buy now, or should I proceed to checkout?"
            status_msg = f"Cart displayed for {item_name}."
        else:
            speak_msg = "Here is your cart on your screen. Which item do you want to proceed with or buy now? Tell me which one, or say proceed to checkout."
            status_msg = "Cart displayed on screen."
        return speak_msg, status_msg

    if screen_type == "checkout":
        if subject:
            speak_msg = f"Here is the checkout screen for {subject}{store_phrase}. Please review your delivery address and details, and tell me to place order or tap place order on your screen."
            status_msg = f"Checkout screen displayed for {subject}."
        else:
            speak_msg = "Here is the checkout screen. Please review your delivery address and details, and tell me to place order or tap place order on your screen."
            status_msg = "Checkout screen displayed."
        return speak_msg, status_msg

    # [PREVIOUS TASK DOMAIN DETECTION & SPEECH - KEPT AS COMMENTED REFERENCE]:
    # is_shopping = any(
    #     k in lower_goal
    #     for k in ["buy", "order", "purchase", "shop", "shopping", "cart", "store", "price"]
    # ) or bool(re.search(r"\b(buy|order|purchase|shop)\b", lower_goal))
    # is_search = any(k in lower_goal for k in ["search", "find", "look for", "show me", "browse", "catalog"])
    # is_media = any(k in lower_goal for k in ["play", "watch", "listen", "song", "video", "track"])
    # is_toggle = any(
    #     k in lower_goal
    #     for k in ["turn on", "turn off", "switch on", "switch off", "toggle", "enable", "disable"]
    # )
    # is_info = any(
    #     lower_goal.startswith(q)
    #     for q in ["which are", "what is", "what are", "who is", "where is", "how to", "tell me"]
    # ) or any(k in lower_goal for k in ["list of", "top 5", "top 10"])
    # if is_shopping:
    #     if any(spec in lower_goal for spec in ["add to cart", "cart"]):
    #         speak_msg = f"{subject} has been added to your cart." if subject else "Added to cart."
    #         status_msg = f"{subject} added to cart."
    #     elif any(spec in lower_goal for spec in ["buy now", "checkout", "proceed"]):
    #         speak_msg = f"Proceeded to checkout for {subject}{store_phrase}." if subject else "Proceeded to checkout."
    #         status_msg = "Proceeded to checkout."
    #     else:
    #         if subject:
    #             speak_msg = f"Here are the options for {subject}{store_phrase} on your screen. Which specific one do you want or need? Tell me which one to add to cart or buy now."
    #             status_msg = f"Found {subject}{store_phrase}. Options displayed."
    #         else:
    #             speak_msg = "Here are the options on your screen. Which specific one do you want or need? Tell me which one to add to cart or buy now."
    #             status_msg = "Search complete. Options displayed on screen."

    # Worldwide Domain Detection (Travel/Booking, Food, Messaging, Media, Utilities, Info, E-Commerce)
    is_travel_or_booking = any(
        k in lower_goal
        for k in [
            "hotel", "hotels", "room", "rooms", "stay", "stays", "resort", "hostel",
            "flight", "flights", "airline", "ticket", "tickets", "reservation", "reservations",
            "booking.com", "booking", "airbnb", "agoda", "skyscanner", "expedia", "bookme"
        ]
    ) or bool(re.search(r'\b(book|reserve)\b.*\b(hotel|room|stay|flight|ticket|trip|tour)\b', lower_goal))

    is_food_delivery = (
        not is_travel_or_booking
        and (
            any(k in lower_goal for k in ["foodpanda", "kfc", "mcdonald", "dominos", "pizza hut", "subway", "cheezious", "hardees", "burger", "pizza", "biryani", "food delivery", "restaurant"])
            or bool(re.search(r'\b(order|deliver)\b.*\b(food|meal|lunch|dinner|breakfast|burger|pizza|biryani)\b', lower_goal))
        )
    )

    is_messaging = any(
        k in lower_goal
        for k in ["whatsapp", "telegram", "sms", "message", "chat", "email", "gmail"]
    ) or bool(re.search(r'\b(send message|message to|chat with|text)\b', lower_goal))

    is_media = any(k in lower_goal for k in ["play", "watch", "listen", "song", "video", "track", "youtube", "spotify", "netflix"])
    
    is_toggle = any(
        k in lower_goal
        for k in ["turn on", "turn off", "switch on", "switch off", "toggle", "enable", "disable"]
    )
    
    is_utility = (
        not is_toggle
        and (
            any(k in lower_goal for k in ["battery", "alarm", "timer", "stopwatch", "calculator", "settings", "flashlight", "torch"])
            or bool(re.search(r'\b(check|set)\b.*\b(battery|alarm|timer|time|date)\b', lower_goal))
        )
    )
    
    is_info = (
        not is_travel_or_booking
        and not is_food_delivery
        and not is_messaging
        and not is_media
        and (
            any(lower_goal.startswith(q) for q in ["which are", "what is", "what are", "who is", "where is", "how to", "tell me"])
            or any(k in lower_goal for k in ["list of", "top 5", "top 10", "admission", "university", "weather", "news", "wikipedia"])
        )
    )

    # Strictly only e-commerce product shopping when NOT other domains
    is_shopping = (
        not is_travel_or_booking
        and not is_food_delivery
        and not is_messaging
        and not is_media
        and not is_toggle
        and not is_utility
        and not is_info
        and (
            any(k in lower_goal for k in ["buy", "purchase", "shop", "shopping", "cart", "price"])
            or any(k in lower_goal for k in ["daraz", "amazon", "aliexpress", "priceoye", "nike", "edenrobe"])
            or bool(re.search(r"\b(buy|purchase|shop)\b", lower_goal))
        )
    )

    is_search = (
        not is_travel_or_booking
        and not is_food_delivery
        and not is_messaging
        and not is_media
        and not is_shopping
        and any(k in lower_goal for k in ["search", "find", "look for", "show me", "browse", "catalog"])
    )

    store_phrase = f" on {store}" if store else ""

    if is_travel_or_booking:
        hotel_subj = subject or "hotel"
        speak_msg = f"Here are the available {hotel_subj} options{store_phrase} on your screen. Which one would you like to select or view?"
        status_msg = f"Available {hotel_subj} options displayed{store_phrase}."

    elif is_food_delivery:
        food_subj = subject or "food"
        speak_msg = f"Here are the menu options for {food_subj}{store_phrase} on your screen. Which meal or item would you like to order?"
        status_msg = f"Menu options displayed for {food_subj}."

    elif is_messaging:
        target_contact = subject or "recipient"
        speak_msg = f"I've completed your message request for {target_contact}."
        status_msg = f"Message sent to {target_contact}."

    elif is_media:
        app_phrase = f" on {store or app_name or 'the app'}" if (store or app_name) else ""
        speak_msg = f"Now playing {subject}{app_phrase}." if subject else "Now playing on your screen."
        status_msg = f"Playing {subject}." if subject else "Media playback started."

    elif is_toggle:
        state_str = "on" if any(w in lower_goal for w in ["turn on", "switch on", "enable"]) else "off"
        target_name = subject.capitalize() if subject else "Feature"
        speak_msg = f"{target_name} has been turned {state_str}."
        status_msg = f"{target_name} turned {state_str}."

    elif is_utility:
        util_subj = subject.capitalize() if subject else "Requested utility"
        speak_msg = f"Here is the {subject or 'information'} on your screen."
        status_msg = f"{util_subj} displayed on screen."

    elif is_info:
        info_subj = re.sub(r"^(which are|what is|what are|who is|where is|tell me)\s+(the\s+)?", "", clean_goal, flags=re.I)
        info_subj = re.sub(r"\.\s*(i need|please|give me).*$", "", info_subj, flags=re.I).strip(" ?.")
        speak_msg = f"Here is the requested information for {info_subj} on your screen." if info_subj else "Here is the requested information on your screen."
        status_msg = f"Information displayed for: {info_subj}" if info_subj else "Information displayed."

    elif is_shopping:
        if any(spec in lower_goal for spec in ["add to cart", "cart"]):
            speak_msg = f"{subject} has been added to your cart." if subject else "Added to cart."
            status_msg = f"{subject} added to cart."
        elif any(spec in lower_goal for spec in ["buy now", "checkout", "proceed"]):
            speak_msg = f"Proceeded to checkout for {subject}{store_phrase}." if subject else "Proceeded to checkout."
            status_msg = "Proceeded to checkout."
        else:
            if subject:
                speak_msg = f"Here are the options for {subject}{store_phrase} on your screen. Which specific item would you like to select or view?"
                status_msg = f"Found {subject}{store_phrase}. Options displayed."
            else:
                speak_msg = "Here are the options on your screen. Which specific item would you like to select or view?"
                status_msg = "Search complete. Options displayed on screen."

    elif is_search:
        if subject:
            speak_msg = f"Here are the search results for {subject}{store_phrase} on your screen. Which result would you like to select or open?"
            status_msg = f"Search results for {subject} displayed."
        else:
            speak_msg = "Here are the results on your screen. Which result would you like to select?"
            status_msg = "Search results displayed."

    else:
        if subject:
            speak_msg = f"I've completed your request for {subject}."
            status_msg = f"Completed: {subject}"
        else:
            speak_msg = "I've completed your request."
            status_msg = "Task completed!"

    return speak_msg, status_msg


# ────────────────────────────────────────────────────────────────────────────
# Mobile session — one per connected phone
# ────────────────────────────────────────────────────────────────────────────


class MobileSession:
    """Manages the lifecycle of a single phone connection.

    Wires up the ``WebSocketDeviceDriver``, ``ArtemisContext``, and the
    Artemis agent graph for each connected device.
    """

    def __init__(self, websocket: WebSocket):
        self.websocket = websocket
        self.session_id = uuid.uuid4().hex[:16]
        self.device_id: str = f"mobile-{self.session_id}"
        self.width: int = 1080
        self.height: int = 2400
        self.os_version: str | None = None
        self.model: str | None = None
        self.registered: bool = False

        # Map request_id → Future for pending commands sent to the phone
        self.pending_futures: dict[str, asyncio.Future[dict[str, Any]]] = {}

        # Driver and context are created after registration
        self._driver: Any = None
        self._context: Any = None
        self._running_task: asyncio.Task | None = None

        # Multi-turn conversational memory
        from artemis.memory.conversation_memory import ConversationMemory
        self.conversation_memory = ConversationMemory(session_id=self.session_id)

    # ── WebSocket send helper ─────────────────────────────────────────────

    async def ws_send(self, data: str) -> None:
        """Send a raw JSON string to the connected phone."""
        await self.websocket.send_text(data)

    # ── Registration ──────────────────────────────────────────────────────

    def register_device(self, data: dict[str, Any]) -> None:
        """Process the ``register`` message from the phone."""
        self.device_id = data.get("device_id", self.device_id)
        self.width = data.get("width", self.width)
        self.height = data.get("height", self.height)
        self.os_version = data.get("os_version")
        self.model = data.get("model")
        self.registered = True
        logger.info(
            f"📱 Device registered: id={self.device_id} "
            f"resolution={self.width}x{self.height} "
            f"model={self.model} os={self.os_version}"
        )
        device_dict = {
            "device_id": self.device_id,
            "model": self.model or "Android Device",
            "os_version": self.os_version or "13",
            "width": self.width,
            "height": self.height,
            "session_id": self.session_id,
        }
        _latest_dashboard_state["device"] = device_dict
        asyncio.create_task(
            broadcast_dashboard({"type": "device_update", "device": device_dict})
        )

    # ── Driver & context bootstrap ────────────────────────────────────────

    def _ensure_driver(self) -> None:
        """Lazily create the WebSocket driver and context."""
        if self._driver is not None:
            return

        from artemis.drivers.websocket.ws_driver import WebSocketDeviceDriver

        self._driver = WebSocketDeviceDriver(
            device_id=self.device_id,
            ws_send=self.ws_send,
            pending_futures=self.pending_futures,
            width=self.width,
            height=self.height,
        )

    def _ensure_context(self) -> Any:
        """Lazily build the ``ArtemisContext`` for this session."""
        if self._context is not None:
            return self._context

        self._ensure_driver()

        from artemis.context import ArtemisContext, DeviceContext, DevicePlatform, ExecutionSetup

        device_ctx = DeviceContext(
            host_platform="LINUX",  # Container / server platform
            mobile_platform=DevicePlatform.ANDROID,
            device_id=self.device_id,
            device_width=self.width,
            device_height=self.height,
        )

        self._context = ArtemisContext(
            device=device_ctx,
            ws_connection=self.websocket,
            execution_setup=ExecutionSetup(
                # Disable video tools and heavy verification loops for instant mobile mode
                video_recording_tools_enabled=False,
                disable_checker=True,
                disable_final_check=True,
                disable_midway_checks=True,
                disable_planner_validation=True,
            ),
        )
        from artemis.data_engine.engine import DataEngine
        self._context.data_engine = DataEngine(ctx=self._context)

        # Attach the driver so the factory can find it
        setattr(self._context, "_active_driver", self._driver)
        setattr(self._context, "_ws_pending_futures", self.pending_futures)

        return self._context

    # ── Agent task execution ──────────────────────────────────────────────

    async def run_agent_task(self, goal: str) -> dict[str, Any]:
        """Feed a user goal into the Artemis agent graph and return the result."""
        ctx = self._ensure_context()

        # Reset cancellation flag on the active driver so all commands flow through
        if self._driver:
            self._driver.reset_cancellation()

        # Step 1: Record user turn in multi-turn conversation memory
        self.conversation_memory.add_user_turn(goal)

        # Ensure LLM config is loaded
        if ctx.llm_config is None:
            from artemis.config.llm import parse_llm_config
            ctx.llm_config = parse_llm_config()

        # Load agent config if not present
        if ctx.agent_config is None:
            from artemis.sdk.builders.agent_config_builder import get_default_agent_config
            ctx.agent_config = get_default_agent_config()

        # Step 2 & 3: Classify Intent & Enrich Goal with Multi-Turn Context
        intent_value = "NEW_TASK"
        enriched_goal = goal
        try:
            from artemis.memory.intent_classifier import IntentClassifier, TaskIntent
            from artemis.memory.goal_enricher import GoalEnricher

            classifier = IntentClassifier(ctx=ctx)
            intent = await classifier.classify(goal, self.conversation_memory)
            intent_value = intent.value

            # If this is a completely new task, reset working memory to prevent cross-task context leakage!
            if intent == TaskIntent.NEW_TASK:
                logger.info("🧹 NEW_TASK detected: Resetting working memory to prevent cross-task context leakage.")
                self.conversation_memory.reset_working_memory()

            enricher = GoalEnricher()
            enriched_goal = enricher.enrich(goal, intent, self.conversation_memory)
            logger.info(
                f"🧠 Multi-turn Memory: Turn #{self.conversation_memory.turn_count} | "
                f"Intent: {intent_value} | Enriched Goal length: {len(enriched_goal)}"
            )
        except Exception as memory_err:
            logger.warning(f"Multi-turn memory enrichment error: {memory_err}; continuing with raw goal")
            enriched_goal = goal

        # Pre-flight check: If previous turn was a barrier OR user is saying "continue", "done", "proceed", etc.
        is_resume_prompt = any(
            k in goal.lower() for k in [
                "continue", "done", "proceed", "next", "ho gaya", "kar liya", "logged in",
                "signed in", "aage", "chalo", "submit", "enter kiya", "add kar diya", "fill kar diya",
                "i added", "added details", "details added", "added my details", "maine add kar diya",
                "maine fill kar diya", "add kr diya", "fill kr diya", "details add kr", "place order",
                "ab continue karo", "ab aage chalo"
            ]
        )
        has_active_barrier = bool(self.conversation_memory.working_memory.barrier_type)

        # Check if user is issuing an explicit action command (e.g. "send code", "click X", "tap X", "pay now")
        is_action_command = any(
            cmd in goal.lower() for cmd in [
                "send code", "click", "tap", "press", "select", "type", "open", "search",
                "pay now", "pay", "place order", "confirm order", "buy now", "order now"
            ]
        )
        is_clarification_response = self.conversation_memory.working_memory.barrier_type == "CLARIFICATION"
        if is_clarification_response:
            logger.info(f"💬 Received clarification response from user: '{goal}'. Clearing barrier and executing.")
            self.conversation_memory.working_memory.barrier_type = None

        if (is_action_command or is_resume_prompt) and has_active_barrier:
            logger.info(f"⚡ User issued resume/action command '{goal}' while barrier was active. Clearing barrier to execute.")
            self.conversation_memory.working_memory.barrier_type = None
            self.conversation_memory.working_memory.barrier_reason = None
            self.conversation_memory.working_memory.missing_fields = []
            has_active_barrier = False

        if has_active_barrier and not is_action_command and not is_clarification_response and not is_resume_prompt and self._driver:
            try:
                from artemis.memory.entity_extractor import ScreenEntityExtractor
                extractor = ScreenEntityExtractor()
                pre_check = await extractor.extract_from_screen(self._driver, ctx)

                # Case 1: Barrier is STILL present on screen
                if pre_check.barrier_detected:
                    self.conversation_memory.update_screen_entities(
                        entities=pre_check.entities,
                        app_name=pre_check.current_app,
                        screen_type=pre_check.current_screen,
                        search_query=pre_check.search_query,
                        barrier_type=pre_check.barrier_detected,
                        barrier_reason=pre_check.barrier_reason,
                        missing_fields=pre_check.missing_fields,
                    )
                    missing_str = " and ".join(pre_check.missing_fields) if pre_check.missing_fields else ""
                    if missing_str:
                        status_msg = f"Missing details: {missing_str}. Please fill them manually on your screen, then say continue."
                        speak_msg = f"Please fill the missing information: {missing_str} on your screen, then tell me to continue."
                    else:
                        status_msg = pre_check.barrier_reason or f"User action required: {pre_check.barrier_detected} is displayed on screen."
                        speak_msg = pre_check.barrier_speak or f"Please complete the action on your phone screen, and tell me to continue when done."

                    logger.info(
                        f"🚫 Pre-flight check: Barrier '{pre_check.barrier_detected}' still active on screen (missing: {pre_check.missing_fields})"
                    )
                    await self._send_status("user_action_required", status_msg)
                    await self._send_speak(speak_msg)
                    return {
                        "status": "user_action_required",
                        "barrier": pre_check.barrier_detected,
                        "missing_fields": pre_check.missing_fields,
                        "message": status_msg,
                    }

                # Case 2: Barrier is RESOLVED!
                else:
                    logger.info("✅ Pre-flight check: Barrier has been resolved by user! Resuming task execution.")
                    self.conversation_memory.working_memory.barrier_type = None
                    self.conversation_memory.working_memory.barrier_reason = None
                    self.conversation_memory.working_memory.missing_fields = []
            except Exception as pre_err:
                logger.warning(f"Pre-flight barrier check skipped due to error: {pre_err}")

        # Notify phone that we're thinking
        await self._send_status("thinking", f"Processing: {goal[:80]}...")

        try:
            from artemis.config import settings
            from artemis.graph.graph import get_graph
            from artemis.graph.state import State

            # Start session in DataEngine for traces and notes
            if getattr(ctx, "data_engine", None):
                if getattr(ctx.data_engine, "current_session_id", None):
                    try:
                        ctx.data_engine.end_session()
                    except Exception:
                        pass
                ctx.data_engine.start_session(
                    goal=enriched_goal,
                    device_info={
                        "device_id": self.device_id,
                        "model": self.model,
                        "os_version": self.os_version,
                        "width": self.width,
                        "height": self.height,
                    },
                )

            # Reset task and session memory so previous tasks don't leak into new runs
            ctx.transcript_ledger = None
            ctx.step_memory = None
            ctx.pending_checkpoints = []
            ctx.checkpoint_tasks = {}
            ctx.checkpoint_attempt_seq = {}
            ctx.checkpoint_repairs = {}
            ctx.assert_halt = False
            ctx.final_check_attempts = 0
            ctx.last_validated_plan = None
            ctx.pending_validated_plan = None
            ctx.guidance_unprotected_checks = set()
            ctx.guidance_retired_checks = set()
            ctx.background_tasks = []
            ctx.background_jobs = {}
            ctx.goal = enriched_goal
            ctx.task_goal = enriched_goal

            initial_state = State.initial(enriched_goal)
            result_state = None

            logger.info(f"🚀 [ws_gateway] Executing task '{goal[:60]}' via LangGraph Pro...")
            graph = await get_graph(ctx)
            async for event in graph.astream(
                    initial_state.model_dump(),
                    config={"recursion_limit": 500},
                ):
                    # Check if this task was cancelled
                    curr_task = asyncio.current_task()
                    if curr_task is not None and curr_task.cancelled():
                        logger.info("Graph stream aborted due to task cancellation")
                        break

                    # Each event is a dict keyed by node name
                    for node_name, state_update in event.items():
                        if curr_task is not None and curr_task.cancelled():
                            break
                        result_state = state_update
                        # Send progress to phone
                        await self._send_status(
                            "acting", f"Step: {node_name}"
                        )
                        # Sync plan note if updated
                        if getattr(ctx, "data_engine", None) and getattr(ctx.data_engine, "base_dir", None):
                            try:
                                from artemis.utils.notes import get_note_file_path
                                plan_file = get_note_file_path(ctx.data_engine.base_dir, "task_plan")
                                if plan_file.exists():
                                    plan_text = plan_file.read_text(encoding="utf-8")
                                    if plan_text and plan_text != _latest_dashboard_state.get("plan"):
                                        _latest_dashboard_state["plan"] = plan_text
                                        await broadcast_dashboard({"type": "plan_update", "plan": plan_text})
                            except Exception:
                                pass

            # Capture final screen snapshot so the live mirror always reflects the completed screen
            try:
                if self._driver:
                    final_screen = await self._driver.get_screen_data(skip_settling=True)
                    if final_screen:
                        screenshot_b64 = getattr(final_screen, "screenshot_base64", None) or getattr(final_screen, "base64", None)
                        if screenshot_b64:
                            _latest_dashboard_state["screenshot"] = screenshot_b64
                            await broadcast_dashboard(
                                {"type": "screen_update", "screenshot": screenshot_b64}
                            )
            except Exception as e:
                logger.debug(f"Final screen sync skipped: {e}")

            # Step 4: Extract and cache visible screen entities & detect user barriers (Sign-in, Captcha, OTP, Password)
            barrier_detected = None
            barrier_reason = None
            barrier_speak = None
            missing_fields = []
            try:
                if self._driver:
                    from artemis.memory.entity_extractor import ScreenEntityExtractor
                    extractor = ScreenEntityExtractor()
                    extraction = await extractor.extract_from_screen(self._driver, ctx)
                    barrier_detected = extraction.barrier_detected
                    barrier_reason = extraction.barrier_reason
                    barrier_speak = extraction.barrier_speak
                    missing_fields = extraction.missing_fields

                    self.conversation_memory.update_screen_entities(
                        entities=extraction.entities,
                        app_name=extraction.current_app,
                        screen_type=extraction.current_screen,
                        search_query=extraction.search_query,
                        barrier_type=barrier_detected,
                        barrier_reason=barrier_reason,
                        missing_fields=missing_fields,
                    )
                    self.conversation_memory.add_assistant_turn(
                        f"Completed task: {goal}" if not barrier_detected else f"Paused for user action: {barrier_reason}",
                        screen_state={
                            "app": extraction.current_app,
                            "screen": extraction.current_screen,
                            "entities_count": len(extraction.entities),
                            "barrier": barrier_detected,
                            "missing_fields": missing_fields,
                        },
                        intent=intent_value,
                    )
                    logger.info(
                        f"🧠 Multi-turn Memory: Extracted {len(extraction.entities)} entities from "
                        f"app='{extraction.current_app}', screen='{extraction.current_screen}', barrier='{barrier_detected}', missing_fields={missing_fields}"
                    )
            except Exception as extract_err:
                logger.warning(f"Post-execution entity extraction failed: {extract_err}")
                self.conversation_memory.add_assistant_turn(f"Completed task: {goal}", intent=intent_value)

            # Extract final result
            outcome = {}
            if result_state and isinstance(result_state, dict):
                outcome = result_state.get("run_outcome") or {}

            # Step 5: Check if any step in task_plan was completed, BLOCKED, or requested CLARIFICATION
            all_subgoals_completed = False
            task_blocked_reason = None
            task_clarification_reason = None
            task_user_action_reason = None
            task_app_required_reason = None
            if getattr(ctx, "data_engine", None) and getattr(ctx.data_engine, "base_dir", None):
                try:
                    from artemis.utils.notes import get_note_file_path
                    plan_file = get_note_file_path(ctx.data_engine.base_dir, "task_plan")
                    if plan_file.exists():
                        plan_content = plan_file.read_text(encoding="utf-8")
                        lines = [l.strip() for l in plan_content.splitlines() if l.strip()]
                        subgoals = [l for l in lines if l.startswith(("- [ ]", "- [x]", "- [!]"))]
                        if subgoals and all(l.startswith("- [x]") for l in subgoals):
                            all_subgoals_completed = True

                        for clean_line in lines:
                            if "USER ACTION REQUIRED:" in clean_line:
                                task_user_action_reason = clean_line.split("USER ACTION REQUIRED:", 1)[1].strip()
                                break
                            elif "APP REQUIRED:" in clean_line:
                                task_app_required_reason = clean_line.split("APP REQUIRED:", 1)[1].strip()
                                break
                            elif "CLARIFICATION NEEDED:" in clean_line:
                                task_clarification_reason = clean_line.split("CLARIFICATION NEEDED:", 1)[1].strip()
                                break
                            elif "MISSING INFO:" in clean_line:
                                task_clarification_reason = clean_line.split("MISSING INFO:", 1)[1].strip()
                                break
                            elif "BLOCKED:" in clean_line:
                                task_blocked_reason = clean_line.split("BLOCKED:", 1)[1].strip()
                                break
                            elif clean_line.startswith(("- [x]", "- [ ]", "- [!]")) and any(
                                phrase in clean_line.lower()
                                for phrase in ["does not exist", "not found", "no matching contact", "no results found"]
                            ):
                                parts = clean_line.split("—", 1) if "—" in clean_line else clean_line.split(" - ", 1)
                                task_blocked_reason = parts[-1].strip() if len(parts) > 1 else clean_line.lstrip("- []x! ")
                                break
                except Exception as plan_err:
                    logger.debug(f"Error checking plan for blocked items: {plan_err}")

            # [REJECTED AGGRESSIVE BARRIER SUPPRESSION - KEPT AS COMMENTED REFERENCE]:
            # Previously:
            # if all_subgoals_completed:
            #     if barrier_detected:
            #         barrier_detected = None
            # This was REJECTED because the Operator marks all subgoals [x] specifically to pause execution
            # and hand over control when hitting real barriers (CHECKOUT_DETAILS, SIGN_IN, OTP, PAYMENT).
            # Suppressing barrier_detected caused the system to falsely declare "Task is done" on checkout forms.
            real_barriers = {
                "CHECKOUT_DETAILS", "SIGN_IN", "OTP", "PASSWORD", "CAPTCHA", "PAYMENT",
                "CLARIFICATION", "USER_ACTION_REQUIRED", "APP_REQUIRED", "PERMISSION",
                "ACCOUNT_SELECTION", "LOCATION_OR_COUNTRY"
            }
            if all_subgoals_completed and barrier_detected and barrier_detected not in real_barriers:
                logger.info(f"🛡 Post-execution barrier '{barrier_detected}' dismissed because all subgoals in task_plan are completed [x].")
                barrier_detected = None
                missing_fields = []

            # If user physical action / sensitive hardware permission is required
            if task_user_action_reason:
                status_msg = f"User action required: {task_user_action_reason}"
                speak_msg = f"Please perform this action on your phone screen: {task_user_action_reason}. Tell me when done."
                logger.info(f"✋ Task paused for user physical action: {status_msg}")
                self.conversation_memory.working_memory.barrier_type = "USER_ACTION_REQUIRED"
                self.conversation_memory.working_memory.barrier_reason = task_user_action_reason
                self.conversation_memory.working_memory.missing_fields = [task_user_action_reason]
                await self._send_status("user_action_required", status_msg)
                await self._send_speak(speak_msg)
                return {
                    "status": "user_action_required",
                    "barrier": "USER_ACTION_REQUIRED",
                    "missing_fields": [task_user_action_reason],
                    "message": status_msg,
                    "outcome": outcome,
                }

            # If native app installation is required (App-Mandatory service)
            if task_app_required_reason:
                status_msg = f"App required: {task_app_required_reason}"
                speak_msg = "This service requires the native mobile app, which is not installed. Would you like to install it from Google Play Store?"
                logger.info(f"📱 Task paused because app installation is required: {status_msg}")
                self.conversation_memory.working_memory.barrier_type = "APP_REQUIRED"
                self.conversation_memory.working_memory.barrier_reason = task_app_required_reason
                self.conversation_memory.working_memory.missing_fields = [task_app_required_reason]
                await self._send_status("user_action_required", status_msg)
                await self._send_speak(speak_msg)
                return {
                    "status": "user_action_required",
                    "barrier": "APP_REQUIRED",
                    "missing_fields": [task_app_required_reason],
                    "message": status_msg,
                    "outcome": outcome,
                }

            # If user clarification is needed (e.g. variant confirmation, multiple items, fuzzy match)
            if task_clarification_reason:
                status_msg = f"Clarification needed: {task_clarification_reason}"
                clean_subj = re.sub(
                    r"^(i want to|can you|please|kindly|could you|help me|go to|open up|open)\s+",
                    "",
                    goal or "",
                    flags=re.IGNORECASE,
                )
                clean_subj = re.sub(
                    r"^(buy|order|purchase|search for|search|find|look for|show me|get)\s+(a\s+|an\s+|the\s+)?",
                    "",
                    clean_subj,
                    flags=re.IGNORECASE,
                )
                store_m = re.search(r"\s+(from|on|in|at)\s+(amazon|daraz|booking\.com|booking|airbnb|agoda|skyscanner|priceoye|youtube|chrome|google)\b.*$", clean_subj, flags=re.IGNORECASE)
                store_lbl = f" on {store_m.group(2).capitalize()}" if store_m else ""
                if store_m:
                    clean_subj = clean_subj[:store_m.start()].strip()
                clean_subj = clean_subj.strip(" .,'\"")

                # [PREVIOUS CLARIFICATION SPEECH - KEPT AS COMMENTED REFERENCE]:
                # lower_clar = task_clarification_reason.lower()
                # if any(k in lower_clar for k in ["branch", "restaurant", "mcdonald", "kfc", "location"]):
                #     clean_speech = re.sub(r"[*_`#]", "", task_clarification_reason).strip()
                #     first_sent = clean_speech.split(".")[0].strip()
                #     speak_msg = f"{first_sent}. Which branch would you like to select?"
                # elif any(k in lower_clar for k in ["variant", "color", "radio", "option", "size"]):
                #     clean_speech = re.sub(r"[*_`#]", "", task_clarification_reason).strip()
                #     first_sent = clean_speech.split(".")[0].strip()
                #     speak_msg = f"{first_sent}. Which option would you like to choose?"
                # elif clean_subj:
                #     speak_msg = f"Here are the options for {clean_subj}{store_lbl} on your screen. Which specific one do you want or need? Tell me which one to add to cart or buy now."
                # else:
                #     clean_speech = re.sub(r"[*_`#]", "", task_clarification_reason)
                #     clean_speech = re.sub(r"\s+", " ", clean_speech).strip()
                #     first_sent = clean_speech.split(".")[0].strip()
                #     speak_msg = f"{first_sent}. Which specific one do you want or need? Tell me which one to add to cart or buy now."

                lower_clar = task_clarification_reason.lower()
                lower_goal = (goal or "").lower()
                clean_speech = re.sub(r"[*_`#]", "", task_clarification_reason).strip()
                clean_speech = re.sub(r"\s+", " ", clean_speech)
                first_sent = clean_speech.split(".")[0].strip()

                # 1. Travel, Hotel, Flight Bookings & Travel Dates
                if any(k in lower_clar or k in lower_goal for k in ["date", "dates", "check-in", "check in", "check-out", "check out", "hotel", "hotels", "flight", "booking.com", "booking"]):
                    if any(k in lower_clar for k in ["date", "check-in", "check in", "check-out", "check out"]):
                        speak_msg = f"{first_sent}. Kin dates ke liye hotel search ya booking karni hai?"
                    else:
                        speak_msg = f"{first_sent}. Which hotel or accommodation would you like to select?"
                # 2. Restaurant / Store Branch Selection
                elif any(k in lower_clar for k in ["branch", "restaurant", "mcdonald", "kfc", "location"]):
                    speak_msg = f"{first_sent}. Which branch would you like to select?"
                # 3. Product Variant, Color, Size, Options
                elif any(k in lower_clar for k in ["variant", "color", "radio", "option", "size"]):
                    speak_msg = f"{first_sent}. Which option would you like to choose?"
                # 4. Food Ordering
                elif any(k in lower_goal for k in ["food", "pizza", "burger", "meal", "kfc", "foodpanda", "cheezious"]):
                    speak_msg = f"{first_sent}. Which food item would you like to order?"
                # 5. Media & Video Streaming
                elif any(k in lower_goal for k in ["video", "song", "play", "youtube", "music", "spotify"]):
                    speak_msg = f"{first_sent}. Which video or track would you like to play?"
                # 6. E-Commerce Shopping (ONLY when user explicitly commanded to buy/order)
                elif clean_subj and any(k in lower_goal for k in ["buy", "order", "purchase"]):
                    speak_msg = f"Here are the options for {clean_subj}{store_lbl} on your screen. Which specific item would you like to select or view?"
                # 7. General Search, Info or Browsing
                elif clean_subj:
                    speak_msg = f"Here are the results for {clean_subj}{store_lbl} on your screen. Which specific option would you like to select?"
                # 8. Natural Fallback: Speak the clarification question directly
                else:
                    if "?" in clean_speech:
                        speak_msg = clean_speech
                    else:
                        speak_msg = f"{first_sent}. Which option would you like to choose?"

                logger.info(f"❓ Task paused for user clarification: {status_msg}")
                self.conversation_memory.working_memory.barrier_type = "CLARIFICATION"
                self.conversation_memory.working_memory.barrier_reason = task_clarification_reason
                self.conversation_memory.working_memory.missing_fields = [task_clarification_reason]
                await self._send_status("user_action_required", status_msg)
                await self._send_speak(speak_msg)
                return {
                    "status": "user_action_required",
                    "barrier": "CLARIFICATION",
                    "missing_fields": [task_clarification_reason],
                    "message": status_msg,
                    "outcome": outcome,
                }

            # If task was blocked (e.g. contact not found, discontinued, out of stock, variant missing)
            if task_blocked_reason:
                lower_reason = task_blocked_reason.lower()
                clean_text = task_blocked_reason
                if clean_text.lower().startswith("task stopped:"):
                    clean_text = clean_text.split(":", 1)[1].strip()

                # 1. Product Discontinued / Out of Stock / Sold Out (HIGHEST PRIORITY)
                if any(k in lower_reason for k in ["discontinued", "sold out", "out of stock"]):
                    clean_speech = re.sub(r"\(.*?\)", "", clean_text)
                    clean_speech = re.sub(r"\s+", " ", clean_speech).strip()
                    clean_speech = clean_speech.replace("'", "").replace('"', "")
                    sentences = [s.strip() for s in clean_speech.split(".") if s.strip()]
                    selected = []
                    total_len = 0
                    for s in sentences:
                        if total_len + len(s) < 180:
                            selected.append(s)
                            total_len += len(s)
                        else:
                            break
                    speak_msg = (". ".join(selected) + ".") if selected else "The item is discontinued and sold out. Please choose an alternative model."

                # 2. Specific requested variant / color not found
                elif any(k in lower_reason for k in ["variant", "color", "option", "storage", "spec"]):
                    clean_speech = re.sub(r"\(.*?\)", "", clean_text)
                    sentences = [s.strip() for s in clean_speech.split(".") if s.strip()]
                    if sentences:
                        speak_msg = sentences[0] + ". Please check the options on your screen."
                    else:
                        speak_msg = "Requested variant is not available. Please check the options on your screen."

                # 3. Item or contact not found
                elif any(k in lower_reason for k in ["not exist", "not found", "no results found", "no matching"]):
                    if any(c in lower_reason for c in ["contact", "recipient", "person", "chat"]):
                        speak_msg = "Contact not found in your list."
                    else:
                        clean_speech = re.sub(r"\(.*?\)", "", clean_text)
                        clean_speech = re.sub(r"[*_`#]", "", clean_speech).strip()
                        first_sent = clean_speech.split(".")[0].strip()
                        speak_msg = f"{first_sent}." if (first_sent and len(first_sent) > 5) else "Requested item not found on your screen."

                # 4. General blocked reason
                else:
                    clean_speech = re.sub(r"\(.*?\)", "", clean_text)
                    first_sent = clean_speech.split(".")[0].strip()
                    speak_msg = f"{first_sent}." if first_sent else "The task could not be completed."

                status_msg = f"Task stopped: {task_blocked_reason}"
                logger.info(f"🛑 Task ended with blocked status: {status_msg}")
                await self._send_status("blocked", status_msg)
                await self._send_speak(speak_msg)
                return {
                    "status": "blocked",
                    "message": status_msg,
                    "outcome": outcome,
                }

            # If user intervention/action is required (Sign-in, Captcha, OTP, Password, Payment, Checkout details)
            # [REJECTED BARRIER SUPPRESSION CONDITION - KEPT AS COMMENTED REFERENCE]:
            # if barrier_detected and not all_subgoals_completed and (missing_fields or barrier_detected == "CAPTCHA"):
            # Suppressing real barriers when all_subgoals_completed was True was REJECTED because the Operator marks
            # task_plan subgoals [x] specifically to conclude automated navigation when it encounters human input gates
            # (such as shipping address forms, sign-in screens, OTP, or payment). Checking 'not all_subgoals_completed'
            # caused the system to falsely declare "Task is done" while leaving blank checkout/auth fields on screen.
            if barrier_detected and (
                missing_fields
                or barrier_detected in (
                    "CAPTCHA",
                    "CLARIFICATION",
                    "ACCOUNT_SELECTION",
                    "LOCATION_OR_COUNTRY",
                    "PERMISSION",
                    "PAYMENT",
                )
            ):
                status_msg = barrier_reason or "User action required to continue."
                speak_msg = barrier_speak or "User action required: Please complete details on your screen, then tell me to continue."
                logger.info(f"🛑 Task paused for user action: {status_msg} (barrier={barrier_detected}, missing={missing_fields})")
                self.conversation_memory.working_memory.barrier_type = barrier_detected
                self.conversation_memory.working_memory.barrier_reason = status_msg
                self.conversation_memory.working_memory.missing_fields = missing_fields
                await self._send_status("user_action_required", status_msg)
                await self._send_speak(speak_msg)
                return {
                    "status": "user_action_required",
                    "barrier": barrier_detected,
                    "missing_fields": missing_fields,
                    "message": status_msg,
                    "outcome": outcome,
                }

            # Normal task completion with contextual voice response!
            visible_entities = self.conversation_memory.working_memory.visible_entities or []
            app_label = self.conversation_memory.working_memory.current_app or ""
            screen_label = self.conversation_memory.working_memory.current_screen or ""
            speak_msg, status_msg = generate_contextual_speech(
                goal=goal,
                entities=visible_entities,
                app_name=app_label,
                screen_type=screen_label,
            )

            await self._send_status("complete", status_msg)
            await self._send_speak(speak_msg)

            return {"status": "success", "outcome": outcome}

        except asyncio.CancelledError:
            logger.info(f"🛑 Task cancelled for session {self.session_id}")
            if self._running_task is None or self._running_task.done():
                await self._send_status("idle", "Task cancelled")
            raise
        except Exception as e:
            error_msg = f"Agent error: {e}"
            logger.error(f"Agent task failed: {traceback.format_exc()}")
            await self._send_status("error", error_msg)
            await self._send_speak("Sorry, an error occurred.")
            return {"status": "error", "error": str(e)}
        finally:
            if getattr(ctx, "data_engine", None) and getattr(ctx.data_engine, "current_session_id", None):
                try:
                    ctx.data_engine.end_session()
                except Exception:
                    pass

    # ── Outbound helpers ──────────────────────────────────────────────────

    async def _send_status(self, status: str, message: str) -> None:
        """Push a ``task_status`` message to the phone and dashboard."""
        _latest_dashboard_state["status"] = status
        _latest_dashboard_state["status_message"] = message
        # For the phone: helper app expects idle, complete, error, acting, thinking, user_action_required.
        # When status is "blocked", reset the phone floating orb to "idle" so it doesn't get stuck in acting.
        phone_status = "idle" if status == "blocked" else status
        await self.ws_send(
            json.dumps({"type": "task_status", "status": phone_status, "message": message})
        )
        asyncio.create_task(
            broadcast_dashboard(
                {"type": "task_status", "status": status, "message": message}
            )
        )

    async def _send_speak(self, text: str) -> None:
        """Push a ``speak`` message so the phone can use TTS."""
        logger.info(f"🔊 Spoke to phone via TTS: {text}")
        await self.ws_send(json.dumps({"type": "speak", "text": text}))
        asyncio.create_task(
            broadcast_dashboard(
                {"type": "log", "message": f"🔊 TTS: {text}"}
            )
        )

    # ── Incoming response routing ─────────────────────────────────────────

    def resolve_response(self, data: dict[str, Any]) -> None:
        """Resolve a pending Future when the phone responds to a command.

        Both ``screen_response`` and ``action_result`` carry a
        ``request_id`` that matches the Future stored in
        ``pending_futures``.
        """
        request_id = data.get("request_id")
        if not request_id:
            logger.warning(f"Response without request_id: {data.get('type')}")
            return

        # If screenshot is present in screen_response, broadcast to dashboard
        screenshot_b64 = data.get("screenshot_base64") or data.get("screenshot")
        if screenshot_b64:
            _latest_dashboard_state["screenshot"] = screenshot_b64
            asyncio.create_task(
                broadcast_dashboard(
                    {"type": "screen_update", "screenshot": screenshot_b64}
                )
            )

        future = self.pending_futures.get(request_id)
        if future and not future.done():
            future.set_result(data)
        else:
            logger.debug(
                f"No pending future for request_id={request_id} "
                f"(may have timed out)"
            )

    # ── Cleanup ───────────────────────────────────────────────────────────

    def cleanup(self) -> None:
        """Cancel any running tasks and resolve pending futures."""
        if self._running_task and not self._running_task.done():
            self._running_task.cancel()

        for rid, future in list(self.pending_futures.items()):
            if not future.done():
                future.set_result({"success": False, "error": "Session closed"})
        self.pending_futures.clear()

        logger.info(f"📱 Session {self.session_id} ({self.device_id}) cleaned up.")


# ────────────────────────────────────────────────────────────────────────────
# WebSocket endpoint
# ────────────────────────────────────────────────────────────────────────────

# Active sessions keyed by session_id
_active_sessions: dict[str, MobileSession] = {}


@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    """Main WebSocket endpoint for mobile app connections."""
    # Optional Security Token Authentication
    expected_token = os.getenv("ARTEMIS_AUTH_TOKEN", "").strip()
    client_token = websocket.query_params.get("token", "").strip()
    if expected_token and client_token != expected_token:
        logger.warning("🔒 Unauthorized WebSocket connection attempt rejected.")
        await websocket.close(code=4401, reason="Unauthorized: Invalid token")
        return

    await websocket.accept()
    session = MobileSession(websocket)
    _active_sessions[session.session_id] = session

    logger.info(f"📱 New WebSocket connection: session={session.session_id}")

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning(f"Invalid JSON from phone: {raw[:200]}")
                continue

            msg_type = data.get("type", "")

            if msg_type == "register":
                # Clean up any previous stale sessions for the same physical device
                for old_sid, old_sess in list(_active_sessions.items()):
                    if old_sid != session.session_id and old_sess.model == data.get("model"):
                        logger.info(f"Replacing older connection for {old_sess.model}: {old_sid}")
                        # Preserve conversational memory across phone reconnects!
                        if hasattr(old_sess, "conversation_memory") and (
                            old_sess.conversation_memory.conversation_history
                            or old_sess.conversation_memory.working_memory.current_app
                        ):
                            session.conversation_memory = old_sess.conversation_memory
                            session.conversation_memory.session_id = session.session_id
                        old_sess.cleanup()
                        _active_sessions.pop(old_sid, None)

                session.register_device(data)
                # Acknowledge registration
                await session.ws_send(
                    json.dumps({
                        "type": "register_ack",
                        "session_id": session.session_id,
                        "status": "connected",
                    })
                )

            elif msg_type == "user_prompt":
                prompt = data.get("prompt", "").strip()
                if not prompt:
                    await session._send_status("error", "Empty prompt received.")
                    continue

                if not session.registered:
                    await session._send_status(
                        "error",
                        "Device not registered. Send a 'register' message first.",
                    )
                    continue

                logger.info(
                    f"🎤 User prompt from {session.device_id}: {prompt[:120]}"
                )

                # Cancel any previous running task and clear pending driver futures
                if session._driver:
                    session._driver.cancel_all()
                if session._running_task and not session._running_task.done():
                    session._running_task.cancel()
                for rid, future in list(session.pending_futures.items()):
                    if not future.done():
                        future.cancel()
                session.pending_futures.clear()

                # Reset driver cancellation for the new task
                if session._driver:
                    session._driver.reset_cancellation()

                # Run the agent task in the background so the WebSocket
                # stays responsive for screen_response / action_result
                session._running_task = asyncio.create_task(
                    session.run_agent_task(prompt)
                )

            elif msg_type in ("screen_response", "action_result"):
                # The phone is responding to one of our requests
                session.resolve_response(data)

            elif msg_type in ("stop_task", "cancel_task"):
                logger.info(f"🛑 Received {msg_type} from phone for session {session.session_id}")
                if session._driver:
                    session._driver.cancel_all()
                if session._running_task and not session._running_task.done():
                    session._running_task.cancel()
                for rid, future in list(session.pending_futures.items()):
                    if not future.done():
                        future.cancel()
                session.pending_futures.clear()
                if getattr(session._context, "data_engine", None) and getattr(session._context.data_engine, "current_session_id", None):
                    try:
                        session._context.data_engine.end_session()
                    except Exception:
                        pass
                await session._send_status("idle", "Task stopped by user")

            elif msg_type == "ping":
                await session.ws_send(json.dumps({"type": "pong"}))

            else:
                logger.debug(f"Unknown message type from phone: {msg_type}")

    except WebSocketDisconnect:
        logger.info(
            f"📱 WebSocket disconnected: session={session.session_id} "
            f"device={session.device_id}"
        )
    except Exception as e:
        logger.error(
            f"WebSocket error for session {session.session_id}: {e}\n"
            f"{traceback.format_exc()}"
        )
    finally:
        session.cleanup()
        _active_sessions.pop(session.session_id, None)
        if not _active_sessions:
            _latest_dashboard_state["device"] = None
            asyncio.create_task(
                broadcast_dashboard({"type": "device_update", "device": None})
            )


# ────────────────────────────────────────────────────────────────────────────
# REST health endpoint
# ────────────────────────────────────────────────────────────────────────────


@app.get("/health")
async def health():
    """Health check endpoint for Docker / load balancer probes."""
    return {
        "status": "ok",
        "mode": "mobile",
        "active_sessions": len(_active_sessions),
        "session_ids": list(_active_sessions.keys()),
    }


# ────────────────────────────────────────────────────────────────────────────
# Web Dashboard Endpoints & WebSocket
# ────────────────────────────────────────────────────────────────────────────


@app.get("/", response_class=HTMLResponse)
@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page():
    """Serve the Artemis Live Mobile Controller Web Dashboard."""
    return HTMLResponse(DASHBOARD_HTML)


@app.get("/api/status")
async def api_status():
    """Health and status endpoint for web console and client discovery."""
    active_sessions_info = [
        {
            "session_id": s.session_id,
            "device_id": s.device_id,
            "model": s.model,
            "registered": s.registered,
        }
        for s in _active_sessions.values()
    ]
    return {
        "status": "online",
        "devices": active_sessions_info,
        "active_sessions_count": len(_active_sessions),
        "latest_state": _latest_dashboard_state.get("status", "idle"),
    }


@app.get("/favicon.ico")
async def favicon():
    from fastapi.responses import Response
    return Response(status_code=204)


@app.websocket("/ws/dashboard")
async def dashboard_ws_endpoint(websocket: WebSocket):
    """WebSocket endpoint for Web Dashboard live streaming and prompt dispatch."""
    await websocket.accept()
    _dashboard_clients.add(websocket)

    # Immediately send current state on connect
    await websocket.send_text(
        json.dumps({
            "type": "init",
            **_latest_dashboard_state,
        })
    )

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue

            msg_type = data.get("type", "")

            if msg_type == "user_prompt":
                prompt = data.get("prompt", "").strip()
                if not prompt:
                    continue

                if not _active_sessions:
                    await broadcast_dashboard({
                        "type": "task_status",
                        "status": "error",
                        "message": "No mobile device connected via WebSocket.",
                    })
                    continue

                # Use the latest active registered session
                session = list(_active_sessions.values())[-1]
                logger.info(f"🌐 Prompt from Web Dashboard for {session.device_id}: {prompt}")

                # Cancel any previous task and reset driver cancellation
                if session._driver:
                    session._driver.cancel_all()
                if session._running_task and not session._running_task.done():
                    session._running_task.cancel()
                for rid, future in list(session.pending_futures.items()):
                    if not future.done():
                        future.cancel()
                session.pending_futures.clear()

                if session._driver:
                    session._driver.reset_cancellation()

                session._running_task = asyncio.create_task(
                    session.run_agent_task(prompt)
                )

            elif msg_type in ("stop_task", "cancel_task"):
                for session in _active_sessions.values():
                    if session._running_task and not session._running_task.done():
                        session._running_task.cancel()
                    for rid, future in list(session.pending_futures.items()):
                        if not future.done():
                            future.cancel()
                    session.pending_futures.clear()
                    if getattr(session._context, "data_engine", None) and getattr(session._context.data_engine, "current_session_id", None):
                        try:
                            session._context.data_engine.end_session()
                        except Exception:
                            pass
                await broadcast_dashboard({
                    "type": "task_status",
                    "status": "idle",
                    "message": "Task stopped from Web Dashboard",
                })

            elif msg_type == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.debug(f"Dashboard WS error: {e}")
    finally:
        _dashboard_clients.discard(websocket)

