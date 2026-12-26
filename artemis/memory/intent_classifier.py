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

"""Intent classification engine for multi-turn mobile interactions."""

from enum import Enum
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from artemis.memory.conversation_memory import ConversationMemory
from artemis.services.llm import acomplete, get_llm
from artemis.utils.logger import get_logger

logger = get_logger(__name__)


class TaskIntent(str, Enum):
    """Categorized intent for incoming user requests."""

    CONTINUE_ON_SCREEN = "CONTINUE_ON_SCREEN"  # Act on something currently visible on screen
    REFINE_SEARCH = "REFINE_SEARCH"            # Modify or filter the current search/list
    NAVIGATE_DEEPER = "NAVIGATE_DEEPER"        # Proceed with next step in current flow (Add to cart, Buy now)
    QUERY_CONTEXT = "QUERY_CONTEXT"            # Informational question about visible items/screen
    NEW_TASK = "NEW_TASK"                      # Completely new app or unrelated task


SYSTEM_PROMPT = """You are an Intent Classifier for a mobile AI assistant.
Your task is to classify whether the user's latest message is a follow-up action on the current mobile screen/app or a completely new, unrelated task.

Intent Categories:
1. CONTINUE_ON_SCREEN: The user refers to an item, product, button, or content currently visible on the screen.
   Examples: "Dawn bread select karo", "Click on the second item", "Tap on the red shoes", "Open this one", "Select 250 rs bread"
2. REFINE_SEARCH: The user wants to filter, sort, or refine the active search within the current app.
   Examples: "Under 250 wali dikhao", "Sort by price low to high", "Search for milk instead"
3. NAVIGATE_DEEPER: The user wants to take the next sequential action on the active page (e.g., buying, adding to cart, checking out).
   Examples: "Add to cart", "Buy now", "Proceed to checkout", "Submit this form"
4. QUERY_CONTEXT: The user is asking a question about the items or information visible on screen without requesting navigation.
   Examples: "What is the price of Dawn bread?", "How many items are shown?", "Is free delivery available?"
5. NEW_TASK: The user wants to start a completely different task, open a different app, or do something unrelated to the active screen.
   Examples: "Open WhatsApp and send message", "Check weather", "Go to phone settings", "Call John"

Reply with ONLY the intent name (e.g. CONTINUE_ON_SCREEN, REFINE_SEARCH, NAVIGATE_DEEPER, QUERY_CONTEXT, or NEW_TASK) and optionally a one-line explanation.
Format:
INTENT: <INTENT_NAME>
REASON: <Brief reasoning>
"""


