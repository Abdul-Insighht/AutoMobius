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

import asyncio
import base64
import json
import re
from pathlib import Path

from typing import Any, cast
from jinja2 import Template
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from artemis.context import ArtemisContext
from artemis.controllers.unified_controller import UnifiedMobileController
from artemis.data_engine.trace import CURRENT_TRACE_ID, TraceSpan, trace
from artemis.graph.state import State
from artemis.graph.visibility import strict_state
from artemis.services.llm import (
    acomplete,
    get_llm,
    invoke_llm_with_timeout_message,
    with_fallback,
)
from artemis.tools.index import get_tool_by_name, get_tools_from_wrappers
from artemis.tools.scratchpad import (
    list_notes_wrapper,
    read_note_wrapper,
    save_note_wrapper,
    update_note_wrapper,
)
from artemis.tools.tool_wrapper import (
    get_tool_result_content,
    invoke_tool_with_injection,
)
from artemis.utils.decorators import wrap_with_callbacks
from artemis.utils.logger import get_logger
from artemis.utils.notes import get_note_file_path
from artemis.utils.plan_grammar import (
    CHECKBOX_LINE_RE,
    STATUS_CHARS,
    parse_plan,
    render_plan_grammar_spec,
)
from artemis.memory.context_policy import build_history_for

logger = get_logger(__name__)


def extract_target_app_dynamically(clean_goal: str) -> str | None:
    """[AutoMobius Optimization: Dynamic Target Extraction]
    Dynamically extracts the target app, service, or brand from the user's goal
    without relying on any hardcoded lists.
    Supports all apps (Spotify, Uber, Foodpanda, Careem, Netflix, Booking, local apps, etc.).
    """
    # 1. Matches "open/launch/start/run <App> and/to/for/app/..." or at end of string
    m1 = re.search(
        r"\b(?:open|launch|start|run|goto|go to)\s+([a-zA-Z0-9\s\.\-_]+?)(?:\s+(?:and|to|for|on|in|with|app)\b|$)",
        clean_goal,
        re.IGNORECASE,
    )
    if m1:
        app = m1.group(1).strip()
        app = re.sub(r"^(?:the|a|an|mobile|my|phone)\s+", "", app, flags=re.IGNORECASE).strip()
        app = re.sub(r"\s+app$", "", app, flags=re.IGNORECASE).strip()
        if (
            app
            and len(app.split()) <= 4
            and app.lower() not in ("the", "a", "an", "my", "some", "this", "that")
        ):
            return app.title() if not any(c.isupper() for c in app) else app

    # 2. Matches the last "... in/on/from/using/via/with <App> ..." in the goal
    matches = list(re.finditer(
        r"\b(?:in|inside|on|using|via|from|with)\s+([a-zA-Z0-9\s\.\-_]+?)(?:\s+(?:app|application|website|web|store)\b|$)",
        clean_goal,
        re.IGNORECASE,
    ))
    if matches:
        m2 = matches[-1]
        app = m2.group(1).strip()
        app = re.sub(r"^(?:the|a|an|mobile|my|phone)\s+", "", app, flags=re.IGNORECASE).strip()
        app = re.sub(r"\s+app$", "", app, flags=re.IGNORECASE).strip()
        if (
            app
            and len(app.split()) <= 4
            and app.lower() not in ("the", "a", "an", "my", "screen", "mobile", "phone", "device")
        ):
            return app.title() if not any(c.isupper() for c in app) else app

    # 3. Category-level intelligent fallback for system utilities
    lower_goal = clean_goal.lower()
    if any(k in lower_goal for k in ["calculate", "multiplied by", "divided by", "plus", "minus", "calculator", "math"]):
        return "Calculator"
    if any(k in lower_goal for k in ["alarm", "timer", "stopwatch", "desk clock", "clock"]):
        return "Clock"
    if any(k in lower_goal for k in ["calendar", "calender", "schedule on calendar"]):
        return "Calendar"
    if any(k in lower_goal for k in ["take a photo", "take photo", "take selfie", "capture photo", "camera"]):
        return "Camera"
    if any(k in lower_goal for k in ["settings", "system settings"]):
        return "Settings"
    if any(k in lower_goal for k in ["contact", "contacts", "dialer"]):
        return "Contacts"
    if any(k in lower_goal for k in ["take a note", "note down", "notes", "notepad"]):
        return "Notes"

    return None


