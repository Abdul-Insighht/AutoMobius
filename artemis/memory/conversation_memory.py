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

"""Multi-turn conversational memory and session entity models."""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field


class ConversationTurn(BaseModel):
    """Represents a single turn in a multi-turn conversation."""

    role: Literal["user", "assistant", "system"]
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)
    screen_state: dict[str, Any] | None = None
    intent: str | None = None


class ScreenEntity(BaseModel):
    """A semantic entity visible on the phone screen (product, button, list item, etc.)."""

    name: str
    price: str | None = None
    category: str | None = None
    position_index: int = 0
    bounds: Any | None = None
    element_id: str | None = None
    extra_details: dict[str, Any] = Field(default_factory=dict)


class WorkingMemory(BaseModel):
    """Ephemeral active working memory representing the device UI state and context."""

    current_app: str | None = None  # Package name or app label e.g., 'com.amazon.mShop'
    current_screen: str | None = None  # e.g., 'search_results', 'product_detail', 'sign_in', 'captcha'
    visible_entities: list[ScreenEntity] = Field(default_factory=list)
    last_action: str | None = None
    last_search_query: str | None = None
    navigation_stack: list[str] = Field(default_factory=list)
    barrier_type: str | None = None  # 'SIGN_IN', 'CAPTCHA', 'OTP', 'PASSWORD', 'PAYMENT'
    barrier_reason: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    last_updated: datetime = Field(default_factory=datetime.now)


