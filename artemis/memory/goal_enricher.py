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

"""Goal enrichment module for injecting multi-turn context and action continuity instructions."""

from artemis.memory.conversation_memory import ConversationMemory
from artemis.memory.intent_classifier import TaskIntent
from artemis.utils.logger import get_logger

logger = get_logger(__name__)


import re

class GoalEnricher:
    """Enriches the user's brief follow-up prompt with active session context and execution guidelines."""

    def enrich(self, user_prompt: str, intent: TaskIntent, memory: ConversationMemory) -> str:
        """Transform user prompt into a context-rich actionable goal."""
        # Check if user prompt is a resume/barrier-resolution signal FIRST
        resume_keywords = {
            "continue", "done", "proceed", "next", "ho gaya", "kar liya", "logged in",
            "signed in", "aage", "chalo", "submit", "enter kiya", "add kar diya",
            "fill kar diya", "login ho gaya", "login kar liya", "yes", "ok", "okay",
            "go ahead", "start", "run", "resume"
        }
        raw_clean_prompt = re.sub(r"[.!?,]+$", "", user_prompt.strip().lower()).strip()
        is_resume_prompt = (raw_clean_prompt in resume_keywords) or any(
            raw_clean_prompt == k or raw_clean_prompt.startswith(f"{k} ") for k in resume_keywords
        )

        substantive_goal = memory.get_last_substantive_goal() if hasattr(memory, "get_last_substantive_goal") else None
        clean_substantive = None
        if is_resume_prompt and substantive_goal:
            clean_substantive = re.sub(r"\(.*?(?:Protocol|Mandatory|Universal).*?\)", "", substantive_goal).strip()
            user_prompt_text = (
                f"Resume previous task: '{clean_substantive}'. The user has completed manual sign-in / verification on their phone. "
                f"Now proceed directly with '{clean_substantive}' inside the foreground application."
            )
            # Override intent to ensure we don't treat it as a dead-end
            intent = TaskIntent.NAVIGATE_DEEPER
        elif is_resume_prompt and not substantive_goal:
            user_prompt_text = (
                "Resume active foreground application. The user has completed manual sign-in / verification on their phone. "
                "Now proceed directly with the next required action inside the foreground application."
            )
            intent = TaskIntent.NAVIGATE_DEEPER
        else:
            user_prompt_text = user_prompt

        # Dynamic Service Classification: 3 Categories (Strictly Mobile-Only vs Hybrid vs Website-Only)
        effective_for_protocol = clean_substantive if clean_substantive else user_prompt_text
        lower_effective = effective_for_protocol.lower()

        # 0. Local Device Utilities & Built-in Tools (Calculator, Clock, Alarm, Timer, Camera, Settings, Calendar, Contacts, Notes, Gallery, Voice Recorder, Files)
        is_local_utility = bool(re.search(
            r'\b(calculate|multiplied|multiply|divided|divide|addition|subtraction|math|calculator)\b|'
            r'\b(alarm|timer|stopwatch|clock)\b|'
            r'\b(calendar|calender|schedule|date on calendar)\b|'
            r'\b(take a photo|take photo|take picture|selfie|camera)\b|'
            r'\b(settings|wifi|bluetooth|hotspot|flashlight|torch)\b|'
            r'\b(contact|contacts|dial|call)\b|'
            r'\b(note|notes|notepad|voice recorder|sound recorder|gallery|files)\b',
            lower_effective
        ))

        # Communication & Messaging Apps (WhatsApp, Telegram, Signal, SMS/Messages, Gmail, Messenger, Slack, etc.)
        is_messaging_or_comm = bool(re.search(
            r'\b(whatsapp|telegram|signal|messages?|sms|gmail|email|mail|inbox|dm|messenger|slack|discord)\b|'
            r'\b(send\s+(?:a\s+)?(?:message|msg|text|sms|email|mail)|text\s+[a-zA-Z0-9_\s]+|message\s+[a-zA-Z0-9_\s]+)\b',
            lower_effective
        ))

        # Media, Streaming & Content (YouTube, Spotify, Soundcloud, Netflix, TikTok, 13 Line Quran, etc.)
        is_media_or_streaming = bool(re.search(
            r'\b(youtube|spotify|soundcloud|netflix|tiktok|quran|13\s*line\s*quran|surah|juz|para|ayah|listen to|play\s+(?:song|video|music|track))\b',
            lower_effective
        ))

        # CATEGORY 1: Strictly Mobile-Only (Requires live GPS, Micro-mobility, Dark store instant delivery, Camera tasks, Mobile earning, Neobanks/wallets)
        # Web fallback CANNOT work here because these platforms strictly mandate native mobile app features!
        is_ride_hailing_mobility = bool(re.search(
            r'\b(book|call|hail|request|take|get)\b.*\b(ride|cab|taxi|bike|driver|car|scooter)\b|'
            r'\b(ride|taxi|cab|bike|scooter)\b.*\b(to|from)\b|\b(pickup|dropoff)\b|'
            r'\b(indrive|careem|bykea|uber|yango|lyft|bolt|grab|lime|bird)\b',
            lower_effective
        ))

        # Hyperlocal Instant Dark Store Grocery Delivery (e.g. Krave Mart, Zepto, Blinkit, Instamart, Gorillas, Flink, Getir)
        is_dark_store_instant_delivery = bool(re.search(
            r'\b(krave\s*mart|kravemart|blinkit|zepto|instamart|gorillas|flink|getir)\b',
            lower_effective
        ))

        # Micro-tasks, live photo verification & mobile reselling platforms
        is_camera_tasks_reselling = bool(re.search(
            r'\b(premise|toloka|gigwalk|markaz|zarya)\b|'
            r'\b(take|capture)\b.*\b(selfie|picture|photo)\b|\b(camera\s*scan|scan\s*qr|ar\s*view|try\s*on\s*using\s*camera)\b',
            lower_effective
        ))

        # Neobanks, mobile-first wallets & QR payment
        is_mobile_wallet_neobank = bool(re.search(
            r'\b(sadapay|nayapay|revolut|cash\s*app)\b|'
            r'\b(easypaisa\s*qr|jazzcash\s*qr|qr\s*pay|scan\s*to\s*pay)\b|'
            r'\b(biometric|fingerprint)\b.*\blogin\b',
            lower_effective
        ))

        is_strictly_mobile = (
            is_ride_hailing_mobility or
            is_dark_store_instant_delivery or
            is_camera_tasks_reselling or
            is_mobile_wallet_neobank
        )

        # CATEGORY 3: Desktop-Preferred / Website-Only (Complex SaaS tools, Government portals)
        is_website_only = bool(re.search(
            r'\b(canva|figma|github|jira|wordpress|fbr|nadra|visa portal)\b',
            lower_effective
        ))

        # CATEGORY 2: Explicit Web / Online Store or Active Browser Detection
        is_explicit_web = bool(re.search(
            r'\b(https?://|[a-z0-9\-]+\.(com|pk|org|net|co|io|store|shop|edu|gov))\b|'
            r'\b(website|web site|web store|online store|official site|site|in chrome|in browser|on web|chrome browser)\b',
            lower_effective
        ))

        # Shopping, Food Delivery & E-Commerce
        is_order_or_shopping = bool(re.search(
            r'\b(order|deliver|buy|purchase|shop|shopping|cart|checkout|store|priceoye|daraz|amazon|foodpanda|kfc|mcdonalds|dominos|subway|pizza|burger|groceries|edenrobe|nike|booking\.com)\b',
            lower_effective
        ))

        is_chrome_active = bool(
            memory.working_memory.current_app and
            any(b in memory.working_memory.current_app.lower() for b in ["chrome", "browser"])
        )

        if is_local_utility:
            mobile_directive = (
                " (Device-Local Utility Protocol: This is a built-in phone utility/tool [e.g. Calculator, Clock, Camera, Settings, Calendar, Contacts, Notes]. NEVER open Chrome or any web browser, and NEVER open Google Play Store. Launch or search for the native application directly on the mobile device, and execute the task inside the native app.)"
            )
        elif is_messaging_or_comm:
            mobile_directive = (
                " (Communication & Messaging Protocol: This is a direct communication task [e.g. WhatsApp, Messages, Telegram, Gmail]. Open the native messaging application directly on the mobile device, locate or search for the target contact/recipient, input the specified message text, and tap Send. NEVER open Chrome or any web store, and NEVER execute shopping or browser actions.)"
            )
        elif is_media_or_streaming:
            mobile_directive = (
                " (Media & Content Protocol: This is a media or content application [e.g. YouTube, Spotify, Quran]. Open the native app directly on the mobile device, search or navigate to the requested content/video/Juz/song, and display or play it. NEVER open unrelated shopping stores or browsers.)"
            )
        elif is_strictly_mobile:
            mobile_directive = (
                " (Category 1: Strictly Mobile-Only Protocol: This service [e.g. Krave Mart, InDrive, Careem, Bykea, Zepto, SadaPay, Lime, Markaz] "
                "strictly requires native mobile hardware [live GPS, instant dark store ordering, camera, or mobile-only security] and CANNOT be operated via web browser. "
                "Check the mobile device first. If the app is installed on the phone, open the mobile app directly. "
                "If verified that the app is NOT installed on the phone, DO NOT open Chrome or any website! "
                "Instead open Google Play Store to install the app or alert user via APP REQUIRED, then fulfill the task inside the native app.)"
            )
        elif is_website_only:
            mobile_directive = (
                " (Category 3: Website-Only Protocol: This is a complex SaaS tool or desktop/web portal [e.g. Canva, Figma, GitHub, FBR, Nadra]. "
                "Directly route to the official URL via Chrome/web browser and fulfill the task on the web portal. Ignore mobile apps.)"
            )
        elif is_explicit_web:
            mobile_directive = (
                " (Direct Web Store Protocol: The target is an explicit website/URL. "
                "Stay inside Chrome/web browser, navigate to the target website via the address bar or search, and fulfill the order/task on the web store. "
                "STRICTLY FORBIDDEN to press HOME or BACK to exit to the launcher, and DO NOT search the launcher for mobile apps.)"
            )
        elif is_order_or_shopping:
            mobile_directive = (
                " (Category 2: Hybrid Web-Capable Protocol: Food Delivery [Foodpanda, KFC, McDonald's, Dominos], E-Commerce [Daraz, Amazon, Nike, Edenrobe], or Travel [Booking.com]. "
                "Check the mobile device first. If the mobile app is already installed on the phone, open the app directly. "
                "If verified that the app is NOT installed on the phone, DO NOT waste storage downloading from Play Store; "
                "instead fallback directly to Chrome/browser to fulfill the order on the official web store. "
                "Fast Discovery Strategy: On any shopping store/app, discover products fast using either: "
                "1) In-Store Search Bar (🔍): type product name and press ENTER, OR "
                "2) Navigation Bar / Category Tabs / Hamburger Menu (☰) / Filters: directly tap matching category [e.g. Fragrances, Men, Women, Shoes, Beauty]. "
                "When added to cart, tap Checkout directly; NEVER press BACK on cart or checkout.)"
            )
        else:
            mobile_directive = (
                " (General Mobile Task: Check if the target application is installed on the device and open it directly. Execute the requested action inside the app, verify the resulting screen state, and complete the goal.)"
            )

        if "Protocol:" not in user_prompt_text:
            user_prompt_text = f"{user_prompt_text}{mobile_directive}"

        if intent == TaskIntent.NEW_TASK and not is_resume_prompt:
            # If Chrome is already active, handle appropriately based on task category
            if is_chrome_active:
                if is_strictly_mobile or is_local_utility or is_messaging_or_comm or is_media_or_streaming:
                    return f"{user_prompt_text} (Note: Although Chrome is currently open, this task strictly requires the native mobile app on the phone. Press HOME to exit Chrome and check if the native app is installed on the device.)"
                elif is_explicit_web or is_website_only:
                    return f"{user_prompt_text} (Note: Chrome is already open in foreground. Stay inside Chrome and do NOT press HOME.)"
                else:
                    return f"{user_prompt_text} (Note: Chrome is open in foreground. If the native mobile app is already installed on the phone, open it; otherwise stay inside Chrome to fulfill via the official website to save storage.)"
            return user_prompt_text

        context_block = self._build_context_block(memory)
        continuity_instruction = self._build_continuity_instruction(
            intent, memory, is_resume=is_resume_prompt, substantive_goal=clean_substantive
        )

        enriched_goal = f"""[SESSION CONTEXT & MULTI-TURN MEMORY]
{context_block}

USER REQUEST:
{user_prompt_text}

EXECUTION DIRECTIVE:
{continuity_instruction}
"""
        logger.info(f"GoalEnricher: Successfully enriched goal for intent '{intent.value}' (is_resume={is_resume_prompt})")
        return enriched_goal.strip()

    def _build_context_block(self, memory: ConversationMemory) -> str:
        parts = []

        # Current active app
        if memory.working_memory.current_app:
            parts.append(f"• Active App: {memory.working_memory.current_app}")

        # Current screen type
        if memory.working_memory.current_screen:
            parts.append(f"• Current Screen Type: {memory.working_memory.current_screen}")

        # Last search query
        if memory.working_memory.last_search_query:
            parts.append(f"• Active Search Query: '{memory.working_memory.last_search_query}'")

        # Barrier or Clarification context if previously active
        if memory.working_memory.barrier_type == "CLARIFICATION":
            reason = memory.working_memory.barrier_reason or "Mandatory parameter clarification"
            parts.append(
                f"• User Clarification Response: The user was previously asked: '{reason}'. "
                f"The user has now answered: '{memory.conversation_history[-1].content if memory.conversation_history else ''}'. "
                f"Use this exact user response to select or fill the required option on screen and proceed."
            )
        elif memory.working_memory.barrier_type:
            parts.append(f"• Previous Screen State: User resolved {memory.working_memory.barrier_type} barrier on phone. Proceed with next step directly.")

        # Visible entities on screen
        entities = memory.working_memory.visible_entities
        if entities:
            parts.append("• Visible Elements / Items on Screen:")
            for i, entity in enumerate(entities[:15], 1):
                price_str = f" [Price: {entity.price}]" if entity.price else ""
                elem_str = f" [ID: {entity.element_id}]" if entity.element_id else ""
                parts.append(f"   {i}. \"{entity.name}\"{price_str}{elem_str}")

        # Recent conversation turns
        recent_turns = memory.conversation_history[-4:]
        if recent_turns:
            parts.append("• Recent Conversation Flow:")
            for turn in recent_turns:
                parts.append(f"   {turn.role.upper()}: {turn.content[:150]}")

        return "\n".join(parts) if parts else "No active screen context available."

    def _build_continuity_instruction(
        self,
        intent: TaskIntent,
        memory: ConversationMemory,
        is_resume: bool = False,
        substantive_goal: str | None = None,
    ) -> str:
        if is_resume and substantive_goal:
            return (
                f"CRITICAL RESUME DIRECTIVE: The user has completed the login/barrier on their phone to fulfill their original goal: '{substantive_goal}'.\n"
                f"- The target application/browser is already open and authenticated on screen.\n"
                f"- STRICTLY FORBIDDEN to press HOME or BACK to exit the app or browser.\n"
                f"- Immediately proceed to execute the user's substantive task: '{substantive_goal}' (e.g. locate the search bar, search for the item, select it, add to cart, or proceed to checkout).\n"
                f"- NEVER stop with 'no specific action requested' when resuming a task! Fulfill '{substantive_goal}'!"
            )
        if intent == TaskIntent.CONTINUE_ON_SCREEN:
            return (
                "CRITICAL: The target item/content is ALREADY visible on the active screen.\n"
                "- Do NOT press the HOME button or BACK button (STRICTLY FORBIDDEN to exit).\n"
                "- Do NOT relaunch or reopen the application.\n"
                "- Do NOT perform a fresh search if the item is already listed.\n"
                "- Locate the requested item from the current screen and tap/select it directly."
            )
        elif intent == TaskIntent.REFINE_SEARCH:
            return (
                "CRITICAL: Stay within the currently open application/browser.\n"
                "- STRICTLY FORBIDDEN to press HOME or BACK to exit the app.\n"
                "- Locate the search bar or filter buttons on the current screen to apply the new query/filter."
            )
        elif intent == TaskIntent.NAVIGATE_DEEPER:
            return (
                "CRITICAL: Continue forward in the active flow (e.g. Product Page / Cart / Checkout).\n"
                "- STRICTLY FORBIDDEN to press HOME or BACK to exit the app or return to launcher.\n"
                "- Find the relevant action button (such as 'Add to Cart', 'Buy Now', 'Proceed to Checkout') and interact with it."
            )
        elif intent == TaskIntent.QUERY_CONTEXT:
            return (
                "CRITICAL: This is an informational inquiry about the active screen.\n"
                "- Read and analyze the visible elements and context to answer the user's question accurately."
            )
        return "Proceed with the user's instruction."