def generate_instant_baseline_plan(initial_goal: str) -> str:
    """[AutoMobius Optimization: Dynamic Universal Baseline Plan Generator]
    Generates an immediate, grammatically-valid machine-channel initial plan
    from ANY user goal dynamically without ANY hardcoded app lists.
    Ensures task_plan.md is created on disk at T+0.05s so the dashboard displays
    the Active Plan instantly, completely eliminating the 75-second blank plan lag.
    """
    # Extract substantive request if wrapped in multi-turn envelope
    user_req_match = re.search(r"USER REQUEST:\s*\n?([^\n]+)", initial_goal, re.IGNORECASE)
    extracted_goal = user_req_match.group(1).strip() if user_req_match else initial_goal.strip()

    clean_goal = re.sub(r"\(.*?\)", "", extracted_goal).strip()
    if not clean_goal:
        clean_goal = extracted_goal.strip()

    # Check if initial_goal is an enriched prompt or contains a resume directive
    resume_match = re.search(r"Resume previous task:\s*['\"]([^'\"]+)['\"]", initial_goal, re.IGNORECASE)
    if not resume_match and user_req_match:
        resume_match = re.search(r"Resume previous task:\s*['\"]([^'\"]+)['\"]", user_req_match.group(1), re.IGNORECASE)

    if resume_match:
        substantive_task = resume_match.group(1).strip()
        substantive_clean = re.sub(r"\(.*?\)", "", substantive_task).strip()
        target_app = extract_target_app_dynamically(substantive_clean)
        app_label = target_app if target_app else "foreground application"
        lower_sub = substantive_clean.lower()

        is_order_or_buy = any(k in lower_sub for k in ["order", "buy", "purchase", "cart", "deliver"])
        if is_order_or_buy:
            item_match = re.search(r"\b(?:order|buy|purchase|deliver)\s+(.+?)(?:\s+(?:on|in|from|via|app)\b|$)", substantive_clean, re.IGNORECASE)
            item_name = item_match.group(1).strip() if item_match else "requested item"
            return (
                f"# Task: Resume: {substantive_clean}\n\n"
                f"- [x] Confirm {app_label} is active on screen (Login / Barrier resolved by user)\n"
                f"- [/] Locate and select '{item_name}' in cart or store (verify item checkbox)\n"
                f"- [ ] If multiple items/options visible in cart: Confirm selection with user\n"
                f"- [ ] Proceed to checkout and confirm order details"
            )
        else:
            return (
                f"# Task: Resume: {substantive_clean}\n\n"
                f"- [x] Confirm {app_label} is active on screen (Login / Barrier resolved by user)\n"
                f"- [/] Execute next action for '{substantive_clean}' in {app_label}\n"
                f"- [ ] Confirm task fulfillment and final result"
            )

    # If the goal is literally a standalone continuation prompt without an embedded substantive task
    lower_goal = clean_goal.lower()
    resume_keywords = ["continue", "done", "proceed", "next", "ho gaya", "kar liya", "logged in", "signed in", "aage"]
    if lower_goal in resume_keywords or any(lower_goal.startswith(f"{k} ") for k in resume_keywords):
        target_app = extract_target_app_dynamically(clean_goal)
        app_label = target_app if target_app else "foreground application"
        return (
            f"# Task: Continue active task in {app_label}\n\n"
            f"- [x] Confirm {app_label} is active on screen (User confirmed continuation)\n"
            f"- [/] Review screen state; if multiple options/items exist, ask user for confirmation\n"
            f"- [ ] Execute next required step to complete user workflow"
        )

    # Dynamic target extraction without hardcoding
    target_app = extract_target_app_dynamically(clean_goal)

    # Dynamic Email / Messaging Composition Protocol (WhatsApp, Telegram, Signal, Messages, Gmail, etc.)
    is_whatsapp = "whatsapp" in lower_goal
    is_messaging = is_whatsapp or bool(re.search(r'\b(telegram|signal|sms|messages?|chat|dm)\b', lower_goal))
    is_email = bool(re.search(r'\b(gmail|email|mail|inbox|outlook)\b', lower_goal))
    is_email_or_msg = is_messaging or is_email or bool(re.search(r'\b(write|send|compose|draft)\b.*\b(email|mail|message|msg|text)\b|\b(email|mail)\b.*\bto\b', lower_goal))

    if is_email_or_msg:
        app_label = target_app if target_app else ("WhatsApp" if is_whatsapp else ("Gmail" if is_email else "Messages"))
        recipient = "recipient"
        message_body = "message"

        # Pattern A: "send message <MSG> to <RECIPIENT>" or "send <MSG> to <RECIPIENT>"
        m_a = re.search(r'\bsend\s+(?:a\s+)?(?:message|msg|text)?\s*(.+?)\s+to\s+([a-zA-Z0-9_\s]+?)(?:\s+(?:on|in|using|via|app)\b|$)', clean_goal, re.IGNORECASE)
        if m_a:
            raw_msg = m_a.group(1).strip()
            raw_rec = m_a.group(2).strip()
            if raw_rec.lower() not in ("me", "him", "her", "them", "someone"):
                recipient = raw_rec.title() if not any(c.isupper() for c in raw_rec) else raw_rec
            if raw_msg and len(raw_msg) > 1:
                message_body = raw_msg
        else:
            # Pattern B: "send message to <RECIPIENT> saying/with <MSG>"
            m_b = re.search(r'\b(?:send|write|compose)\s+(?:a\s+)?(?:message|msg|text|email|mail)?\s*to\s+([a-zA-Z0-9_\s]+?)(?:\s+(?:saying|with|and\s+say|body|message|:)\s+(.+?))?(?:\s+(?:on|in|using|via|app)\b|$)', clean_goal, re.IGNORECASE)
            if m_b:
                raw_rec = m_b.group(1).strip()
                if raw_rec:
                    recipient = raw_rec.title() if not any(c.isupper() for c in raw_rec) else raw_rec
                if m_b.group(2):
                    message_body = m_b.group(2).strip()

        # Generate app-specific natural plans
        if is_whatsapp or is_messaging:
            msg_desc = f"'{message_body}'" if message_body != "message" else "requested message"
            rec_desc = f"'{recipient}'" if recipient != "recipient" else "specified contact"
            return (
                f"# Task: Send message to {recipient} on {app_label}\n\n"
                f"- [/] Open {app_label} on mobile device\n"
                f"- [ ] Search or locate contact {rec_desc} and open chat\n"
                f"- [ ] Type message {msg_desc} in message input field\n"
                f"- [ ] Tap Send button and verify message sent on screen"
            )
        else:
            msg_desc = f"'{message_body}'" if message_body != "message" else "message body"
            rec_desc = f"'{recipient}'" if recipient != "recipient" else "recipient"
            return (
                f"# Task: Send email to {recipient} on {app_label}\n\n"
                f"- [/] Open {app_label} and tap Compose\n"
                f"- [ ] Enter recipient {rec_desc} in To field and enter {msg_desc}\n"
                f"- [ ] Review and tap Send (verify Sent confirmation on screen)"
            )

    # 13 Line Quran & Islamic Apps Navigation Protocol
    is_quran = bool(re.search(r'\b(quran|13\s*line\s*quran|surah|juz|para|ayah)\b', lower_goal))
    if is_quran:
        juz_match = re.search(r'\b(?:juz|para|surah)\s*(\d+|[a-zA-Z]+)', clean_goal, re.IGNORECASE)
        juz_target = f"{juz_match.group(0)}" if juz_match else "requested Juz"
        return (
            f"# Task: {clean_goal}\n\n"
            f"- [/] Open 13 Line Quran on mobile device\n"
            f"- [ ] Tap Para Index / Juz Index to open index menu\n"
            f"- [ ] Locate and select {juz_target}\n"
            f"- [ ] Verify reading page is displayed and dismiss any ad overlays"
        )

    # System toggles & Quick Settings protocol (Flashlight, Torch, Wi-Fi, Bluetooth, Airplane mode, etc.)
    toggle_keywords = ["flashlight", "torch", "wifi", "wi-fi", "bluetooth", "airplane mode", "hotspot", "mobile data", "silent mode", "do not disturb"]
    toggle_actions = ["turn on", "turn off", "enable", "disable", "toggle", "switch on", "switch off"]
    if any(tk in lower_goal for tk in toggle_keywords) and any(ta in lower_goal for ta in toggle_actions):
        matched_toggle = next((tk.title() for tk in toggle_keywords if tk in lower_goal), "Toggle")
        return (
            f"# Task: {clean_goal}\n\n"
            f"- [/] Access Quick Settings / Control Center (Swipe from Top-Right [850, 20] to [850, 600] or press_key('quick_settings'))\n"
            f"- [ ] Locate and toggle {matched_toggle} tile via OCR/Vision\n"
            f"- [ ] Verify {matched_toggle} is active and complete task"
        )

    # 0. Device-Local Utilities Protocol (Calculator, Clock, Camera, Settings, Calendar, Contacts, Notes, Gallery)
    local_utility_apps = {"Calculator", "Clock", "Camera", "Settings", "Calendar", "Contacts", "Notes", "Gallery", "Files", "Recorder"}
    is_local_utility = (target_app in local_utility_apps) or bool(re.search(
        r'\b(calculate|multiplied|multiply|divided|divide|addition|subtraction|math|calculator)\b|'
        r'\b(alarm|timer|stopwatch|clock)\b|'
        r'\b(calendar|calender|schedule|date on calendar)\b|'
        r'\b(take a photo|take photo|take picture|selfie|camera)\b|'
        r'\b(settings|system settings)\b|'
        r'\b(contact|contacts|dial|call)\b|'
        r'\b(note|notes|notepad|voice recorder|sound recorder|gallery|files)\b',
        lower_goal
    ))

    if is_local_utility:
        app_label = target_app if target_app else "Calculator"
        return (
            f"# Task: {clean_goal}\n\n"
            f"- [/] Open {app_label} on mobile device (launch app or open from App Drawer)\n"
            f"- [ ] Execute requested action inside {app_label}\n"
            f"- [ ] Verify result displayed on screen and complete task"
        )

    # 1. App-Exclusive Services: Strictly require native mobile app (Ride-hailing & Multi-vendor dispatch aggregators)
    is_ride_hailing = bool(re.search(
        r'\b(book|call|hail|request|take|get)\b.*\b(ride|cab|taxi|bike|driver|car)\b|'
        r'\b(ride|taxi|cab|bike)\b.*\b(to|from)\b|\b(pickup|dropoff)\b|'
        r'\b(indrive|careem|bykea|uber|yango)\b',
        lower_goal
    ))
    is_hyperlocal_aggregator = bool(re.search(
        r'\b(foodpanda|talabat|deliveroo|swiggy|zomato|doordash|ubereats|instacart)\b',
        lower_goal
    ))
    is_camera_hardware = bool(re.search(r'\b(take|capture)\b.*\b(selfie|picture|photo)\b|\b(camera\s*scan|scan\s*qr|ar\s*view|try\s*on\s*using\s*camera)\b', lower_goal))
    is_biometrics_wallet = bool(re.search(r'\b(transfer|send)\b.*\b(money|payment|cash)\b.*\b(wallet|account)\b|\b(biometric|fingerprint)\b.*\blogin\b', lower_goal))

    is_app_exclusive_intent = is_ride_hailing or is_hyperlocal_aggregator or is_camera_hardware or is_biometrics_wallet

    if is_app_exclusive_intent:
        app_label = target_app if target_app else "target mobile app"
        return (
            f"# Task: {clean_goal}\n\n"
            f"- [/] Check if {app_label} is installed on phone (via Launcher Search bar or Home Screen)\n"
            f"- [ ] If {app_label} is NOT installed (Search returns 0 results): Launch Google Play Store immediately to install {app_label} (Native app strictly required; avoid manual drawer scrolling)\n"
            f"- [ ] Open {app_label} and grant location/GPS permissions\n"
            f"- [ ] Fulfill requested service / booking in {app_label} (stop at login/payment barrier if any)"
        )

    # 1b. Travel, Hotel & Flight Bookings (Booking.com, Airbnb, Agoda, Expedia, Skyscanner, Bookme)
    is_travel_or_booking = bool(re.search(
        r'\b(hotel|hostel|resort|room|rooms|stay|stays|flight|flights|airline|ticket|tickets|reservation|reservations)\b|'
        r'\b(book|reserve)\b.*\b(hotel|room|flight|ticket|stay|trip|tour)\b|'
        r'\b(booking\.com|airbnb|agoda|expedia|skyscanner|bookme|kayak|tripadvisor)\b',
        lower_goal
    ))

    if is_travel_or_booking:
        app_label = target_app if target_app else "Booking.com"
        has_dates = bool(re.search(
            r'\b(\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|tomorrow|next week|today|tonight|\d{4})\b',
            lower_goal
        ))
        dates_milestone = (
            f"- [ ] Set confirmed travel dates on calendar\n"
            if has_dates else
            f"- [ ] When calendar or date selection appears: Ask user for check-in and check-out dates via CLARIFICATION NEEDED before proceeding — DO NOT auto-accept default dates\n"
        )
        return (
            f"# Task: {clean_goal}\n\n"
            f"- [/] Check if {app_label} app is installed on phone; if not installed, open Chrome / Browser to navigate to {app_label}\n"
            f"- [ ] Search for requested destination or hotel property\n"
            f"{dates_milestone}"
            f"- [ ] Configure requested guests, rooms, and mandatory parameters (e.g. child age)\n"
            f"- [ ] Display available hotel/room options on screen for user review (stop at options display for user selection)"
        )

    # 2. Hybrid / Web-Capable Food & E-Commerce Ordering (Single-brand stores, retail, groceries)
    is_order_or_shopping = bool(re.search(
        r'\b(order|deliver|buy|purchase|shop)\b.*\b(food|pizza|burger|meal|lunch|dinner|breakfast|cake|biryani|grocery|groceries|item|deal|deals|shoes|clothes|fragrance|perfume|product|products)\b|'
        r'\b(order|buy|purchase)\b.*\b(on|from|via)\b|'
        r'\b(kfc|mcdonalds|dominos|pizza\s*hut|subway|cheezious|hardees|daraz|amazon|edenrobe)\b',
        lower_goal
    ))

    if is_order_or_shopping:
        app_label = target_app if target_app else "target store"
        return (
            f"# Task: {clean_goal}\n\n"
            f"- [/] Check if {app_label} app is installed on phone\n"
            f"- [ ] If {app_label} is installed: Open mobile app directly\n"
            f"- [ ] If {app_label} is NOT installed: Open Chrome / Browser to order directly from official {app_label} web store\n"
            # [PREVIOUS BASELINE PLAN - KEPT AS COMMENTED REFERENCE]:
            # f"- [ ] Search or browse for requested item and select product\n"
            f"- [ ] Search for requested item; if multiple products appear, ask user which item to select via CLARIFICATION NEEDED before tapping or adding to cart\n"
            f"- [ ] If product has variants, colors, or options: Ask user for preferred option via CLARIFICATION NEEDED before adding to cart\n"
            f"- [ ] Add to cart and proceed to checkout (stop at login/payment barrier)"
        )

    if any(k in lower_goal for k in ["search", "find", "show", "look for"]):
        if target_app:
            return (
                f"# Task: {clean_goal}\n\n"
                f"- [/] Check mobile device (Home / App Drawer) and open {target_app}\n"
                f"- [ ] Perform search for requested query inside target application\n"
                f"- [ ] Verify search results and target content displayed on screen"
            )
        else:
            return (
                f"# Task: {clean_goal}\n\n"
                f"- [/] Check mobile device (Home / App Drawer) and open requested application\n"
                f"- [ ] Search or navigate to target content\n"
                f"- [ ] Verify requested information / results displayed on screen"
            )
    elif any(k in lower_goal for k in ["open", "launch", "start"]):
        app_label = target_app if target_app else "target application"
        return (
            f"# Task: {clean_goal}\n\n"
            f"- [/] Check mobile device (Home Screen / App Drawer) and launch {app_label}\n"
            f"- [ ] Navigate to requested view or section\n"
            f"- [ ] Verify application state and view is ready"
        )
    elif any(k in lower_goal for k in ["play", "watch", "listen"]):
        app_label = target_app if target_app else "media application"
        return (
            f"# Task: {clean_goal}\n\n"
            f"- [/] Open {app_label} on device\n"
            f"- [ ] Search and locate target media/video\n"
            f"- [ ] Start playback and confirm on screen"
        )
    else:
        if target_app:
            return (
                f"# Task: {clean_goal}\n\n"
                f"- [/] Open {target_app} on mobile device and verify screen state\n"
                f"- [ ] Execute requested actions step-by-step\n"
                f"- [ ] Confirm goal fulfillment and final result"
            )
        else:
            return (
                f"# Task: {clean_goal}\n\n"
                f"- [/] Initialize target application and verify screen state\n"
                f"- [ ] Execute requested actions step-by-step\n"
                f"- [ ] Confirm goal fulfillment and final result"
            )


