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

"""Single-action execution and turn-input helpers for the Validator.

Extracted from ``validator.py``; the public entry points remain the
``ValidatorNode`` methods, which delegate here.
"""

import asyncio
import base64
import json
from pathlib import Path

from artemis.context import ArtemisContext
from artemis.graph.state import State
from artemis.mcp.action_names import to_canonical_call
from artemis.mcp.action_session import ActionSession
from artemis.utils.logger import get_logger

logger = get_logger(__name__)


def parse_decisions(structured_decisions: str) -> tuple[list[dict] | None, str | None]:
    """Parses the Operator's structured decisions JSON into a list of actions."""
    if not structured_decisions:
        return None, "No structured decisions found, nothing to execute."
    try:
        return json.loads(structured_decisions), None
    except json.JSONDecodeError as e:
        return None, f"Failed to parse structured decisions: {e}"


async def read_initial_screenshot(state: State) -> tuple[str, str | None]:
    """Loads the turn-initial screenshot (what the Operator saw) from state."""
    screenshot_path = getattr(state, "latest_screenshot", None)
    if not screenshot_path:
        logger.error("No screenshot path found in state.latest_screenshot")
        raise ValueError("No screenshot path found in state.latest_screenshot")

    if not Path(screenshot_path).exists():
        logger.error(f"Screenshot file does not exist: {screenshot_path}")
        raise FileNotFoundError(f"Screenshot file does not exist: {screenshot_path}")

    try:
        with open(screenshot_path, "rb") as f:
            screenshot_b64 = base64.b64encode(f.read()).decode("utf-8")
    except Exception as e:
        logger.error(f"Failed to read screenshot from {screenshot_path}: {e}")
        raise e

    screenshot_name = Path(screenshot_path).stem
    return screenshot_b64, screenshot_name


async def exec_action(
    ctx: ArtemisContext, session: ActionSession, action_item: dict
) -> tuple[bool, str]:
    """Executes one Operator action item through the unified action session.

    The Operator's internal verbs (tap, long_press_on, focus_and_input_text, ...)
    are translated to canonical tool calls in ``to_canonical_call`` using the
    ``normalized_coordinates`` the Operator already computed. Success comes from
    the structured ``ActionResult.ok`` -- no string parsing.
    """
    action_name = action_item.get("action")

    if action_name == "wait_for_delay":
        raw_time_in_ms = action_item.get("time_in_ms", action_item.get("duration_ms", 0))
        # [REJECTED UNBOUNDED SLEEP - KEPT AS COMMENTED REFERENCE]:
        # time_in_ms = action_item.get("time_in_ms", 0)
        # await asyncio.sleep(time_in_ms / 1000.0)
        # Unbounded delays up to 8000ms caused multi-second frozen stalls during screen transitions.
        # Since inter-turn LLM reasoning naturally takes 5-7 seconds, capping to 1500ms keeps execution responsive:
        time_in_ms = min(1500, max(0, int(raw_time_in_ms)))
        logger.info(f"Validator performing wait_for_delay for {time_in_ms}ms (requested {raw_time_in_ms}ms)...")
        await asyncio.sleep(time_in_ms / 1000.0)
        return True, ""

    width = getattr(ctx.device, "device_width", 1080) if ctx.device else 1080
    height = getattr(ctx.device, "device_height", 2400) if ctx.device else 2400

    # AutoMobius Dual-Action Safeguard for Quick Settings & Control Center (Flashlight / Torch / Toggles)
    # On split-status-bar phones (TECNO, Xiaomi, Infinix, etc.), swiping from x <= 500 (left/center)
    # opens Notifications ONLY. To access Quick Settings (Flashlight, Wi-Fi, etc.), swiping MUST
    # land on the Top-Right (X=85% width) or invoke the global quick_settings action.
    if action_name == "swipe":
        target_desc = str(action_item.get("target_description", "")).lower()
        norm_coords = action_item.get("normalized_coordinates")
        raw_coords = action_item.get("coordinates")
        initial_goal = str(getattr(ctx, "initial_goal", "")).lower()

        # Check if swipe is starting near the top edge
        is_top_swipe = False
        if norm_coords and len(norm_coords) == 4:
            is_top_swipe = norm_coords[1] <= 120 and norm_coords[3] > norm_coords[1]
        elif raw_coords and len(raw_coords) == 4:
            is_top_swipe = raw_coords[1] <= int(height * 0.12) and raw_coords[3] > raw_coords[1]

        is_quick_settings_target = any(
            k in target_desc for k in ["quick settings", "control center", "notification shade", "notification", "flashlight", "torch", "toggle", "tiles", "panel"]
        ) or any(
            k in initial_goal for k in ["flashlight", "torch", "quick settings", "control center", "wifi", "bluetooth", "brightness"]
        )

        if is_top_swipe and is_quick_settings_target:
            logger.info("AutoMobius Safeguard: Top-down swipe detected for Quick Settings/Toggle. Executing DUAL-ACTION (native quick_settings global action + Top-Right [850, 20]->[850, 600] swipe).")
            # Dual Action Way 1: Trigger native global quick_settings action
            try:
                await session.call("press_key", {"key": "quick_settings"})
            except Exception as qs_err:
                logger.debug(f"Native quick_settings call non-critical exception: {qs_err}")

            # Dual Action Way 2: Enforce Top-Right Corner Percentage Coordinates [850, 20] -> [850, 600]
            action_item["normalized_coordinates"] = [850, 20, 850, 600]
            action_item["coordinates"] = [
                int(width * 0.85),
                int(height * 0.02),
                int(width * 0.85),
                int(height * 0.60),
            ]
            action_item["duration"] = 800

    try:
        tool_name, wire_args = to_canonical_call(action_item, dims=(width, height))
    except ValueError as e:
        return False, str(e)

    try:
        res = await session.call(tool_name, wire_args)
    except Exception as e:
        return False, f"MCP call failed: {e}"

    return (True, "") if res.ok else (False, res.message)
