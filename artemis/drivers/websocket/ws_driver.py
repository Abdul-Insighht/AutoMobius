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

"""WebSocket-based device driver for Artemis Mobile Mode.

This driver implements the full ``BaseDeviceDriver`` interface but
communicates with the Android device over a WebSocket connection
instead of ADB.  The phone runs the upgraded Artemis Accessibility
Helper app which receives commands over the same WebSocket and
executes them locally via ``GestureController`` / ``HierarchyDumper``.

Each driver method:
  1. Builds a JSON command (matching CommandServer.java's protocol).
  2. Sends it to the phone over the WebSocket.
  3. Awaits the phone's JSON response via an ``asyncio.Future``.
  4. Parses and returns the result.
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from artemis.drivers.base import BaseDeviceDriver, KeyCode, ScreenData, SwipeDirection
from artemis.utils.logger import get_logger

logger = get_logger(__name__)

# Android keycode string → action name mapping for the ``global`` command.
_GLOBAL_ACTION_MAP: dict[str, str] = {
    "home": "home",
    "back": "back",
    "4": "back",
    "3": "home",
    "keycode_back": "back",
    "keycode_home": "home",
    "app_switch": "recents",
    "power": "power",
    "quick_settings": "quick_settings",
    "notifications": "notifications",
}


class WebSocketDeviceDriver(BaseDeviceDriver):
    """Device driver that communicates with the phone via a WebSocket connection.

    The ``ws_send`` callable and ``pending_futures`` dict are injected by the
    WebSocket gateway.  ``ws_send`` pushes a JSON string to the phone;
    ``pending_futures`` is a shared dict mapping ``request_id`` → ``asyncio.Future``
    that gets resolved when the phone sends back a matching response.
    """

    def __init__(
        self,
        *,
        device_id: str,
        ws_send: Any,
        pending_futures: dict[str, asyncio.Future],
        width: int = 1080,
        height: int = 2400,
        command_timeout: float = 30.0,
    ):
        self._device_id = device_id
        self._ws_send = ws_send
        self._pending_futures = pending_futures
        self._width = width
        self._height = height
        self._command_timeout = command_timeout
        self._is_cancelled = False

    # ── Properties ────────────────────────────────────────────────────────

    @property
    def device_id(self) -> str:
        return self._device_id

    @property
    def screen_size(self) -> tuple[int, int]:
        return (self._width, self._height)

    @property
    def is_cancelled(self) -> bool:
        return self._is_cancelled

    def cancel_all(self) -> None:
        """Immediately abort all pending and subsequent commands."""
        self._is_cancelled = True
        for fut in list(self._pending_futures.values()):
            if not fut.done():
                fut.cancel()
        self._pending_futures.clear()

    def reset_cancellation(self) -> None:
        """Reset cancellation state for a new task."""
        self._is_cancelled = False

    # ── Internal helpers ──────────────────────────────────────────────────

    async def _send_command(
        self,
        msg_type: str,
        *,
        cmd: str | None = None,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Send a command to the phone and await its response.

        Returns the parsed JSON response dict.  Raises ``TimeoutError`` if
        the phone does not respond within *timeout* seconds.
        """
        if self._is_cancelled:
            logger.info(f"🚫 Refusing command '{msg_type}/{cmd}' — session is cancelled.")
            return {"success": False, "error": "Session cancelled"}

        request_id = uuid.uuid4().hex[:12]
        future: asyncio.Future[dict[str, Any]] = asyncio.get_event_loop().create_future()
        self._pending_futures[request_id] = future

        payload: dict[str, Any] = {
            "type": msg_type,
            "request_id": request_id,
        }
        if cmd is not None:
            payload["cmd"] = cmd
        if params:
            payload["params"] = params

        try:
            await self._ws_send(json.dumps(payload))
            response = await asyncio.wait_for(
                future,
                timeout=timeout or self._command_timeout,
            )
            return response
        except TimeoutError:
            logger.error(
                f"WebSocket command timed out: type={msg_type} cmd={cmd} "
                f"request_id={request_id}"
            )
            return {"success": False, "error": "Command timed out"}
        except asyncio.CancelledError:
            logger.info(f"🛑 WebSocket command cancelled: type={msg_type} cmd={cmd}")
            raise
        finally:
            self._pending_futures.pop(request_id, None)

    async def _execute_action(
        self,
        cmd: str,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Shorthand to send an ``execute_action`` command."""
        return await self._send_command(
            "execute_action", cmd=cmd, params=params, timeout=timeout
        )

    # ── BaseDeviceDriver implementation ───────────────────────────────────

    async def connect(self) -> None:
        """Verify the phone is responsive over WebSocket."""
        resp = await self._execute_action("ping", timeout=10.0)
        if resp.get("success"):
            logger.info(
                f"WebSocket device '{self._device_id}' connected — "
                f"helper v{resp.get('version_name', '?')}"
            )
        else:
            logger.warning(
                f"WebSocket ping to device '{self._device_id}' failed: "
                f"{resp.get('error', 'unknown')}"
            )

    async def disconnect(self) -> None:
        """Nothing to clean up — the gateway owns the WebSocket lifetime."""

    async def get_screen_data(self, skip_settling: bool = False) -> ScreenData:
        """Request a screen snapshot from the phone."""
        if not skip_settling:
            await asyncio.sleep(0.05)

        resp = await self._send_command(
            "request_screen",
            params={"fields": "xml,screenshot"},
            timeout=self._command_timeout,
        )

        screenshot_b64 = resp.get("screenshot_base64") or resp.get("screenshot", "")
        xml = resp.get("xml")
        elements = resp.get("elements", [])
        w = resp.get("width", self._width)
        h = resp.get("height", self._height)

        # Update cached dimensions
        if isinstance(w, int) and w > 0:
            self._width = w
        if isinstance(h, int) and h > 0:
            self._height = h

        if not screenshot_b64:
            # 1x1 transparent PNG fallback
            screenshot_b64 = (
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ"
                "AAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
            )

        screenshot_bytes = base64.b64decode(screenshot_b64)

        # Parse elements from XML if needed
        if xml and not elements:
            try:
                from artemis.clients.ui_automator_client import (
                    _parse_hierarchy_xml_to_elements,
                )

                elements = _parse_hierarchy_xml_to_elements(xml)
            except Exception:
                elements = []

        # Apply the standard UI filter
        try:
            from artemis.utils.ui_filter import filter_ui_hierarchy

            elements = filter_ui_hierarchy(
                elements, screen_width=self._width, screen_height=self._height
            )
        except Exception:
            pass

        return ScreenData(
            screenshot_bytes=screenshot_bytes,
            screenshot_base64=screenshot_b64,
            ui_hierarchy_xml=xml,
            ui_elements=elements,
            width=self._width,
            height=self._height,
            timestamp=time.time(),
            platform="android",
        )

    async def tap(
        self,
        x: int,
        y: int,
        duration_ms: int = 100,
        times: int = 1,
        delay_ms: int = 100,
    ) -> bool:
        if duration_ms >= 500:
            return await self.long_press(x, y, duration_ms)
        if times > 1:
            for i in range(times):
                if i > 0:
                    await asyncio.sleep(delay_ms / 1000.0)
                resp = await self._execute_action(
                    "tap", {"x": x, "y": y, "timeout": 1500}
                )
                if not resp.get("success", False):
                    return False
            return True

        resp = await self._execute_action("tap", {"x": x, "y": y, "timeout": 1500})
        return resp.get("success", False)

    async def long_press(self, x: int, y: int, duration_ms: int = 1000) -> bool:
        resp = await self._execute_action(
            "long_press", {"x": x, "y": y, "duration": duration_ms}
        )
        return resp.get("success", False)

    async def swipe(
        self,
        start_x: int,
        start_y: int,
        end_x: int,
        end_y: int,
        duration_ms: int = 800,
    ) -> bool:
        resp = await self._execute_action(
            "swipe",
            {
                "x1": start_x,
                "y1": start_y,
                "x2": end_x,
                "y2": end_y,
                "duration": duration_ms,
            },
        )
        return resp.get("success", False)

    async def swipe_direction(
        self,
        direction: SwipeDirection | Literal["up", "down", "left", "right"],
        duration_ms: int = 800,
    ) -> bool:
        dir_str = str(direction).lower()
        mid_x = int(self._width * 0.6)
        mid_y = self._height // 2

        if dir_str == "up":
            return await self.swipe(
                mid_x, int(self._height * 0.7),
                mid_x, int(self._height * 0.3),
                duration_ms,
            )
        elif dir_str == "down":
            return await self.swipe(
                mid_x, int(self._height * 0.3),
                mid_x, int(self._height * 0.7),
                duration_ms,
            )
        elif dir_str == "left":
            return await self.swipe(
                int(self._width * 0.75), mid_y,
                int(self._width * 0.25), mid_y,
                duration_ms,
            )
        elif dir_str == "right":
            return await self.swipe(
                int(self._width * 0.25), mid_y,
                int(self._width * 0.75), mid_y,
                duration_ms,
            )
        return False

    async def input_text(self, text: str, clear_existing: bool = True) -> bool:
        resp = await self._execute_action(
            "type", {"text": text, "append": False}
        )
        if resp.get("success", False):
            return True

        # Resilient fallback: wait 150ms and retry, or load clipboard
        logger.warning(f"WebSocket 'type' action returned false for '{text}'. Retrying...")
        await asyncio.sleep(0.15)
        resp2 = await self._execute_action(
            "type", {"text": text, "append": False}
        )
        if resp2.get("success", False):
            return True

        # Best effort: ensure text is in system clipboard so paste or recovery is possible
        try:
            await self._execute_action("clipboard", {"text": text})
        except Exception:
            pass
        return False

    async def press_key(self, key: KeyCode | str | int) -> bool:
        key_str = str(key).lower().replace("keycode.", "")
        action = _GLOBAL_ACTION_MAP.get(key_str, key_str)
        resp = await self._execute_action("global", {"action": action})
        return resp.get("success", False)

    async def launch_app(self, package_name: str) -> bool:
        resp = await self._execute_action(
            "launch_app", {"package": package_name}
        )
        if resp.get("success", False):
            return True
        # If the command was sent and acknowledged without error
        return resp.get("error") is None

    async def stop_app(self, package_name: str) -> bool:
        resp = await self._execute_action(
            "stop_app", {"package": package_name}
        )
        return resp.get("success", False)

    async def get_current_package(self) -> str | None:
        resp = await self._execute_action("ping")
        return resp.get("package")

    async def execute_shell(self, command: str, timeout_seconds: float = 15.0) -> str:
        """Shell execution is not available in mobile WebSocket mode.

        Some agent tools invoke ``execute_shell`` for lightweight device
        queries (battery, installed packages, etc.).  In mobile mode
        these are delegated to the phone's accessibility helper which
        can optionally execute them.  Return a descriptive message if
        the phone does not support the command.
        """
        resp = await self._execute_action(
            "shell", {"command": command}, timeout=timeout_seconds
        )
        if resp.get("success"):
            return resp.get("output", "")
        return f"[WebSocket mode] Shell command not supported: {command}"

    async def start_video_recording(self, output_dir: Path | None = None) -> None:
        """Video recording is not supported in WebSocket mobile mode.

        The phone does not stream video to the cloud.  Screen state is
        captured as still snapshots per agent step.
        """
        logger.info(
            "Video recording is not available in WebSocket mobile mode — "
            "screen state is captured as snapshots per step."
        )

    async def stop_video_recording(self) -> str | None:
        """No-op in WebSocket mode; see ``start_video_recording``."""
        return None