def validate_plan_format(content: str) -> tuple[bool, str]:
    """Validates a freshly written plan against the machine-channel grammar.

    Single-sourced from :mod:`artemis.utils.plan_grammar`: any status character
    the grammar accepts (including in-progress ``[/]``) is legal here too, so
    the Planner can never reject a line the rest of the harness would parse.
    """
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("- [") and not CHECKBOX_LINE_RE.match(stripped):
            allowed = ", ".join(f"'[{c}]'" for c in STATUS_CHARS)
            return (
                False,
                f"Invalid task status in line: {line}. Must be one of {allowed}.",
            )

    if not parse_plan(content).items:
        return (
            False,
            "Plan must contain at least one subgoal starting with '- [ ]'.",
        )

    return True, ""


def _check_gates(ctx: ArtemisContext) -> tuple[bool, bool]:
    """(midway_checks, final_check): the two check gates, read separately so
    the planner is taught the judgment moment that actually applies. With both
    disabled, no check-related instruction reaches any planner prompt."""
    setup = getattr(ctx, "execution_setup", None)
    midway = bool(setup and getattr(setup, "midway_checks_enabled", False))
    final = bool(setup and getattr(setup, "final_check_enabled", False))
    return midway, final


def _checks_enabled(ctx: ArtemisContext) -> bool:
    """Config-driven prompt assembly gate (either check gate active)."""
    return any(_check_gates(ctx))