class ConversationMemory(BaseModel):
    """Persistent multi-turn memory attached to a MobileSession."""

    session_id: str
    thread_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    turn_count: int = 0
    conversation_history: list[ConversationTurn] = Field(default_factory=list)
    working_memory: WorkingMemory = Field(default_factory=WorkingMemory)
    entity_cache: dict[str, ScreenEntity] = Field(default_factory=dict)
    max_history_turns: int = 30
    max_cached_entities: int = 100

    def __init__(self, **data: Any):
        super().__init__(**data)
        # Attempt to load persistent memory from disk if history is empty
        if not self.conversation_history:
            self._load_from_disk()

    def _get_persistence_path(self) -> Any:
        try:
            from pathlib import Path
            from artemis.config import settings
            base_dir = Path(settings.TRACES_PATH)
            base_dir.mkdir(parents=True, exist_ok=True)
            return base_dir / "active_conversation_memory.json"
        except Exception:
            return None

    def _save_to_disk(self) -> None:
        try:
            path = self._get_persistence_path()
            if not path:
                return
            data = {
                "turn_count": self.turn_count,
                "working_memory": self.working_memory.model_dump(mode="json"),
                "conversation_history": [t.model_dump(mode="json") for t in self.conversation_history[-15:]],
            }
            import json
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _load_from_disk(self) -> None:
        try:
            path = self._get_persistence_path()
            if not path or not path.exists():
                return
            import json
            raw = json.loads(path.read_text(encoding="utf-8"))
            if "conversation_history" in raw and raw["conversation_history"]:
                for item in raw["conversation_history"]:
                    self.conversation_history.append(ConversationTurn(**item))
                self.turn_count = raw.get("turn_count", len(self.conversation_history))
            if "working_memory" in raw and raw["working_memory"]:
                self.working_memory = WorkingMemory(**raw["working_memory"])
        except Exception:
            pass

    def add_user_turn(self, content: str) -> ConversationTurn:
        """Record an incoming user message."""
        self.turn_count += 1
        turn = ConversationTurn(
            role="user",
            content=content,
            timestamp=datetime.now(),
        )
        self.conversation_history.append(turn)
        self._trim_history()
        self._save_to_disk()
        return turn

    def add_assistant_turn(
        self,
        content: str,
        screen_state: dict[str, Any] | None = None,
        intent: str | None = None,
    ) -> ConversationTurn:
        """Record an assistant response/outcome."""
        turn = ConversationTurn(
            role="assistant",
            content=content,
            timestamp=datetime.now(),
            screen_state=screen_state,
            intent=intent,
        )
        self.conversation_history.append(turn)
        self._trim_history()
        self._save_to_disk()
        return turn

    def update_screen_entities(
        self,
        entities: list[ScreenEntity],
        app_name: str | None = None,
        screen_type: str | None = None,
        search_query: str | None = None,
        barrier_type: str | None = None,
        barrier_reason: str | None = None,
        missing_fields: list[str] | None = None,
    ) -> None:
        """Update visible entities and working memory."""
        self.working_memory.visible_entities = entities
        self.working_memory.last_updated = datetime.now()
        self.working_memory.barrier_type = barrier_type
        self.working_memory.barrier_reason = barrier_reason
        if missing_fields is not None:
            self.working_memory.missing_fields = missing_fields
        elif barrier_type is None:
            self.working_memory.missing_fields = []
        if app_name:
            if self.working_memory.current_app and self.working_memory.current_app != app_name:
                self.working_memory.navigation_stack.append(self.working_memory.current_app)
            self.working_memory.current_app = app_name
        if screen_type:
            self.working_memory.current_screen = screen_type
        if search_query:
            self.working_memory.last_search_query = search_query

        # Update entity cache
        for e in entities:
            clean_key = e.name.strip().lower()
            if clean_key:
                self.entity_cache[clean_key] = e

        # Bound entity cache size
        if len(self.entity_cache) > self.max_cached_entities:
            keys = list(self.entity_cache.keys())
            for k in keys[: len(keys) - self.max_cached_entities]:
                del self.entity_cache[k]

        self._save_to_disk()

    def is_follow_up(self) -> bool:
        """Check if this is a follow-up turn in an active app context."""
        return (
            len(self.conversation_history) > 0
            or self.working_memory.current_app is not None
            or len(self.working_memory.visible_entities) > 0
            or self.working_memory.barrier_type is not None
            or bool(self.get_last_substantive_goal())
        )

    def get_recent_history(self, last_n: int = 6) -> str:
        """Format recent conversation turns for LLM prompts."""
        recent = self.conversation_history[-last_n:]
        if not recent:
            return "No prior conversation history."
        lines = []
        for turn in recent:
            lines.append(f"{turn.role.upper()}: {turn.content}")
        return "\n".join(lines)

    def _get_fallback_goal_from_db(self) -> str | None:
        """Fallback to data_engine.db sessions table if in-memory history is empty or reconnected."""
        try:
            import sqlite3
            import re
            from pathlib import Path
            from artemis.config import settings
            db_path = settings.DATA_ENGINE_DB_PATH
            if not Path(db_path).exists():
                return None
            conn = sqlite3.connect(db_path, timeout=5.0)
            c = conn.cursor()
            rows = c.execute(
                "SELECT initial_goal FROM sessions ORDER BY start_time DESC LIMIT 15"
            ).fetchall()
            conn.close()

            resume_keywords = {
                "continue", "done", "proceed", "next", "ho gaya", "kar liya", "logged in",
                "signed in", "aage", "chalo", "submit", "enter kiya", "add kar diya",
                "fill kar diya", "login ho gaya", "login kar liya", "yes", "ok", "okay",
                "go ahead", "start", "run"
            }
            for (raw_goal,) in rows:
                if not raw_goal:
                    continue
                # Strip any protocol tags
                clean = re.sub(r"\(.*?(?:Protocol|Mandatory|Universal).*?\)", "", raw_goal).strip()
                clean_lower = clean.lower()
                if clean_lower in resume_keywords or any(clean_lower == k or clean_lower.startswith(f"{k} ") for k in resume_keywords):
                    continue
                if clean:
                    return clean
        except Exception:
            pass
        return None

    def get_last_substantive_goal(self) -> str | None:
        """Find the most recent user goal that wasn't just a resume/continuation signal."""
        resume_keywords = {
            "continue", "done", "proceed", "next", "ho gaya", "kar liya", "logged in",
            "signed in", "aage", "chalo", "submit", "enter kiya", "add kar diya",
            "fill kar diya", "login ho gaya", "login kar liya", "yes", "ok", "okay",
            "go ahead", "start", "run"
        }
        for turn in reversed(self.conversation_history):
            if turn.role == "user":
                content_clean = turn.content.strip().lower()
                if content_clean in resume_keywords or any(content_clean == k or content_clean.startswith(f"{k} ") for k in resume_keywords):
                    continue
                return turn.content.strip()

        # Fallback to persistent DB if not found in current memory turns
        return self._get_fallback_goal_from_db()

    def reset_working_memory(self) -> None:
        """Reset the working memory when switching to a completely new task/app."""
        self.working_memory = WorkingMemory()
        self.entity_cache.clear()
        self._save_to_disk()

    def _trim_history(self) -> None:
        if len(self.conversation_history) > self.max_history_turns:
            self.conversation_history = self.conversation_history[-self.max_history_turns :]