class IntentClassifier:
    """Classifies user requests within the context of active session memory."""

    def __init__(self, ctx: Any = None):
        self.ctx = ctx

    async def classify(self, user_prompt: str, memory: ConversationMemory) -> TaskIntent:
        """Classify the incoming prompt given session memory."""
        prompt_lower = re.sub(r"[.!?,]+$", "", user_prompt.strip().lower()).strip()
        if not prompt_lower:
            return TaskIntent.NEW_TASK
        resume_keywords = [
            "continue", "done", "logged in", "signed in", "login ho gaya",
            "ho gaya", "proceed", "aage barho", "aage chalo", "kar liya", "login kar liya",
            "ok", "okay", "yes", "go ahead", "start", "run", "resume"
        ]
        if any(k == prompt_lower or prompt_lower.startswith(f"{k} ") for k in resume_keywords):
            logger.info(f"IntentClassifier: User confirmed barrier resolution '{user_prompt}' -> NAVIGATE_DEEPER")
            return TaskIntent.NAVIGATE_DEEPER

        # Fast rule 2: If it's the very first turn or no working memory exists, it's a NEW_TASK
        if not memory.is_follow_up():
            logger.info("IntentClassifier: First turn or empty memory -> NEW_TASK")
            return TaskIntent.NEW_TASK

        # Fast rule 2.5: Check for explicit new store, app, or substantive new purchase
        known_stores_or_apps = [
            "priceoye", "daraz", "amazon", "youtube", "play store", "chrome",
            "google", "kfc", "mcdonald", "dominos", "foodpanda", "indrive",
            "careem", "uber", "bykea", "whatsapp", "settings", "calculator"
        ]
        has_explicit_store = any(store in prompt_lower for store in known_stores_or_apps)
        has_new_task_prefix = any(prompt_lower.startswith(prefix) for prefix in [
            "i want to buy", "i want to order", "i want to search", "i want to open",
            "buy ", "order ", "search ", "open ", "launch ", "find ", "kharidna"
        ])
        if has_explicit_store or (has_new_task_prefix and any(sep in prompt_lower for sep in [" from ", " on ", " in "])):
            logger.info(f"IntentClassifier: Explicit new task/store in '{user_prompt}' -> NEW_TASK")
            return TaskIntent.NEW_TASK

        # Fast rule 3: Check for explicit flow progression keywords (Cart / Buy / Checkout) on CURRENT item
        cart_progression_keywords = [
            "add to cart", "cart me", "cart", "buy now", "checkout",
            "proceed to buy", "order now", "place order", "kharid lo"
        ]
        if any(k in prompt_lower for k in cart_progression_keywords):
            # Only match if user is not launching a brand new purchase for another product
            if not has_new_task_prefix or "this" in prompt_lower or "it" in prompt_lower:
                logger.info(f"IntentClassifier: Matched flow progression in '{user_prompt}' -> NAVIGATE_DEEPER")
                return TaskIntent.NAVIGATE_DEEPER

        # Fast rule 3: Check for search filter / refine keywords
        filter_keywords = ["under ", "less than ", "filter by", "sort by", "cheapest", "sasta"]
        if any(k in prompt_lower for k in filter_keywords):
            logger.info(f"IntentClassifier: Matched search filter in '{user_prompt}' -> REFINE_SEARCH")
            return TaskIntent.REFINE_SEARCH

        # Fast rule 4: Check if any visible product entity name appears in the prompt
        matched_entity = False
        for entity in memory.working_memory.visible_entities:
            entity_name_lower = entity.name.lower()
            if len(entity_name_lower) > 3 and entity_name_lower in prompt_lower:
                matched_entity = True
                break
            # Also check individual distinctive words of entity (length > 3)
            words = [w for w in entity_name_lower.split() if len(w) > 3]
            if any(w in prompt_lower for w in words):
                matched_entity = True
                break

        if matched_entity:
            logger.info(f"IntentClassifier: Matched visible entity in '{user_prompt}' -> CONTINUE_ON_SCREEN")
            return TaskIntent.CONTINUE_ON_SCREEN

        # Deep classification via LLM
        try:
            visible_names = [e.name for e in memory.working_memory.visible_entities[:10]]
            entities_str = ", ".join(f"'{name}'" for name in visible_names) if visible_names else "None listed"

            user_msg = f"""ACTIVE CONTEXT:
- Current App: {memory.working_memory.current_app or 'Unknown'}
- Current Screen Type: {memory.working_memory.current_screen or 'Unknown'}
- Last Search Query: {memory.working_memory.last_search_query or 'None'}
- Visible Items/Buttons: {entities_str}

RECENT TURNS:
{memory.get_recent_history(last_n=4)}

LATEST USER MESSAGE: "{user_prompt}"

Determine the INTENT for the latest user message."""

            llm = get_llm(self.ctx, "planner") if self.ctx else None
            if llm is None:
                # Fallback rule when LLM is unavailable
                return self._fallback_rule_classify(prompt_lower, memory)

            messages = [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=user_msg),
            ]
            response = await acomplete(llm, messages)
            content = getattr(response, "content", "")
            if isinstance(content, list):
                content = " ".join(
                    item.get("text", "") if isinstance(item, dict) else str(item)
                    for item in content
                )

            # Parse intent from response
            match = re.search(r"INTENT:\s*([A-Z_]+)", str(content), re.IGNORECASE)
            if match:
                parsed_intent = match.group(1).upper().strip()
                for intent in TaskIntent:
                    if intent.value == parsed_intent:
                        logger.info(f"IntentClassifier: LLM classified as {intent.value}")
                        return intent

            # Direct string search in LLM output
            for intent in TaskIntent:
                if intent.value in str(content).upper():
                    logger.info(f"IntentClassifier: Found {intent.value} in LLM output")
                    return intent

        except Exception as e:
            logger.warning(f"IntentClassifier LLM call failed: {e}; falling back to heuristic")

        return self._fallback_rule_classify(prompt_lower, memory)

    def _fallback_rule_classify(self, prompt_lower: str, memory: ConversationMemory) -> TaskIntent:
        """Heuristic fallback for intent classification."""
        cart_buy_keywords = ["add to cart", "cart", "buy", "buy now", "checkout", "order", "purchase", "kharid", "order karo"]
        if any(k in prompt_lower for k in cart_buy_keywords):
            return TaskIntent.NAVIGATE_DEEPER

        filter_keywords = ["under", "filter", "sort", "less than", "greater than", "cheapest", "sasta", "mehenga", "price"]
        if any(k in prompt_lower for k in filter_keywords):
            return TaskIntent.REFINE_SEARCH

        select_keywords = ["select", "click", "tap", "open", "first", "second", "third", "pehla", "dosra", "yeh", "isko"]
        if any(k in prompt_lower for k in select_keywords):
            return TaskIntent.CONTINUE_ON_SCREEN

        question_keywords = ["what", "how much", "kitne", "price", "kya", "batao", "show info"]
        if any(prompt_lower.startswith(k) for k in question_keywords):
            return TaskIntent.QUERY_CONTEXT

        # Default if active app exists: CONTINUE_ON_SCREEN
        if memory.working_memory.current_app:
            return TaskIntent.CONTINUE_ON_SCREEN

        return TaskIntent.NEW_TASK