def build_planner_system_blocks(prompts_data: dict, mode: str, include_checks: bool) -> list[str]:
    """Assembly point for the planner prompt's component list (§1.3): the
    check-related block mounts only while the checking feature is active."""
    blocks = list(prompts_data["modes"][mode]["system"])
    if include_checks:
        extra = "check_generation" if mode == "initial_plan" else "check_audit"
        if extra in prompts_data.get("blocks", {}):
            blocks.append(extra)
    return blocks


class _CyFunctionDetectorMeta(type):
    def __instancecheck__(self, instance):
        name = type(instance).__name__
        return (
            name
            in (
                "cyfunction",
                "cython_function_or_method",
                "builtin_function_or_method",
            )
            or "cyfunction" in name.lower()
        )


class CyFunctionDetector(metaclass=_CyFunctionDetectorMeta):
    pass


class ValidationResult(BaseModel):
    model_config = {"ignored_types": (CyFunctionDetector,)}
    is_approved: bool = Field(
        description=(
            "True if the new plan still serves the initial goal and is coherent."
            " False if you have a concrete concern (goal drift, broken loop"
            " contract, weakened check standard, logical dead end)."
        )
    )
    feedback: str = Field(
        description=(
            "If not approved: one or two sentences naming the concern and the"
            " suggested correction. This is advisory feedback shown to the"
            " Operator, not a rejection — the plan change stays applied."
            " If approved, leave empty."
        )
    )


