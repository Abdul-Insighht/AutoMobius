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

"""Unit tests for Universal Ad & Popup detector and auto-dismiss utility."""

import pytest
from artemis.utils.ad_detector import detect_ad_overlay, auto_dismiss_ad_if_present
from artemis.memory.entity_extractor import ScreenEntityExtractor


def test_detect_video_ad_skip_button():
    ui_elements = [
        {"package": "com.google.android.youtube", "text": "Ad · 1 of 2 · 0:15", "bounds": [50, 100, 300, 150]},
        {"package": "com.google.android.youtube", "text": "Skip Ad", "bounds": [500, 800, 700, 860], "resource-id": "skip_ad_button"},
    ]
    res = detect_ad_overlay(ui_elements, width=720, height=1612)
    assert res["ad_detected"] is True
    assert res["close_target"] is not None
    assert res["close_target"]["label"] == "Skip Ad"
    assert res["close_target"]["x"] == 600
    assert res["close_target"]["y"] == 830


def test_detect_interstitial_ad_with_close_x():
    ui_elements = [
        {"package": "com.google.android.gms.ads", "text": "Install this game", "bounds": [100, 500, 600, 700]},
        {"package": "com.google.android.gms.ads", "text": "✕", "bounds": [640, 40, 700, 100], "clickable": True},
    ]
    res = detect_ad_overlay(ui_elements, width=720, height=1612)
    assert res["ad_detected"] is True
    assert res["close_target"] is not None
    assert res["close_target"]["x"] == 670
    assert res["close_target"]["y"] == 70


def test_detect_app_open_promo_popup():
    ui_elements = [
        {"package": "com.app.example", "text": "Special Offer! Subscribe to Premium", "bounds": [100, 400, 620, 600]},
        {"package": "com.app.example", "text": "Maybe Later", "bounds": [150, 700, 350, 760], "resource-id": "btn_dismiss"},
        {"package": "com.app.example", "text": "Upgrade Now", "bounds": [370, 700, 570, 760]},
    ]
    res = detect_ad_overlay(ui_elements, width=720, height=1612)
    assert res["ad_detected"] is True
    assert res["close_target"] is not None
    assert "Later" in res["close_target"]["label"] or "dismiss" in res["close_target"]["label"]


def test_normal_screen_has_no_ad():
    ui_elements = [
        {"package": "com.android.chrome", "text": "Search or type URL", "bounds": [50, 100, 670, 180]},
        {"package": "com.android.chrome", "text": "Today Weather in Lahore", "bounds": [50, 250, 500, 320]},
    ]
    res = detect_ad_overlay(ui_elements, width=720, height=1612)
    assert res["ad_detected"] is False
    assert res["close_target"] is None


def test_entity_extractor_reports_ad():
    extractor = ScreenEntityExtractor()
    ui_elements = [
        {"package": "com.quranreading.thirteenlinequran", "text": "Sponsored", "bounds": [50, 50, 200, 90]},
        {"package": "com.quranreading.thirteenlinequran", "text": "Close", "bounds": [620, 50, 700, 100], "resource-id": "close_btn"},
    ]
    result = extractor.extract_from_ui_elements(ui_elements)
    assert result.ad_detected is True
    assert result.ad_close_target is not None
    assert result.barrier_detected is None  # Ads should NOT be confused with login/security barriers!


@pytest.mark.asyncio
async def test_auto_dismiss_ad_action():
    class DummyController:
        def __init__(self):
            self.tapped_coords = None

        async def tap_at(self, x, y):
            self.tapped_coords = (x, y)
            return True

    dummy = DummyController()
    ui_elements = [
        {"package": "com.unity3d.ads", "text": "Skip", "bounds": [600, 50, 700, 100], "resource-id": "skip_button"},
    ]
    dismissed = await auto_dismiss_ad_if_present(dummy, ui_elements, 720, 1612)
    assert dismissed is True
    assert dummy.tapped_coords == (650, 75)
