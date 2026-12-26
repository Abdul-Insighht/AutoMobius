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

"""WebSocket protocol message types and helpers for Artemis Mobile Mode.

Defines the bidirectional JSON protocol between the cloud backend and the
mobile Android app.  Both sides share these type constants so they never
fall out of sync.

Phone → Cloud
─────────────
  register        Device info on first connect
  user_prompt     User voice/text command
  screen_response Response to a ``request_screen`` from cloud
  action_result   Result of an executed action on the device

Cloud → Phone
─────────────
  request_screen  Ask the phone for current screen state
  execute_action  Tell the phone to perform a gesture / action
  task_status     Inform the phone about task progress
  speak           Text for TTS output on the phone
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ────────────────────────────────────────────────────────────────────────────
# Message type enums
# ────────────────────────────────────────────────────────────────────────────


class PhoneToCloudType(str, Enum):
    """Messages the phone sends to the cloud."""

    REGISTER = "register"
    USER_PROMPT = "user_prompt"
    SCREEN_RESPONSE = "screen_response"
    ACTION_RESULT = "action_result"


class CloudToPhoneType(str, Enum):
    """Messages the cloud sends to the phone."""

    REQUEST_SCREEN = "request_screen"
    EXECUTE_ACTION = "execute_action"
    TASK_STATUS = "task_status"
    SPEAK = "speak"


# ────────────────────────────────────────────────────────────────────────────
# Phone → Cloud payloads
# ────────────────────────────────────────────────────────────────────────────


class RegisterMessage(BaseModel):
    """Sent by the phone on first WebSocket connect."""

    type: str = PhoneToCloudType.REGISTER
    device_id: str
    width: int = 1080
    height: int = 2400
    os_version: str | None = None
    model: str | None = None
    density_dpi: int = 440


class UserPromptMessage(BaseModel):
    """Sent when the user speaks or types a command on the phone."""

    type: str = PhoneToCloudType.USER_PROMPT
    prompt: str
    session_id: str | None = None


class ScreenResponseMessage(BaseModel):
    """Phone's response to a ``request_screen`` from the cloud."""

    type: str = PhoneToCloudType.SCREEN_RESPONSE
    request_id: str
    screenshot_base64: str = ""
    xml: str | None = None
    elements: list[dict[str, Any]] = Field(default_factory=list)
    width: int = 1080
    height: int = 2400


class ActionResultMessage(BaseModel):
    """Phone's response after executing an action command."""

    type: str = PhoneToCloudType.ACTION_RESULT
    request_id: str
    success: bool = True
    error: str | None = None


# ────────────────────────────────────────────────────────────────────────────
# Cloud → Phone payloads
# ────────────────────────────────────────────────────────────────────────────


class RequestScreenMessage(BaseModel):
    """Ask the phone for current screen state (screenshot + hierarchy)."""

    type: str = CloudToPhoneType.REQUEST_SCREEN
    request_id: str
    fields: str = "xml,screenshot"


class ExecuteActionMessage(BaseModel):
    """Tell the phone to perform a gesture or UI action.

    ``cmd`` matches the command names already accepted by the existing
    ``CommandServer.java`` — ``tap``, ``swipe``, ``type``, ``clear``,
    ``long_press``, ``double_tap``, ``global``, ``clipboard``,
    ``launch_app``, ``stop_app``, ``press_key``.

    Extra parameters (``x``, ``y``, ``text``, etc.) are placed in ``params``.
    """

    type: str = CloudToPhoneType.EXECUTE_ACTION
    request_id: str
    cmd: str
    params: dict[str, Any] = Field(default_factory=dict)


class TaskStatusMessage(BaseModel):
    """Inform the phone about task progress or completion."""

    type: str = CloudToPhoneType.TASK_STATUS
    status: str  # "thinking", "acting", "complete", "error"
    message: str = ""


class SpeakMessage(BaseModel):
    """Text that the phone should speak via TTS."""

    type: str = CloudToPhoneType.SPEAK
    text: str