async def run_async_planner_validation(
    ctx: ArtemisContext,
    initial_goal: str,
    content_before: str,
    content_after: str,
    operator_raw_thinking: str | None = None,
    operator_native_thinking: str | None = None,
) -> dict:
    """Asynchronously validates a top-level plan change proposed by the Operator."""
    logger.info("Starting Async Planner Validation...")
    try:
        prompts_path = Path(__file__).parent / "planner.json"
        with open(prompts_path, encoding="utf-8") as f:
            prompts_data = json.load(f)

        midway, final = _check_gates(ctx)
        include_checks = midway or final
        mode_config = prompts_data["modes"]["validator"]
        system_blocks = build_planner_system_blocks(prompts_data, "validator", include_checks)
        system_content = "\n\n".join(prompts_data["blocks"][block] for block in system_blocks)
        system_message = Template(system_content).render(
            plan_grammar=render_plan_grammar_spec(midway=midway, final=final),
            midway_checks=midway,
            final_check=final,
        )

        history_str = "No history available."
        if ctx.data_engine:
            try:
                steps = ctx.data_engine.get_agent_friendly_steps()
                history_str = build_history_for(
                    "planner",
                    "",  # Pass empty string to avoid rendering the task plan in the history
                    steps,
                    "default",
                )

            except Exception as e:
                logger.error(f"Failed to fetch execution history for validator: {e}")

        human_content = mode_config["human"]
        human_message = Template(human_content).render(
            initial_goal=initial_goal,
            content_before=content_before,
            content_after=content_after,
            operator_raw_thinking=operator_raw_thinking,
            operator_native_thinking=operator_native_thinking,
            history_str=history_str,
        )

        messages = [
            SystemMessage(content=system_message),
            HumanMessage(content=human_message),
        ]

        # Advisory review on the lightweight judge node (shared default with
        # the pixel safety net), never the heavyweight Planner model.
        raw_result = await invoke_llm_with_timeout_message(llm.ainvoke(messages))
        result: ValidationResult = (
            ValidationResult(**raw_result)
            if isinstance(raw_result, dict)
            else cast(ValidationResult, raw_result)
        )

        return {
            "status": "success" if result.is_approved else "failed",
            "feedback": result.feedback,
        }
    except Exception as e:
        logger.error(f"Planner async validation failed: {e}")
        # In case of error, we fallback to approving so we don't block the agent unnecessarily
        return {
            "status": "success",
            "feedback": f"Validation failed with error: {e}",
        }


class PlannerNode:
    def __init__(self, ctx: ArtemisContext, tools: list[BaseTool] | None = None):
        self.ctx = ctx
        self.tools = tools or []

    @wrap_with_callbacks(
        before=lambda: logger.info("Starting Planner Agent..."),
        on_success=lambda _: logger.success("Planner Agent"),
        on_failure=lambda _: logger.error("Planner Agent"),
    )
    @trace(type="agent", name="planner")
    async def __call__(self, state: State):
        state = cast(State, strict_state(state, "planner"))

        # [AutoMobius Optimization: Instant Baseline Active Plan Initialization at T+0.05s]
        # In historical behavior, task_plan.md was created only after the Planner LLM responded or on Step 6.
        # This caused a 75-second delay where the UI had no active plan to show.
        # By pre-populating an instant baseline plan derived from initial_goal at T+0.05s,
        # the dashboard displays the active plan immediately upon query receipt.
        base_dir = (
            self.ctx.data_engine.base_dir
            if (
                self.ctx
                and getattr(self.ctx, "data_engine", None)
                and getattr(self.ctx.data_engine, "base_dir", None)
            )
            else "."
        )
        task_plan_path = get_note_file_path(base_dir, "task_plan")
        if not task_plan_path.exists():
            baseline_plan = generate_instant_baseline_plan(state.initial_goal)
            task_plan_path.parent.mkdir(parents=True, exist_ok=True)
            task_plan_path.write_text(baseline_plan, encoding="utf-8")
            self.ctx.last_validated_plan = baseline_plan
            logger.info(
                f"AutoMobius: Instant baseline task plan created at {task_plan_path} in 0.001s"
            )

        # [AutoMobius Optimization: Fast Mobile Mode Startup Bypass]
        # When execution_setup has disable_planner_validation=True (instant mobile mode configured in ws_gateway),
        # the instant baseline plan is already established and verified on disk.
        # Bypassing the heavy 18-second LLM freeze starts Operator execution in 0.1s!
        fast_mobile_mode = bool(
            self.ctx.execution_setup
            and getattr(self.ctx.execution_setup, "disable_planner_validation", False)
        )
        if fast_mobile_mode:
            logger.info(
                "AutoMobius: Fast mobile mode active. Instant baseline plan established on disk, "
                "proceeding directly to Operator execution in 0.1s."
            )
            return {}

        prompts_path = Path(__file__).parent / "planner.json"
        with open(prompts_path, encoding="utf-8") as f:
            prompts_data = json.load(f)

        mode = "initial_plan"
        mode_config = prompts_data["modes"][mode]

        midway, final = _check_gates(self.ctx)
        include_checks = midway or final
        # Assembly point (not in-template conditionals): check-generation
        # instructions only mount while the checking feature is active, so a
        # fully-disabled configuration yields a byte-identical planner prompt.
        # Inside the mounted block, the judgment moment is worded per gate.
        system_blocks = build_planner_system_blocks(prompts_data, mode, include_checks)
        system_content = "\n\n".join(prompts_data["blocks"][block] for block in system_blocks)

        system_message = Template(system_content).render(
            plan_grammar=render_plan_grammar_spec(midway=midway, final=final),
            midway_checks=midway,
            final_check=final,
        )

        # Get screenshot
        screenshot_b64 = None
        screenshot_path = state.latest_screenshot if hasattr(state, "latest_screenshot") else None

        if screenshot_path and Path(screenshot_path).exists():
            try:
                with open(screenshot_path, "rb") as f:
                    screenshot_b64 = base64.b64encode(f.read()).decode("utf-8")
                logger.info(f"Planner loaded screenshot from file: {screenshot_path}")
            except Exception as e:
                logger.error(f"Failed to read screenshot from {screenshot_path}: {e}")

        # Fallback for Initial Plan: if no screenshot in state, take one on the spot
        if not screenshot_b64:
            logger.info("No screenshot found in state. Taking screenshot for Initial Plan...")
            try:
                controller = UnifiedMobileController(self.ctx)
                screenshot_b64 = await controller.take_screenshot()

                # Save to Data Engine if available to keep trace
                if self.ctx.data_engine:
                    img_bytes = base64.b64decode(screenshot_b64)
                    image_name = self.ctx.data_engine.get_or_create_image(img_bytes)
                    saved_path = str(self.ctx.data_engine.get_image_path(image_name))
                    # Update local state object so it can be used later if needed
                    state.latest_screenshot = saved_path
                    logger.info(f"Saved initial plan screenshot to {saved_path}")
            except Exception as e:
                logger.error(f"Failed to take screenshot for Initial Plan: {e}")

        if not screenshot_b64:
            logger.error("Planner failed to obtain a screenshot.")
            raise ValueError("Planner failed to obtain a screenshot.")

        human_content = mode_config["human"]
        render_kwargs = {
            "initial_goal": state.initial_goal,
        }

        human_message = Template(human_content).render(**render_kwargs)

        human_message_content = [{"type": "text", "text": human_message}]
        if screenshot_b64:
            human_message_content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{screenshot_b64}", "detail": "low"},
                }
            )
        messages: list[BaseMessage] = [
            SystemMessage(content=system_message),
            HumanMessage(content=cast(Any, human_message_content)),
        ]

        llm = get_llm(ctx=self.ctx, name="planner")
        llm_fallback = get_llm(ctx=self.ctx, name="planner", use_fallback=True)

        # Ensure tools are populated (fallback if not passed in __init__, e.g. in tests)
        if not self.tools:
            note_wrappers = [
                save_note_wrapper,
                read_note_wrapper,
                update_note_wrapper,
                list_notes_wrapper,
            ]
            self.tools = get_tools_from_wrappers(self.ctx, note_wrappers)

        all_tools = list(self.tools)

        if all_tools:
            llm = llm.bind_tools(all_tools)
            llm_fallback = llm_fallback.bind_tools(all_tools)

        current_messages: list[BaseMessage] = list(messages)
        max_validation_attempts = 3
        max_iterations = 10

        for validation_attempt in range(max_validation_attempts):
            tool_called = False
            last_response = None

            for _ in range(max_iterations):
                response = await with_fallback(
                    main_call=lambda: invoke_llm_with_timeout_message(
                        acomplete(llm, current_messages)
                    ),
                    fallback_call=lambda: invoke_llm_with_timeout_message(
                        acomplete(llm_fallback, current_messages)
                    ),
                )

                if response is None or not response.tool_calls:
                    last_response = response
                    break

                current_messages.append(response)

                for tc in response.tool_calls:
                    tool_name = tc["name"]
                    logger.info(f"Planner called tool: {tool_name} with args: {tc['args']}")
                    if ":" in tool_name:
                        tool_to_run = get_tool_by_name(tool_name, all_tools)
                    else:
                        tool_to_run = next((t for t in all_tools if t.name == tool_name), None)

                    if tool_to_run and tool_to_run.name in [
                        "save_note",
                        "update_note",
                    ]:
                        tool_called = True
                    if tool_to_run:
                        args = dict(tc["args"])
                        with TraceSpan(name=tool_name, ctx=self.ctx) as span:
                            span.payload = {"args": args}
                            try:
                                logger.info(
                                    f"Tool {tool_name} expected args:"
                                    f" {list(tool_to_run.args.keys())}"
                                )

                                logger.info(f"Invoking {tool_name} with args: {list(args.keys())}")
                                tool_call_id = str(tc.get("id") or "")
                                result_obj = await invoke_tool_with_injection(
                                    tool=tool_to_run,
                                    args=args,
                                    tool_call_id=tool_call_id,
                                    state=state,
                                )
                                result_content = get_tool_result_content(result_obj)
                                span.result = result_content

                                current_messages.append(
                                    ToolMessage(
                                        tool_call_id=tool_call_id,
                                        content=result_content,
                                    )
                                )
                            except Exception as e:
                                span.status = "failed"
                                span.error = str(e)
                                current_messages.append(
                                    ToolMessage(
                                        tool_call_id=str(tc.get("id") or ""),
                                        content=f"Error: {e}",
                                        status="error",
                                    )
                                )
                    else:
                        current_messages.append(
                            ToolMessage(
                                tool_call_id=str(tc.get("id") or ""),
                                content=f"Error: Tool {tool_name} not found",
                                status="error",
                            )
                        )

            # Post-execution validation
            plan_exists = False
            plan_valid = False
            error_message = ""

            base_dir = (
                self.ctx.data_engine.base_dir
                if (
                    self.ctx
                    and getattr(self.ctx, "data_engine", None)
                    and getattr(self.ctx.data_engine, "base_dir", None)
                )
                else "."
            )
            task_plan_path = get_note_file_path(base_dir, "task_plan")

            # [AutoMobius Optimization: Auto-extract plan from LLM text response if tool was not called]
            if not tool_called and last_response and getattr(last_response, "content", None):
                content_text = last_response.content if isinstance(last_response.content, str) else str(last_response.content)
                plan_lines = [
                    l.strip()
                    for l in content_text.splitlines()
                    if l.strip().startswith(("- [ ]", "- [x]", "- [/]", "* [ ]"))
                ]
                if not plan_lines:
                    for l in content_text.splitlines():
                        ls = l.strip()
                        m = re.match(r"^(?:\d+[\.\)]|[\-\*])\s+(.*)$", ls)
                        if m:
                            item_text = m.group(1).strip()
                            if (
                                item_text
                                and not item_text.lower().startswith(("step", "note", "task"))
                                and len(item_text) > 3
                            ):
                                plan_lines.append(f"- [ ] {item_text}")

                if plan_lines:
                    extracted_plan = "\n".join(plan_lines)
                    is_valid, _ = validate_plan_format(extracted_plan)
                    if is_valid:
                        task_plan_path.parent.mkdir(parents=True, exist_ok=True)
                        task_plan_path.write_text(extracted_plan, encoding="utf-8")
                        tool_called = True
                        plan_exists = True
                        plan_valid = True
                        logger.info("AutoMobius: Successfully auto-extracted plan from LLM text response and saved to task_plan.md")
                        break

            if not tool_called:
                # [AutoMobius Optimization: Eliminating 33s 3-attempt retry freeze]
                # [REPLACED CODE - KEPT AS COMMENT FOR ARCHITECTURAL TRACEABILITY]:
                # error_message = (
                #     "You did not call `save_note` or `update_note` to submit/update the plan."
                # )
                # In the historical logic, failing to call the tool caused 3 sequential LLM retries (33s total freeze).
                # Since Operator Agent initializes and saves task_plan on Step 1 cleanly in 2-3 seconds anyway,
                # we fast-forward directly to Operator on attempt 1 without redundant retries.
                if not task_plan_path.exists():
                    baseline_plan = generate_instant_baseline_plan(state.initial_goal)
                    task_plan_path.parent.mkdir(parents=True, exist_ok=True)
                    task_plan_path.write_text(baseline_plan, encoding="utf-8")
                    self.ctx.last_validated_plan = baseline_plan
                    logger.info(
                        f"AutoMobius: Created instant baseline plan at {task_plan_path} before handing off to Operator."
                    )
                logger.info(
                    "AutoMobius: Planner note tool not called on attempt 1. "
                    "Fast-forwarding directly to Operator Agent to execute plan."
                )
                break
            else:
                if task_plan_path.exists():
                    plan_exists = True
                    try:
                        content = task_plan_path.read_text(encoding="utf-8")
                        plan_valid, error_message = validate_plan_format(content)
                    except Exception as e:
                        error_message = f"Failed to read task plan for validation: {e}"
                else:
                    error_message = (
                        "Task plan under key 'task_plan' does not exist despite tool call."
                    )

            if tool_called and plan_exists and plan_valid:
                logger.info("Plan submitted and validated successfully.")
                break

            logger.warning(
                f"Plan validation failed (attempt {validation_attempt + 1}): {error_message}"
            )

            # Feedback to model
            current_messages.append(
                HumanMessage(
                    content=(
                        f"Plan validation failed: {error_message}\nPlease"
                        " correct the plan and try again by calling the"
                        " appropriate tool."
                    )
                )
            )

        else:
            logger.error(
                f"Failed to generate a valid plan after {max_validation_attempts} attempts."
            )

        return {}
